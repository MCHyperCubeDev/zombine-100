# AGENTS.md — 项目开发记录

> 约定：每次完成开发/修改工作后，把内容记录到本文件（追加到「开发记录」节）。
> 若文件不存在，则新建并写入首条记录。

## 项目信息

- 项目名：100天（空白附加包）
- 命名空间：`hypercubezbd`
- 行为包：`behavior_pack_OQs5tx30`
- 资源包：`resource_pack_yEArt956`
- 游戏类型：基岩版 AddOn（C++ AddOn 工程）

## 开发记录

### 2026-06-13 — 初始化开发记录

- 新建 `AGENTS.md`，确立「每次开发记录写入本文件，不存在则新建」的约定。
- 登记项目基本信息（命名空间、行为包/资源包目录、项目名）。
- 当前为空白附加包，尚未添加业务逻辑，后续开发从零开始。

### 2026-06-13 — 僵尸样式精简为前 5 套

- 需求：僵尸样式只保留前 5 个（default ~ default4），删除其余 7 套（default5 ~ default11）。
- 修改文件：
  - `resource_pack_yEArt956/entity/zombie.entity.json`：移除 default5~default11 及 eye_default5~eye_default11 贴图引用，随机皮肤范围改为 `Math.random(0,5)`。
  - `resource_pack_yEArt956/entity/zombie.corpse.json`：移除 default5~default11 引用，随机范围同样改为 `Math.random(0,5)`。
  - `resource_pack_yEArt956/render_controllers/zombie_default.render_controllers.json`：`Array.Xskins` 与 `Array.XeyeSkins` 各裁剪为前 5 项。
- 删除贴图文件 28 个：zombie5~zombie11 的 `.png` / `_eye.png` / `_mer.png` / `.texture_set.json`。
- 验证：3 个 JSON 解析通过，全工程无 zombie5~11 / default5~11 / Math.random(0,12) 残留引用。

### 2026-06-13 — 僵尸生成密度与行为分析（只读分析，未改代码）

- 分析来源：`spawn_rules/zombie.json`、`entities/zombie.json`、`HyperCubeZombie100daysScripts/ZombieAI.py`。
- 生成密度三层机制：
  1. 原版规则：亮度 0~7、权重 60、地表密度上限 24、群体 2~4。
  2. 脚本压力生成（每 30 秒/每位玩家）：夜晚 1~5 天 1 只 → 96~99 天 10 只 → 100 天 14 只；白天 11 天前为 0，100 天达 12 只；生成半径 26→30→34。
  3. 特殊事件：血月（day%8==0，4 天起）每玩家 4 只；81~85 天 18:00~18:30 每玩家 12 只；100 天 12:00~13:20 每玩家 18+2坦克+1召唤师+1巨人；僵尸受击 45%/95% 概率呼叫 32/48 格同伴连锁增密。
- 行为按天解锁：血量 20→40、速度 I~V；6 天夜晚感知（128 格）、11 天奔跑、16 天破门、21 天感染、26 天坦克、31 天破墙（软方块）、36 天攀爬、38 天搭圆石塔追高处玩家、41 天哨兵警报、46 天爆裂者、56 天破石墙、61 天吐痰者、66 天自由搭方块、71 天精英、76 天 35% 免日光、86 天拆基地、91 天特殊角色、96 天全员感染+全员免日光、100 天最终尸潮。
- 昼夜差异：夜晚 128 格无视视线索敌；白天 32 格且须可见；76 天前白天燃烧。

### 2026-06-13 — 前 3 天不生成僵尸

- 需求：改为第 1~3 天不生成任何僵尸。
- 修改文件：`behavior_pack_OQs5tx30/HyperCubeZombie100daysScripts/ZombieAI.py`，共 4 处：
  - 新增全局标志 `_no_spawn_spawnrule_off = False`。
  - `update_stage_spawn_pressure`：第 1~3 天执行 `gamerule doMobSpawning false` 并跳过所有生成（含固定尸潮判断），第 4 天起自动恢复 `doMobSpawning true`。
  - `get_pressure_spawn_count`：夜晚分支最前加 `if day <= 3: return 0`（白天分支 day<11 本就返回 0）。
  - `stop_zombie_ai`：卸载时若标志置位则恢复 `doMobSpawning true` 并重置标志。
- 生效范围：前 3 天脚本压力生成与原版规则刷怪全部暂停（doMobSpawning 会同时暂停其它生物的规则刷怪，第 4 天自动恢复原状）；血月（4 天起）、固定尸潮（81+/100 天）天然不在前 3 天。
- 验证：Python 内存编译通过（py_compile 因 __pycache__ 写权限改用 compile() 验证）。

### 2026-06-13 — 调整：前三天晚上少量生成僵尸

- 需求调整：前 3 天白天零僵尸，晚上只生成少量僵尸（替代上一条"前 3 天完全不生成"）。
- 修改文件：`behavior_pack_OQs5tx30/HyperCubeZombie100daysScripts/ZombieAI.py`，共 2 处：
  - `update_stage_spawn_pressure`：前 3 天仍执行 `gamerule doMobSpawning false` 压住原版规则刷怪（保证"少量"精确、不出现成群僵尸），但不再提前 return，正常走脚本压力生成。
  - `get_pressure_spawn_count`：夜晚分支 `if day <= 3: return 1`（前 3 天每晚 30 秒 1 只，与 4~5 天节奏一致）；白天分支 day<11 返回 0，前 3 天白天不生成。
- 生效结果：第 1~3 天白天零僵尸；夜晚每 30 秒每位玩家刷 1 只（半径 26 格）；第 4 天起恢复原状（原版刷怪 + 原压力表）。
- 验证：Python 内存编译通过。

### 2026-06-13 — 调整：前三天夜晚生成间隔改为 90 秒

- 需求调整：前 3 天夜晚少量僵尸的生成间隔由每 30 秒改为每 90 秒 1 只。
- 修改文件：`behavior_pack_OQs5tx30/HyperCubeZombie100daysScripts/ZombieAI.py`，共 3 处：
  - `start_zombie_ai`：新增 90 秒重复定时器 `update_early_night_spawn`。
  - 新增函数 `update_early_night_spawn`：仅在第 1~3 天且为夜晚（12000~23000）时，为每位玩家生成 1 只僵尸（半径 26 格）。
  - `get_pressure_spawn_count`：前 3 天夜晚改回 `return 0`，由 90 秒定时器单独接管，避免主 30 秒定时器重复刷。
- 生效结果：第 1~3 天白天零僵尸；夜晚每 90 秒每位玩家 1 只；第 4 天起主 30 秒压力表恢复原状。
- 验证：Python 内存编译通过。

### 2026-12-25 — 补充 README

- 新增 `README.md` 正文：玩法与各天数能力、特殊事件、安装运行、目录结构、难度调整位置、第三方框架致谢。
- 数值均按 `ZombieAI.py` 与 `entities/zombie.json` 的当前代码核对；未改动任何代码。
- 注意：血月判断用的是从 0 开始的天数（`passed_time / 24000`），换算成屏幕显示的天数是第 9、17、25……97 天，不是第 8、16……天。

### 2026-12-25 — 血月改为第 8 天开始

- 需求：血月按屏幕显示的天数计算，在第 8、16、24……96 天夜晚出现（原先实际是第 9、17、25……97 天）。
- 修改文件：`ZombieAI.py` 的 `is_blood_moon_night`，天数改为从 1 开始，与 `get_real_game_day` 一致；`README.md` 同步更新。
- 验证：脱离游戏运行该函数，逐天检查 1~100 天的结果；未在游戏内实测。

### 2026-12-25 — 修复开局刷僵尸与血月清除药水

- 第 1~3 天关闭自然刷怪：原先要等 30 秒定时器第一次触发才执行，开局仍会刷出僵尸。新增 `update_early_spawn_rule`，加载时立即执行，之后每秒检查一次，指令失败会重试；第 4 天恢复。
- 血月结束时不再执行 `effect @a[tag=moon] clear`。模组没有给玩家加过血月效果，该指令只会清掉玩家自己的药水效果。
- 修改文件：`ZombieAI.py`。
- 验证（手机实机，新存档）：第 1 天前 31 秒自然刷怪保持关闭、僵尸为 0；第 4 天自然刷怪恢复；第 8 天血月正常触发和结束，玩家的夜视与抗性效果保留。

### 2026-12-25 — 修复平台机审错误（错误码 40、33、18）

- 错误码 40：去掉 `zombie_compat.json`、`sound_definitions.json`、`languages.json` 文件头的 UTF-8 BOM，内容不变。以后保存 JSON 请用不带 BOM 的 UTF-8。
- 错误码 33：`woodbreak.ogg` 标称码率由 350 kbps 重新编码为 128 kbps，时长和声道不变。
- 错误码 18：`ui/hud.py` 不再直接导入 `client.ui.viewBinder`，改用官方接口 `clientApi.GetViewBinderCls()`。
- 验证（手机实机）：天数 HUD 正常显示，按钮绑定注册成功；尚未重新提交平台机审。

### 2026-12-25 — 新增提审前自检脚本

- 新增 `tools/check_pack.py`（Python 3，仅用标准库）：检查行为包和资源包，没有错误才生成 `dist/zombie-100-days.zip`（已加入 `.gitignore`）。
- 音频上限暂定 240 kbps：平台真实上限未知，已知 350 被拒、240 没有报错。
- 提审前先运行一次；遇到新的错误码时，在脚本里补一条检查。
- 验证：对修复机审错误之前的版本运行，正好查出平台报告的 5 处；对当前版本运行，0 个错误。
