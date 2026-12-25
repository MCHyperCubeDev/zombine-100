# -*- coding: utf-8 -*-
"""提审前自检：检查行为包和资源包，没有错误才生成 zip。

用法（需要 Python 3.7 以上，不用装别的库）：
    python tools/check_pack.py            检查并打包
    python tools/check_pack.py --no-zip   只检查

自检通过不代表平台机审一定通过：平台的完整规则没有公开，
这里只包含已经遇到过的错误，以及能直接从文件判断的问题。
遇到新的错误码时，在这里补一条检查。
"""
import argparse
import ast
import json
import re
import struct
import sys
import zipfile
from pathlib import Path

# 平台的真实上限未知：350 kbps 被拒（错误码 33），240 kbps 没有报错。
MAX_KBPS = 240
ZIP_NAME = "zombie-100-days.zip"
PACK_PATTERNS = ("behavior_pack*", "resource_pack*")

BOM = b"\xef\xbb\xbf"
JUNK_SUFFIXES = {".bak", ".pyc", ".pyo", ".tmp", ".log", ".psd", ".zip"}
JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini", "__pycache__", ".git", ".idea", ".vscode"}
JSON_SUFFIXES = {".json", ".material"}

# 可以直接导入的引擎模块，其余要通过 extraClientApi / extraServerApi 的接口获取。
ALLOWED_ENGINE_IMPORTS = {
    "client.extraClientApi", "mod.client.extraClientApi",
    "server.extraServerApi", "mod.server.extraServerApi",
    "mod.common.mod", "mod.client.ui.screenNode",
}
ENGINE_ROOTS = {"client", "server", "common", "mod"}
IMPORT_HINTS = {
    "client.ui.viewBinder": "改用 clientApi.GetViewBinderCls()",
    "client.ui.screenNode": "改用 clientApi.GetScreenNodeCls()",
}

# 字符串要先匹配，避免把字符串里的 // 当成注释。
COMMENT_RE = re.compile(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', re.S)


class Report(object):
    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, path, message):
        self.errors.append((path, message))

    def warn(self, path, message):
        self.warnings.append((path, message))


def is_junk(rel):
    return rel.suffix.lower() in JUNK_SUFFIXES or any(p.lower() in JUNK_NAMES for p in rel.parts)


def strip_comments(text):
    # 注释换成等量换行，报错的行号才对得上。
    return COMMENT_RE.sub(lambda m: m.group(1) or "\n" * m.group(0).count("\n"), text)


def check_json(name, data, report):
    if data.startswith(BOM):
        report.error(name, "[错误码 40] 文件头带 BOM，请另存为不带 BOM 的 UTF-8")
        data = data[len(BOM):]
    try:
        json.loads(strip_comments(data.decode("utf-8")))
    except UnicodeDecodeError:
        report.error(name, "[错误码 40] 不是 UTF-8 编码")
    except ValueError as error:
        report.error(name, "[错误码 40] JSON 格式错误：{}".format(error))


def get_ogg_kbps(data):
    """返回标称码率和平均码率中较大的一个；不是 Vorbis 时返回 None。"""
    start = data.find(b"\x01vorbis")
    if not data.startswith(b"OggS") or start < 0 or len(data) < start + 28:
        return None
    rate, _, nominal, _ = struct.unpack("<Iiii", data[start + 12:start + 28])
    samples = struct.unpack("<q", data[data.rfind(b"OggS") + 6:][:8])[0]
    # 很短的音效里文件头占比大，平均码率会虚高，所以只在没有标称码率时使用。
    if nominal > 0:
        return nominal / 1000.0
    if rate and samples > 0:
        return len(data) * 8.0 * rate / samples / 1000.0
    return None


def check_audio(name, data, report):
    kbps = get_ogg_kbps(data)
    if kbps is None:
        report.warn(name, "读不出码率，请确认是 Ogg Vorbis 格式")
    elif kbps > MAX_KBPS:
        report.error(name, "[错误码 33] 码率 {:.0f} kbps，超过 {} kbps".format(kbps, MAX_KBPS))


def get_imports(text):
    """返回 (行号, 模块名)。Python 2 写法无法用 ast 解析时返回 None。"""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    result = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            result.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            for alias in node.names:
                full = "{}.{}".format(node.module, alias.name)
                # from client import extraClientApi 与 from a.b import C 两种写法
                result.append((node.lineno, full if full in ALLOWED_ENGINE_IMPORTS else node.module))
    return result


def check_python(name, data, report):
    if data.startswith(BOM):
        report.warn(name, "文件头带 BOM，建议另存为不带 BOM 的 UTF-8")
        data = data[len(BOM):]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        report.error(name, "不是 UTF-8 编码")
        return
    if not text.isascii() and not re.search(r"coding[:=]\s*utf-?8", "\n".join(text.splitlines()[:2]), re.I):
        report.error(name, "含有中文，但前两行没有 # -*- coding: utf-8 -*-，Python 2 无法加载")
    imports = get_imports(re.sub(r"coding[:=]", "", text, count=1))
    if imports is None:
        report.warn(name, "Python 3 解析不了（语法错误或 Python 2 写法），导入未检查，请人工确认")
        return
    for line, module in sorted(set(imports)):
        if module.split(".")[0] in ENGINE_ROOTS and module not in ALLOWED_ENGINE_IMPORTS:
            short = module[4:] if module.startswith("mod.") else module
            hint = IMPORT_HINTS.get(short, "改用 extraClientApi / extraServerApi 提供的接口")
            report.error("{}:{}".format(name, line), "[错误码 18] 不能直接导入 {}，{}".format(module, hint))


def check_manifests(root, packs, report):
    seen = {}
    for pack in packs:
        path = pack / "manifest.json"
        name = path.relative_to(root).as_posix()
        if not path.is_file():
            report.error(name, "缺少 manifest.json")
            continue
        try:
            data = json.loads(strip_comments(path.read_bytes().decode("utf-8-sig")))
            uuids = [data["header"]["uuid"]] + [m["uuid"] for m in data["modules"]]
        except (ValueError, KeyError, TypeError):
            report.error(name, "manifest.json 读不出 header 或 modules 的 uuid")
            continue
        for uuid in uuids:
            if uuid in seen:
                report.error(name, "uuid {} 与 {} 重复".format(uuid, seen[uuid]))
            seen[uuid] = name


def check(root):
    report = Report()
    files = []
    packs = []
    for pattern in PACK_PATTERNS:
        found = sorted(p for p in root.glob(pattern) if p.is_dir())
        if not found:
            report.error(pattern, "找不到这个文件夹")
        packs.extend(found)
    check_manifests(root, packs, report)

    for pack in packs:
        for path in sorted(p for p in pack.rglob("*") if p.is_file()):
            rel = path.relative_to(root)
            name = rel.as_posix()
            if is_junk(rel):
                report.warn(name, "多余文件，不会打进压缩包")
                continue
            files.append((path, name))
            if not name.isascii():
                report.error(name, "路径含有中文或其他非英文字符")
            data = path.read_bytes()
            suffix = path.suffix.lower()
            if not data:
                if suffix != ".py":  # 空的 __init__.py 是正常的
                    report.warn(name, "空文件")
            elif suffix in JSON_SUFFIXES:
                check_json(name, data, report)
            elif suffix == ".py":
                check_python(name, data, report)
            elif suffix == ".ogg":
                check_audio(name, data, report)
            elif suffix in (".mp3", ".wav"):
                report.error(name, "游戏只支持 .ogg 音频")
    return report, files


def main():
    parser = argparse.ArgumentParser(description="提审前自检，通过后打包")
    parser.add_argument("--no-zip", action="store_true", help="只检查，不生成压缩包")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent, help="项目目录")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    root = args.root.resolve()
    report, files = check(root)
    for title, items in (("警告", report.warnings), ("错误", report.errors)):
        for name, message in items:
            print("{}  {}\n      {}".format(title, name, message))
    print("\n检查了 {} 个文件：{} 个错误，{} 个警告".format(len(files), len(report.errors), len(report.warnings)))
    if report.errors:
        print("请先修复错误，没有生成压缩包。")
        return 1
    if not args.no_zip:
        target = root / "dist" / ZIP_NAME
        target.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(str(target), "w", zipfile.ZIP_DEFLATED) as archive:
            for path, name in files:
                archive.write(str(path), name)
        print("已生成 {}".format(target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
