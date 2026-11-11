# AI相守 LD6002 心率设备原理图与工程原型 PCB 验证报告

日期：2026-11-11  
版本：B-PROTO-PCB  
工具：KiCad 10.0.7（`D:/Dev/Tools/KiCad/10.0/bin/kicad-cli.exe`）  
对象：`heart-monitor/ai-xiangshou-heart.kicad_pro`、两页原理图和同名 `.kicad_pcb`。

> 本报告只覆盖心率工程原型。跌倒版保持原 A-REVIEW 文件，不因本轮结果获得任何放行结论。工程原型不代表采购冻结、投板、打样、实测、EMC、法规或量产验证已经完成。

## 0. TASK2 独立用户键整改的当前状态

本任务新增 SW3=SKRTLAE010、R14=10 kΩ、R15=1 kΩ、C10=100 nF 和 `USER_BTN_GPIO4`/`USER_BTN_SW`，移除心率根页 SW1/SW2，保留原自动下载与 J2 拆壳维护网络。新测试已先因缺少 SW3/USER_BTN 网络失败，再由真实生成器、KiCad 网表使其通过；KiCad 10.0.7 ERC 为 0 违规，PDF/SVG 与结构检查已重新执行。

**下文第 1–6 节的 26 项原理图测试、PCB 测试数量、DRC/parity 和板图均为 TASK2 前的既有基线记录，不是本次变更后的 PCB 验证结果。** 当前旧 `.kicad_pcb` 未加入 SW3/R14/R15/C10，本任务未修改 PCB、未运行 PCB DRC，也不得称其为已与当前原理图同步；PCB 同步和复测留待 Task4。当前完整原理图测试与已知 PCB 中间状态另记于 `hardware/.superpowers/sdd/drax-storm-impulse/task-2-report.md`。

## 1. 自动测试与失败检查

实际执行：

```bash
python hardware/radar-schematics/tools/test_schematics.py
python hardware/radar-schematics/tools/test_pcb.py
```

结果：`Ran 26 tests，OK`；`Ran 3 tests，OK`。

新增/修改检查均先观察到失败，再由实现使其通过，包括：工程原型授权、M1/J2/TP 真实封装、P19 接地、UART 方向、PCB 文件与四层结构、真实未连接数、最终 DRC/parity，以及评审包一致性。

`test_pcb.py` 允许的唯一剩余项是 U5 的一条 `lib_footprint_mismatch` 警告；其他 DRC 违规、未连接和原理图一致性项均要求为空。该警告在报告中保留，不宣称零警告。

## 2. 原理图结构、ERC 与网表

- 根页、LD6002 子页和本地 `aixs.kicad_sym` 通过结构检查及 KiCad 实际解析。
- `sch erc --severity-all --exit-code-violations` 实际输出：0 Errors / 0 Warnings，退出码 0。
- 最新 PDF 为两页；两张 SVG 已重新导出，PDF 渲染图已读取复核。
- 评审包中的心率源文件、网表、ERC、PDF、SVG、PCB、DRC 和板图由测试逐字节核对。

关键实际网表：

| 网络 | 节点与方向 |
|---|---|
| `RADAR_TX_TO_ESP_RX` | M1 Pin7/TX0 → U5 Pad11/GPIO18，并接 TP101 |
| `ESP_TX_TO_RADAR_RX` | U5 Pad10/GPIO17 → M1 Pin8/RX0，并接 TP102 |
| `CH340_TX_TO_ESP_RX` | U3 TXD=2 → U5 RXD0=36，并接 J2 Pin6 |
| `ESP_TX_TO_CH340_RX` | U5 TXD0=37 → U3 RXD=3，并接 J2 Pin5 |
| `GPIO48_RGB` | U5 Pad25 → D3 DIN；DOUT 不连接 |
| `GND` | M1 Pin2 与 Pin3/P19/BOOT1 均接地；BOOT0 使用模组内部上拉 |
| `3V3_MCU` | 覆盖 U1 VOS=14、L1 输出、U3 VCC=16/V3=4、U5 3V3=2 |
| `ESP_EN_OD` / `GPIO0_OD` | Q1 C→R8→EN；Q2 C→R13→GPIO0，自动下载交叉关系不变 |
| `+5V` / `GND` | D1 K 接 +5V、A 接 GND；D2 为本地 `aixs:USBLC6-2SC6` |

M1 使用 `Connector_PinSocket_2.00mm:PinSocket_1x08_P2.00mm_Vertical`，J2 使用 1×08/2.54 mm 排针，TP101–103 使用 1.5 mm/0.7 mm 通孔测试焊盘。J2 原理图脚号已与封装数字焊盘统一。

## 3. 工程原型 PCB 实际结果

- 板框：68×68 mm；四层 F.Cu / In1.Cu / In2.Cu / B.Cu，板厚 1.6 mm，原型按 1 oz 铜厚规则记录。
- 50 个原理图器件均有封装；四个 M3 孔标为 board-only。
- LD6002 朝正面毫米波透射面板，ESP32 天线朝右侧板边；两处四层 rule-area keepout 已写入板文件。
- 四层均有实际填铜的 GND 区；In1.Cu 查询无走线，作为完整地平面保留。
- Freerouting 2.5.0 使用官方 JAR + 便携 Java 25 完成，SES 导入后由 KiCad 重新填铜并修复局部连接。原生 CLI 的 GraalVM 序列化失败结果未被采用。
- 最终 DRC 使用 `--schematic-parity --severity-all`，同时重新填铜并保存。

最终结果：

| 项目 | 实际数量/状态 |
|---|---|
| DRC Errors | 0 |
| 未连接项 | 0 |
| 原理图一致性项 | 0 |
| 剩余警告 | 1：U5 `lib_footprint_mismatch` |

U5 的板内封装与 KiCad 10.0.7 库副本均有 62 个焊盘；按 360°≡0° 规范化后，脚号、相对坐标、方向、尺寸、钻孔、形状和层集合比较为 0 差异，资料链接和 3D 模型路径一致。警告仍保留，投板前应在 KiCad 中完成库更新/人工复核，不将其写成已清除。

## 4. 板图与交付文件

- `review/pcb/ai-xiangshou-heart-layout.png`：布局阶段板图。
- `review/pcb/ai-xiangshou-heart-routed.png`：最终填铜板图。
- `review/pcb/ai-xiangshou-heart-drc.json`：机器可读最终 DRC/parity。
- `review/pcb/ai-xiangshou-heart-drc.rpt`：文本最终 DRC。
- `heart-monitor/ai-xiangshou-heart.kicad_pcb`：最终可编辑原型板。
- `AI相守-雷达原理图评审稿/`：由 `package_review.py heart` 同步上述正式结果，不包含失败试验或临时脚本。

实际执行的核心 PCB 检查：

```bash
kicad-cli pcb drc --refill-zones --save-board --schematic-parity --severity-all \
  --format json -o hardware/radar-schematics/review/pcb/ai-xiangshou-heart-drc.json \
  hardware/radar-schematics/heart-monitor/ai-xiangshou-heart.kicad_pcb
```

## 5. 电源与保护设计预算（非实测）

既有计算仍有效并由完整测试独立重算：

- 75%保守效率包络下，同时输入约 5.1179 W/1.0236 A；需 5 V/3 A 适配器与合规线缆，USB-C Rd 本身不保证 3 A。
- 反馈含 0.1% 与 ±10 ppm/°C 温漂后约 3.2124–3.3965 V；电感动态峰值约 4.929 A < 9.2 A Isat。
- C202+C102 交叉有效电容 31.08 µF > 23.5 µF；U1/U2 独立热估算温升约 27.876/29.7 °C。
- 模组端纹波按 20+20+5+5=50 mV 分配；该分配、热和效率均不是本板实测。

## 6. 仍未关闭的输入与禁止事项

- TBD-001：ESP32-S3-WROOM-1-N8 的实际订购料号、供货、实物标签/封装核对。
- TBD-012：LD6002 采购订单、实物丝印/正反面照片、实测尺寸、对应版本封装、固定与天线方向复核。
- TBD-016：最终结构 CAD、孔位/壁厚/卡扣、天线罩材料与均匀厚度/间距、USB 屏蔽壳和 ESD/EMC 地方案。用户提供的外观图只是目标，不是加工图纸。
- TBD-017：测试规范、夹具/探针可达性、产线测试点形式和模组脚纹波测量接入。
- TBD-014：实际采购模组 UART/固件版本；V1.1=115200，V1.0/产品页=1382400，当前固件为 115200-8N1。

模组脚纹波、启动/负载瞬态、热、短路、自动下载、RGB、USB/ESD/EMC 和产线验证仍需样机证据。**本轮未下单、未采购、未打样，也未宣称可投板或量产放行。**
