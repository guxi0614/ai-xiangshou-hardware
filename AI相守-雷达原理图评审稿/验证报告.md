# AI相守 LD6002 心率设备原理图与工程原型 PCB 验证报告

日期：2026-11-16

版本：B-PROTO-PCB

工具：KiCad 10.0.7（`D:/Dev/Tools/KiCad/10.0/bin/kicad-cli.exe`）

对象：`heart-monitor/ai-xiangshou-heart.kicad_pro`、两页原理图和同名 `.kicad_pcb`。

> 本报告只覆盖心率工程原型。跌倒版保持原 A-REVIEW 文件，不因本轮结果获得任何放行结论。工程原型不代表采购冻结、投板、打样、实测、EMC、法规或量产验证已经完成。

## 0. 当前结论与放行边界

本轮（Task 6）经用户 2026-11-16 明确批准，将 SW3 由 Alps SKRTLAE010 换料为 **Omron B3U-3000P**，关闭 TBD-018 的孔铜冲突：新封装无 NPTH、无 MP，原两条 `hole_clearance=0.0993 mm < 0.15 mm` DRC error 随封装移除而消失。原理图经生成器 `tools/generate_schematics.py heart` 重新生成（SW3 的 Value/MPN/Footprint/Datasheet/图注同步），ERC 0 违规；PCB 局部换料、改线、铺铜后正式 DRC **0 Errors / 0 未连接 / 0 原理图一致性项**。

剩余警告 2 条，均为 `lib_footprint_mismatch`（U5 为基线既有；SW3 见 §4 的同一性核验与披露）。未降低 `.kicad_pro` 规则、未新增 DRC 忽略、未删除失败检查。

同时修复终审发现的 3D 交付缺口：KiCad 10.0.7 标准 3D 库缺少 U1/U2（TPS62130ARGTR，VQFN-16）与 D3（WS2812B-2020）的 STEP，旧渲染静默省略这些实体。本轮以 `tools/generate_3d_models.py` 生成**项目简化表征模型**（长方体组合，仅用于渲染完整性，非原厂 CAD、不用于机械验证），存放 `heart-monitor/3dmodels/`，板内引用改 `${KIPRJMOD}/3dmodels/`；SW3 使用 KiCad 库自带 B3U-3000P STEP。新增 `test_all_referenced_3d_models_exist` 防止再次静默缺实体。

**DRC 全绿（0 error）不等于最终验收、投板或量产放行**：TBD-001/012/016/017/019 未关闭、TBD-014 联调未完成前，禁止投板、采购冻结与生产发布。

## 1. 自动测试与失败检查

实际执行：

```bash
python hardware/radar-schematics/tools/test_schematics.py
python hardware/radar-schematics/tools/test_pcb.py
python hardware/.superpowers/sdd/drax-storm-impulse/task-5-red-tests.py
python hardware/radar-schematics/tools/check_sw3_library_identity.py
```

| 检查 | 实际结果 | 说明 |
|---|---|---|
| 原理图与评审包套件 | `Ran 30 tests，OK` | 源文件、ERC、网表、PDF/SVG 与评审包逐字节一致性 |
| PCB 套件 | `Ran 11 tests，OK` | 含新增 3D 模型存在性检查；最终 DRC 断言仅豁免 U5/SW3 两条 lib 警告 |
| 制造交付预检 | `Ran 3 tests，OK` | BOM/CPL、修改前后 3D、评审包一致性 |
| SW3 几何同一性 | `GEOMETRY_IDENTITY: True` | 实例与库副本 pads/graphics/models/attrs 逐项相同 |

红→绿纪律：B3U 期望（位置 `(47,65.6)`、180°、封装 ID、两焊盘坐标、BOM/CPL 值）先改测试并在旧板上观察到失败，再实施换料使其通过；3D 模型存在性检查先在缺模型板上失败（列出 SKRTLAE010/VQFN-16×2/WS2812B-2020 四个缺失引用），再补模型与改引用使其通过；最终 DRC 断言在加入 SW3 豁免前先观察到因 SW3 警告而失败。豁免注释与本报告 §4 共同构成披露，DRC 报告本身仍保留该警告。

## 2. 原理图、固件与关键网络

- 根页、LD6002 子页和本地 `aixs.kicad_sym` 通过结构检查及 KiCad 实际解析；换料后重新生成并复测。
- `sch erc --severity-all --exit-code-violations`：0 Errors / 0 Warnings，退出码 0。
- PDF（两页）与两张 SVG 在换料后重新导出：`review/pdf/ai-xiangshou-heart.pdf`、`review/svg/heart/`。
- 固件 `dist-ld6002` 使用独立 GPIO4 用户键，30 ms 消抖、短按日志和 5 秒长按互斥已完成；固件仓记录 8 个 env 编译通过（跨仓引用，本仓未复跑构建）。B3U bounce 最大 5 ms < 30 ms 窗口，不预期固件逻辑改动；真实按键时序和清配网仍待样机验证，本轮未烧录。

关键网络：

| 网络 | 节点与方向 |
|---|---|
| `USER_BTN_GPIO4` | U5 Pad4/GPIO4、R14-2、R15-1、C10-1 |
| `USER_BTN_SW` | R15-2 至 SW3 Pin1（单焊盘）；SW3 Pin2 接 GND |
| `3V3_MCU` | R14-1 上拉；释放时 GPIO4 约 3.3 V，按下稳态约 0.30 V |
| `RADAR_TX_TO_ESP_RX` | M1 Pin7/TX0 → U5 Pad11/GPIO18，并接 TP101 |
| `ESP_TX_TO_RADAR_RX` | U5 Pad10/GPIO17 → M1 Pin8/RX0，并接 TP102 |
| `CH340_TX_TO_ESP_RX` | U3 TXD=2 → U5 RXD0=36，并接 J2 Pin6 |
| `ESP_TX_TO_CH340_RX` | U5 TXD0=37 → U3 RXD0=3，并接 J2 Pin5 |
| `GPIO48_RGB` | U5 Pad25 → D3 DIN；DOUT 不连接 |
| `GPIO0` / `ESP_EN` | 保留自动下载与 J2 维护网络，不由 SW3 占用 |

M1 使用 2.00 mm 1×08 插座，J2 使用 1×08/2.54 mm 排针，TP101–103 使用 1.5 mm/0.7 mm 通孔测试焊盘。

## 3. PCB 局部布局、布线与铺铜

| 器件 | 修改前（Task 4/5） | 当前实际值 |
|---|---|---|
| SW3 / 用户键 | `(47.0,65.7)`、0°，SKRTLAE010（5 SMD+2 NPTH） | `(47.0,65.6)`、180°，B3U-3000P（2 SMD，无 NPTH/MP） |
| R14 / 10 kΩ | `(29.5,65.974999)`、90° | 保持不变 |
| R15 / 1 kΩ | `(31.45,64.0)`、90° | 保持不变 |
| C10 / 100 nF | `(26.8,65.36)`、180° | 保持不变 |
| J1 / USB-C | `(38,63)`、0° | 保持不变 |

J1/F1/D1/U5/M1/U1/U2/J2、四个 M3 孔和 68×68 mm 板框均保持不变。SW3 Pin1=`USER_BTN_SW`（板系 `(48.7,65.6)`）、Pin2=GND（`(45.3,65.6)`），GND 焊盘经 F.Cu 填铜热 relief 连接。

局部走线变更：删除旧 SW3 相关 7 段走线与 3 个过孔；新增 4 段 0.2 mm 走线 + 2 个 0.6/0.3 mm 过孔：R15-2 `(31.45,63.175)` → F.Cu 下探 `(31.45,62.82)` → 过孔转 B.Cu → 水平走廊 y=62.82 至 `(48.7,62.82)` → 上行 `(48.7,64.0)` → 过孔回 F.Cu → 进入 SW3 Pin1。B.Cu 走廊避开 J1 前后屏蔽壳焊盘、VBUS_RAW 过孔 `(40.9596,62.1733)` 与 GND 缝合孔阵；F.Cu 进 pad 段避开 F1 焊盘与 SW3 Pin2。GPIO4 原有路线避开两片雷达/天线 rule area，未改动；未做全板重排。

| 检查 | 实际结果 |
|---|---|
| 层叠 | F.Cu / In1.Cu / In2.Cu / B.Cu，板厚 1.6 mm，原型按 1 oz 铜厚记录 |
| GND 填铜 | 四层均 filled 且非零：F 2664.992 / In1 3780.630 / In2 3515.773 / B 3248.250 mm² |
| In1.Cu | 走线数 0，保留完整地平面 |
| rule area | 两个四层禁区多边形坐标不变 |
| courtyard | SW3 新 courtyard 底边 y=67.95，板边余量 0.05 mm；与 J1/F1/D1 无交叠 |

## 4. DRC、警告披露与机械坐标

正式命令：

```bash
kicad-cli pcb drc --refill-zones --save-board --schematic-parity --severity-all \
  --format json -o hardware/radar-schematics/review/pcb/ai-xiangshou-heart-drc.json \
  hardware/radar-schematics/heart-monitor/ai-xiangshou-heart.kicad_pcb
kicad-cli pcb drc --refill-zones --save-board --schematic-parity --severity-all \
  --format report -o hardware/radar-schematics/review/pcb/ai-xiangshou-heart-drc.rpt \
  hardware/radar-schematics/heart-monitor/ai-xiangshou-heart.kicad_pcb
```

| 项目 | 当前数量/状态 |
|---|---|
| DRC Errors | **0** |
| 未连接项 | 0 |
| 原理图一致性项 | 0 |
| 剩余警告 | 2：U5 与 SW3 `lib_footprint_mismatch` |

**SW3 警告披露**：`tools/check_sw3_library_identity.py`（Task 6 证据脚本同源）将板内 SW3 实例与 fp-lib-table 解析到的库副本（`Button_Switch_SMD.pretty/SW_SPST_B3U-3000P.kicad_mod`）逐项比较：pads 2/2、graphics 28/28、models 1/1、attrs 1/1 全部相同（忽略实例固有的 uuid/at/net/字段值）。曾逐一排除属性覆盖、参考字段位置、MPN/Datasheet/Description 差异等诱因（scratch 对照实验），警告仍存在；其触发为 KiCad 库同步元数据层面，几何与电气内容已由同一性核验和 DRC/parity 独立确认。据此在 `test_pcb.py` 最终 DRC 断言中与 U5 基线警告一同豁免，且 **SW3 豁免与该同一性检查绑定**（出现 SW3 警告时测试强制复跑核验，几何一旦漂移即失败）；DRC 规则与忽略清单未改动。U5 警告为基线既有库漂移，处理口径不变。

机械共同坐标系（条件值，非装配结论）：

- 板系 SW3 原点 `(47,65.6)`、180°；B3U 按压凸台朝板底（+Y）。按标准 F.Fab 凸台轮廓求得的二维中心约 `(47,67.2)`，不是封装原点，也不是装配件按压柱中心。
- 仅假设 68 mm 板在 78 mm 壳内居中且无旋转时，变换 `(+5,+5)`：J1 原点 `(43,68)`（不是壳 X 中心 39）；SW3 原点 `(52,70.6)`，条件凸台中心约 `(52,72.2)`。
- B3U 高度约 1.2 mm，明显不同于 SKRTLAE010 的 3.3 mm；外壳按压柱长度、预压、有效行程必须重新做结构 CAD，归 TBD-016，未关闭。实际壳系原点、PCB 旋转/平移/Z、USB 开孔与按压柱 XYZ、残差均为 TBD。外壳按钮帽不能由 PCB 小侧按模型代替。

## 5. BOM、CPL、3D 与评审包

- 导出命令：`kicad-cli sch export bom --fields Reference,Value,Footprint,MPN,Datasheet,QUANTITY,DNP --labels Refs,Value,Footprint,MPN,Datasheet,Qty,DNP --group-by Value,Footprint,MPN,Datasheet --ref-range-delimiter ""`；`kicad-cli pcb export pos --format csv --units mm --side both`。
- `ai-xiangshou-heart-bom.csv`：30 个分组行（含表头 31 行）；SW3=B3U-3000P/`SW_SPST_B3U-3000P`，R14/R15/C10 不变，旧 SW1/SW2 不存在，TP101–103 按 `in_bom no` 排除。
- `ai-xiangshou-heart-cpl.csv`：53 行（49 个 BOM 器件 + 4 个 board-only 安装孔）。SW3 为 `(47,-65.6)`、180°、top；J1 为 `(38,-63)`。位置文件 `PosY=-板内Y`，53 行与板核对 0 偏差。
- 2D 板图管线（`tools/render_board_images.py`）：`pcb export svg --black-and-white --negative --fit-page-to-board --exclude-drawing-sheet` 按层组合导出（layout=F.Paste+B.Paste+Edge；routed=双铜+Edge；top/bottom=单铜+丝印+Edge），SVG 为临时中间产物（不入库），内联 HTML 后 headless Chrome 截图并反相，保持黑底白线评审风格。四图均在最后一次 DRC 保存后生成。
- 3D：`pcb render --quality high` 顶视/侧视；接口局部由 4000×3000 顶视按板坐标 `(47,65.6)` 裁切（Pillow）。`3d-interface.png` 可直接识别 USB 右侧、F1 下方、D1 左侧的 SW3 实体与朝板底的按压方向；U1/U2/D3 实体可见（简化表征模型）。
- `3d-before-top/front.png` 来自已核验的修改前备份，未改动。
- 3D 模型来源披露：SW3=KiCad 库 `SW_SPST_B3U-3000P.step`（原厂推荐封装的库模型，不替代实物机械审查）；U1/U2/D3=`heart-monitor/3dmodels/` 项目简化表征 STEP（`tools/generate_3d_models.py`，尺寸取封装 F.Fab 轮廓与公开标称高度：WS2812B-2020 0.84 mm 见 LCSC C965555/JLCPCB C52917434，VQFN-16 3×3 取 0.9 mm 行业标称），**仅渲染表征，非原厂 CAD，不用于机械/结构验证**。
- `AI相守-雷达原理图评审稿/` 由 `package_review.py heart` 同步；原理图、PCB、DRC、板图、BOM/CPL、3D、证据与三份文档（硬件设计稿/待确认项/验证报告）均由 `test_heart_review_package_matches_source` 逐字节核对。

## 6. 电源与保护设计预算（非实测）

既有计算仍有效并由完整测试独立重算：

- 75%保守效率包络下，同时输入约 5.1179 W/1.0236 A；需 5 V/3 A 适配器与合规线缆，USB-C Rd 本身不保证 3 A。
- 反馈含 0.1% 与 ±10 ppm/°C 温漂后约 3.2124–3.3965 V；电感动态峰值约 4.929 A < 9.2 A Isat。
- C202+C102 交叉有效电容 31.08 µF > 23.5 µF；U1/U2 独立热估算温升约 27.876/29.7 °C。
- 模组端纹波按 20+20+5+5=50 mV 分配；该分配、热和效率均不是本板实测。

## 7. 仍未关闭的输入与禁止事项

- **TBD-018：已关闭**（2026-11-16 用户批准换料 B3U-3000P；DRC 0 error；几何同一性核验 True）。关闭仅指孔铜冲突的设计决策闭环。
- **TBD-019（新增）**：B3U-3000P 采购版本/生命周期/供货/包装冻结与实物核对；官方 datasheet 只证明候选规格。
- TBD-001：ESP32-S3-WROOM-1-N8 的实际订购料号、供货、实物标签/封装核对。
- TBD-012：LD6002 采购订单、实物丝印/正反面照片、实测尺寸、对应版本封装、固定与天线方向复核。
- TBD-016：最终结构 CAD、外壳按钮帽/按压柱（**B3U 1.2 mm 高度需重新设计**）、孔位/壁厚/卡扣、天线罩、USB 开孔、屏蔽壳和 ESD/EMC 方案；外观图不是加工图纸。
- TBD-017：测试规范、夹具/探针可达性、产线测试点形式和模组脚纹波测量接入。
- TBD-014：实际采购模组 UART/固件版本；V1.1=115200，V1.0/产品页=1382400，当前固件为 115200-8N1。

模组脚纹波、启动/负载瞬态、热、短路、自动下载、真实用户键、RGB、USB/ESD/EMC 和产线验证仍需样机证据。**本轮未下单、未采购、未打样；资料同步与 DRC 0 error 不等于最终验收、投板或量产放行。**