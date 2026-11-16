# AI相守硬件项目规则

本文件适用于 `hardware/` 下全部原理图、符号库、生成工具、验证资料和后续 PCB。硬件任务同时使用项目 skill `aixs-kicad-hardware`；skill 提供通用工作流，本文件固定项目约束。二者冲突时先停下核对，不得静默选择。

## 1. 当前状态与范围

- 心率版：`LD6002` 外购完整模组 + 自研 ESP32-S3 主控底板，当前为 **B-PROTO-PCB**（68×68 mm 四层工程原型，未获投板或生产放行）。
- 跌倒版：保持 **A-REVIEW** 原工程；用户要求先开发心率设备，本轮不重建、不同步、不扩展心率版的验证结论到跌倒版。
- 自研边界仅限主控、电源、USB/UART 烧录调试、启动复位、状态灯、测试点和外购模组接口底板。
- 不设计外购雷达内部的 60 GHz 射频、天线、信号处理或算法；不包含 SOS 音频、电池或另一 SKU 电路。

## 2. 目录与唯一设计源

| 路径 | 职责 |
|---|---|
| `radar-schematics/tools/generate_schematics.py` | 原生工程生成源；心率网络、器件、图注和页面结构在这里修改 |
| `radar-schematics/library/` | 从 KiCad 10.0.7 标准库导出的生成输入，供重复构建使用 |
| `radar-schematics/heart-monitor/` | 心率原生 `.kicad_pro/.kicad_sch`、本地符号库和工程原型 `.kicad_pcb`；原理图由生成器产生，PCB 由实际布局布线工具保存 |
| `radar-schematics/fall-monitor/` | 跌倒 A-REVIEW 原生工程；本轮保持不动 |
| `radar-schematics/review/` | 由 KiCad/工具生成的 ERC、网表、PDF、SVG、PCB DRC 和渲染图 |
| `AI相守-雷达原理图评审稿/` | 中文评审包副本，不是独立设计源 |

禁止只改生成后的 `.kicad_sch` 或中文评审包。正确顺序：改测试与设计源 → 生成指定 SKU → KiCad 验证 → 同步评审包 → 完整复测。

## 3. 工具与固定命令

KiCad 版本：**10.0.7**。本机 CLI：

```text
D:/Dev/Tools/KiCad/10.0/bin/kicad-cli.exe
```

Git Bash 中使用带引号的绝对路径；KiCad 输出必须是真实文件，不能对其使用 `/dev/null`。

```bash
KICAD="D:/Dev/Tools/KiCad/10.0/bin/kicad-cli.exe"
ROOT="hardware/radar-schematics"
SCH="$ROOT/heart-monitor/ai-xiangshou-heart.kicad_sch"
PCB="$ROOT/heart-monitor/ai-xiangshou-heart.kicad_pcb"

python "$ROOT/tools/generate_schematics.py" heart
"$KICAD" sch export netlist --format kicadsexpr \
  -o "$ROOT/review/netlist/ai-xiangshou-heart.net" "$SCH"
"$KICAD" sch erc --severity-all --exit-code-violations \
  -o "$ROOT/review/erc/ai-xiangshou-heart.rpt" "$SCH"
"$KICAD" sch export pdf \
  -o "$ROOT/review/pdf/ai-xiangshou-heart.pdf" "$SCH"
"$KICAD" sch export svg -o "$ROOT/review/svg/heart" "$SCH"
"$KICAD" pcb drc --refill-zones --save-board --schematic-parity --severity-all \
  --format json -o "$ROOT/review/pcb/ai-xiangshou-heart-drc.json" "$PCB"
python "$ROOT/tools/package_review.py" heart
python "$ROOT/tools/test_schematics.py"
python "$ROOT/tools/test_pcb.py"
python "$ROOT/tools/generate_3d_models.py"
python "$ROOT/tools/render_board_images.py"
```

`generate_3d_models.py` 生成 U1/U2/D3 缺失库 STEP 的项目简化表征模型（仅渲染用，非原厂 CAD）；`render_board_images.py` 依赖 `D:/Dev/Cache/venvs/cadk`（Pillow）与 headless Chrome，2D SVG 为临时中间产物不入库。

`heart`、`fall`、`all` 是生成器/打包脚本的 SKU 参数。未明确要求另一 SKU 时使用 `heart`，禁止用 `all` 顺手重建无关工程。

## 4. 心率版电气契约

### 外购 LD6002

- 官方参数仅适用于已确认的 HLK-LD6002：3.1–3.5 V、典型 3.3 V；工作电流规格上限 600 mA，供电能力 ≥1 A；模组脚纹波 ≤50 mV；UART IO 3.3 V。
- 官网默认 1382400 baud 与固件 115200-8N1 的差异是联调项，不得擅自修改固件或假定模组已配置。
- 连接器/排针脚号、封装、固定孔、未用脚和天线朝向必须由采购实物及对应规格书冻结；功能符号 M1 不等于有效连接器封装。

### ESP32-S3 与两条 UART

- 主控候选：`ESP32-S3-WROOM-1-N8`，8 MB Flash、无 PSRAM；采购/封装/供货仍须复核。
- 雷达 UART：M1 TX0 → U5 焊盘 11 / GPIO18；U5 焊盘 10 / GPIO17 → M1 RX0。
- UART0/CH340C：U3 TXD=2 → U5 RXD0=36 / GPIO44；U5 TXD0=37 / GPIO43 → U3 RXD=3。
- GPIO48=焊盘 25 驱动 RGB；GPIO0=焊盘 27 为 BOOT；EN=焊盘 3。
- 两条 UART 不得混淆。CH340C 不接 GPIO17/18，雷达不接 GPIO43/44。

### 电源与启动

- U1 主控与 U2 LD6002 使用独立 TPS62130A 支路并共地；U2 和模组端去耦位于 LD6002 差异页。
- 参考参数：2.2 µH、10 µF 输入、22 µF 输出、100 nF AVIN、3.3 nF 软启动；312 kΩ/100 kΩ 反馈得到约 3.2944 V；FSW/DEF 接 GND，EN 经 100 kΩ 上拉到 +5V。
- 模组端 C101=100 nF、C102=22 µF。标称容量必须再按 DC Bias、布局、热和实测验证。
- 自动下载按乐鑫双三极管参考：DTR→10 kΩ→Q1 B，Q1 E→RTS，Q1 C→0 Ω→EN；RTS→10 kΩ→Q2 B，Q2 E→DTR，Q2 C→0 Ω→GPIO0。不得改成简单直连或把两发射极都接地。
- 单向 VBUS TVS 必须 K→+5V、A→GND。CH340C 使用 3.3 V，VCC/V3 同接 3V3_MCU，R232 经 0 Ω 接 GND。
- USB-C CC1/CC2 各 5.1 kΩ 下拉只表达受电端，不保证 3 A；输入功率须按指定适配器与同时峰值校核。
- RGB 只有在数据手册同时证明 3.3 V 供电与 3.3 V 数据 VIH 后才能冻结型号。

## 5. 证据、TBD 与阻塞规则

- 证据优先级：对应实物 + 对应版本官方规格书/参考设计 > 项目实测记录 > 固件契约 > 商品页概述 > 通用经验。
- 同名资料不一定属于采购实物。跌倒版的 LD6003/LD6003C/FD200-V-AD 与官网 LD6002C 对应关系未关闭；本地 `ld6003_manual.pdf` 不能作为跌倒版脚位或供电依据。
- 未知参数写 `TBD`，同时记录阻塞级别、当前处理和关闭证据。工期、客户催促或已经画图都不是降级理由。
- TBD 的“已关闭”必须标明阶段：PCB 前可由对应规格书、实物证据和可复核计算关闭设计项；模组脚纹波、热、短路、自动下载、EMC 等需 PCB/样机的实测项只能写后续验证，不得提前标为实测通过。
- 功能块不等于详细电路；器件能力不等于实测性能；独立稳压不等于独立地；评审通过不等于生产放行。
- 不通过忽略 ERC、修改测试或删除失败检查来制造通过结论。

## 6. KiCad 图面与生成约定

- 连接相关坐标使用 1.27 mm 网格；网络名直接表达方向，图注与标题使用中文，型号/引脚/网络标识符保留英文。
- 复杂 IC/模组使用真实引脚符号；继承符号须核对父符号、引脚和实例封装，不能因名称相同就假定兼容。
- 有意未用脚明确 no-connect；电源旗标按真实驱动需要放置，不能用 PWR_FLAG 掩盖冲突。
- 修改网络时同步更新设计文档、TBD、测试和验证报告；图面文字不能代替网表检查。
- 不提交 `.kicad_prl`、`.lck`、诊断工程、缓存或临时日志；清理自己创建的临时文件，原有无关文件保持不动。

## 7. 验收与放行门槛

设计评审完成必须同时有：

1. 新增/修改检查先证明能失败，再由完整测试证明通过。
2. KiCad 实际解析两页与本地符号库；ERC 使用 `--exit-code-violations` 退出 0，报告披露忽略项。
3. 新网表核对真实焊盘、UART、电源反馈、自动下载、保护极性和模组边界。
4. PDF/SVG 重新导出，最终渲染图逐页阅读，无影响评审的裁切、重叠或中文字形错误。
5. 评审包与源文件一致，验证报告只记录实际执行的命令和结果。

投板或生产放行前必须关闭当前 SKU 的全部阻塞 TBD，包括真实模组/连接器/封装、电源热/瞬态/纹波的设计预算、保护器件、RGB、结构/天线与测试访问。2026-11-11 用户明确授权在机壳尚未完成时先制作工程原型 PCB；该例外不允许把未关闭项写成已验证。设计预算关闭不等于模组脚纹波、热、短路或自动下载实测通过；PCB 后分别进行 DRC、布局/EMC 复核、打样、电气/烧录联调和产线验证，任何一项缺失都不得宣称量产放行。

## 8. 影响半径

- 修改 GPIO、供电、复位、UART 或模组边界时，必须核对 `firmware/nianan-s3-tcp/README.md`、`platformio.ini` 和相关固件实现。
- 修改共用生成器时，检查心率/跌倒两个调用路径；但本轮只生成/同步心率文件，不改变跌倒交付物。
- 修改打包脚本、目录或命令时，同步更新本文件、`aixs-kicad-hardware`、验证报告和包一致性测试。
- 不主动修改后端、Web、小程序、固件或服务器；确需跨仓库变更时另行明确范围并回归。
