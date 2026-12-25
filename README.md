# zombine-100 · 100 天僵尸生存

网易我的世界（基岩版）附加包：在主世界撑过 100 天，僵尸会随天数一步步变强，从只会走路，到破门、拆墙、搭方块、呼叫同伴，直到第 100 天的最终尸潮。

> 开发中，版本 0.0.1。游戏天数显示在屏幕上，按世界时间计算：每 24000 刻为一天，从第 1 天开始。

## 玩法

### 僵尸成长

每个阶段的能力会一直保留到后面。

| 天数 | 新增内容 |
| --- | --- |
| 1–3 | 关闭自然刷怪；白天不生成僵尸，夜晚每 90 秒每位玩家附近生成 1 只 |
| 4 | 恢复自然刷怪，开始按天数加压 |
| 6 | 夜晚感知更远，血量和速度第一次提升 |
| 11 | 全天感知，奔跑更快；白天也可能出现 |
| 16 | 破门 |
| 21 | 感染者：打中玩家可能造成饥饿和虚弱 |
| 26 | 坦克（血厚、移动慢） |
| 31 | 拆软方块：泥土、木头、玻璃、沙子、羊毛等 |
| 36 | 攀爬者 |
| 38 | 玩家站在高处时，搭方块追上来 |
| 41 | 哨兵；僵尸受伤后 45% 概率呼叫附近同伴 |
| 46 | 爆裂者 |
| 56 | 拆石质方块：石头、圆石、砖、深板岩等 |
| 61 | 吐痰者（远程攻击） |
| 66 | 搭方块能力增强 |
| 71 | 精英：随机获得加速、抗火、再生、抗性或跳跃能力之一 |
| 76 | 部分僵尸不怕阳光 |
| 86 | 拆基地：破坏面前的门、箱子、木桶、床和光源 |
| 91 | 巨人、召唤师 |
| 96 | 全员感染、全员不怕阳光；受伤后 95% 概率呼叫同伴 |
| 100 | 最终尸潮 |

基岩、黑曜石、屏障、命令方块、传送门、刷怪笼等方块不会被拆。

### 特殊事件

- **血月**：第 8、16、24……96 天（每 8 天一次）的夜晚，全体僵尸进入感知状态，每位玩家附近额外生成 4 只。
- **小型尸潮**：第 81–85 天，每天的 18000–18600 刻（午夜前后），每位玩家附近生成 12 只。
- **最终尸潮**：第 100 天 12000–13200 刻，每位玩家附近生成 18 只普通僵尸、2 只坦克、1 只召唤师和 1 只巨人。

处于隐身效果的玩家，不会触发脚本在其附近生成僵尸。

## 安装与运行

1. 克隆仓库：

   ```bash
   git clone https://github.com/MCHyperCubeDev/zombine-100.git
   ```

2. 在 MC Studio（我的世界开发工作台）中导入，或把 `behavior_pack_OQs5tx30` 和 `resource_pack_yEArt956` 两个文件夹放进已有的附加包工程。
3. 新建世界，同时启用行为包和资源包，难度不要选和平，否则僵尸无法存在。

脚本依赖网易 ModSDK，国际版基岩版无法运行脚本部分。脚本通过指令控制僵尸，并会在第 1–3 天临时关闭 `doMobSpawning`，期间其他生物也不会自然生成。

## 提审前自检

需要 Python 3.7 以上，在仓库目录运行：

```bash
python tools/check_pack.py
```

没有错误时，会在 `dist/zombie-100-days.zip` 生成只含行为包和资源包的压缩包；有错误时列出文件和原因，不生成压缩包。只检查不打包可加 `--no-zip`。

检查内容：JSON 格式与 BOM（错误码 40）、音频码率（错误码 33）、引擎模块的导入方式（错误码 18）、中文路径、多余文件、`manifest.json` 的 uuid。平台的完整规则没有公开，自检通过不代表机审一定通过。

## 目录结构

```text
behavior_pack_OQs5tx30/            行为包
  HyperCubeZombie100daysScripts/   Python 脚本
    ZombieAI.py                    僵尸成长、生成、尸潮、搭方块和拆墙的核心逻辑
    Server.py                      服务端事件入口
    Client.py                      客户端：屏幕上的天数显示
    modMain.py / config.py         模组入口与系统名
    ui/                            界面脚本
    QuModLibs/                     第三方框架
  entities/                        僵尸、尸体等实体定义
  animations/、animation_controllers/
  loot_tables/、spawn_rules/、items/
resource_pack_yEArt956/            资源包：模型、贴图、动画、音效、界面
tools/check_pack.py                提审前自检与打包
AGENTS.md                          开发记录
```

## 调整难度

主要数值都在 `ZombieAI.py`：

| 想改什么 | 位置 |
| --- | --- |
| 各阶段的起始天数 | `STAGE_START_DAYS`、`apply_mandatory_stage_abilities`、`apply_special_stage_roles` |
| 每 30 秒的生成数量 | `get_pressure_spawn_count` |
| 生成半径 | `get_spawn_radius` |
| 血量、速度等级 | `get_health_level`、`get_speed_amplifier` |
| 特殊僵尸概率 | `get_tank_chance`、`get_bomber_chance` 等 `get_*_chance` |
| 能拆、不能拆的方块 | `SOFT_DESTROY_KEYS`、`STONE_DESTROY_KEYS`、`DESTROY_BLACKLIST` |
| 尸潮规模和时间 | `maybe_trigger_fixed_horde`、`update_blood_moon_state` |

脚本运行在 ModSDK 的 Python 2 环境中，请不要使用 Python 3 专有语法。每次修改后，请在 `AGENTS.md` 的「开发记录」中追加一条。

## 致谢

- [QuModLibs](behavior_pack_OQs5tx30/HyperCubeZombie100daysScripts/QuModLibs) 1.4.3，作者 Zero123，BSD 3-Clause 协议，版权声明见其 `Information.py`。
