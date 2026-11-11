from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
import json
import re
import uuid

ROOT = Path(__file__).resolve().parents[1]
NS = uuid.UUID("4c6d0c6f-9b13-4e6d-bcc4-556e7a5d0c71")


def uid(key: str) -> str:
    return str(uuid.uuid5(NS, key))


def esc(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def effects(size=1.27, justify=None, hide=False):
    lines = ["(effects", f"  (font (size {size} {size}))"]
    if justify:
        lines.append(f"  (justify {justify})")
    if hide:
        lines.append("  (hide yes)")
    lines.append(")")
    return "\n".join(lines)


@dataclass(frozen=True)
class Pin:
    number: str
    name: str
    side: str
    y: float
    electrical: str = "passive"


@dataclass(frozen=True)
class ExternalPin:
    number: str
    name: str
    x: float
    y: float
    angle: int
    electrical: str


@dataclass(frozen=True)
class SymbolDef:
    name: str
    prefix: str
    value: str
    width: float
    height: float
    pins: tuple[Pin, ...]
    shape: str = "block"


@dataclass(frozen=True)
class ExternalDef:
    name: str
    lib_id: str
    prefix: str
    value: str
    footprint: str
    datasheet: str
    width: float
    height: float
    pins: tuple[ExternalPin, ...]
    raw: str


def grid(value):
    """Snap a schematic coordinate to KiCad's 1.27 mm connection grid."""
    return round(round(value / 1.27) * 1.27, 2)


def extract_symbol(path: Path, name: str):
    text = path.read_text(encoding="utf-8")
    start = text.index(f'(symbol "{name}"')
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    raise ValueError(f"Unbalanced symbol: {path}")


def load_external(name, lib_id, width, height):
    raw = extract_symbol(ROOT / "library" / f"{name}.kicad_sym", name)
    raw = raw.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)
    raw = raw.replace(f'(symbol "{name}_', f'(symbol "{lib_id.split(":")[-1]}_')
    pin_pattern = re.compile(
        r'\(pin\s+(?P<electrical>\w+)\s+\w+\s*'
        r'\(at\s+(?P<x>-?[\d.]+)\s+(?P<y>-?[\d.]+)\s+(?P<angle>\d+)\).*?'
        r'\(name\s+"(?P<name>[^"]*)".*?'
        r'\(number\s+"(?P<number>[^"]*)"',
        re.DOTALL,
    )
    pins = tuple(
        ExternalPin(
            match.group("number"), match.group("name"), float(match.group("x")),
            float(match.group("y")), int(match.group("angle")), match.group("electrical"),
        )
        for match in pin_pattern.finditer(raw)
    )
    if not pins:
        raise ValueError(f"No pins parsed from {name}")
    def property_value(property_name, default=""):
        match = re.search(rf'\(property\s+"{property_name}"\s+"((?:\\.|[^"])*)"', raw)
        return match.group(1) if match else default
    return ExternalDef(
        name, lib_id, property_value("Reference", "U"), property_value("Value", name),
        property_value("Footprint"), property_value("Datasheet"), width, height, pins, raw,
    )


def make_def(name, prefix, value, left=(), right=(), width=30, height=30, shape="block"):
    # Symbol widths/heights are multiples of 2.54 mm so their side pins land on grid.
    width = round(width / 2.54) * 2.54
    height = round(height / 2.54) * 2.54
    pins = []
    for side, entries in (("left", left), ("right", right)):
        if not entries:
            continue
        spacing = height / (len(entries) + 1)
        for index, entry in enumerate(entries, 1):
            number, pin_name, *electrical = entry
            pins.append(Pin(str(number), pin_name, side, grid(-height / 2 + spacing * index),
                            electrical[0] if electrical else "passive"))
    return SymbolDef(name, prefix, value, width, height, tuple(pins), shape)


R = make_def("R", "R", "R", [("1", "1"), ("2", "2")], width=12, height=6, shape="r")
C = make_def("C", "C", "C", [("1", "1"), ("2", "2")], width=10, height=7, shape="c")
L = make_def("L", "L", "L", [("1", "1")], [("2", "2")], width=12, height=6, shape="r")
SW = make_def("SW", "SW", "SW", [("1", "1"), ("2", "2")], width=14, height=7, shape="switch")
TP = make_def("TP", "TP", "TP", [("1", "1")], width=5, height=5, shape="tp")

DEFS = {d.name: d for d in (R, C, L, SW, TP)}


def register(d):
    DEFS[d.name] = d
    return d


USB = register(make_def("USB_C", "J", "USB-C", right=[
    ("VBUS", "VBUS"), ("CC1", "CC1"), ("CC2", "CC2"), ("DP", "D+"),
    ("DM", "D-"), ("GND", "GND"), ("SHLD", "SHIELD")], width=30, height=50))
FUSE = register(make_def("INPUT_PROTECT", "F", "INPUT PROTECTION TBD", [("IN", "IN")], [("OUT", "OUT")], width=34, height=16))
TVS = register(make_def("TVS", "D", "TVS TBD", [("A", "A")], [("K", "K")], width=16, height=12))
ESD = register(make_def("USB_ESD", "D", "USB ESD TBD", [("DP", "D+"), ("DM", "D-")], [("GND", "GND")], width=24, height=22))
DCDC = register(make_def("DCDC", "U", "DCDC TBD", [("IN", "IN"), ("GND", "GND")], [("OUT", "OUT"), ("PGND", "PGND")], width=40, height=30))
CH340 = register(make_def("CH340C", "U", "CH340C (3.3 V)", left=[
    ("VCC", "VCC"), ("V3", "V3"), ("GND", "GND"), ("UDP", "UD+"), ("UDM", "UD-")], right=[
    ("TXD", "TXD"), ("RXD", "RXD"), ("DTR", "DTR#"), ("RTS", "RTS#")], width=38, height=48))
AUTO = register(make_def("ESP_AUTO", "U", "ESP AUTO DOWNLOAD", left=[
    ("DTR", "DTR#"), ("RTS", "RTS#"), ("GND", "GND")], right=[
    ("EN", "EN_OD"), ("BOOT", "IO0_OD")], width=40, height=32))
ESP = register(make_def("ESP32_S3", "U", "ESP32-S3-WROOM (VARIANT TBD)", left=[
    ("3V3", "3V3"), ("GND", "GND"), ("EN", "EN"), ("IO0", "GPIO0"),
    ("IO44", "GPIO44/U0RXD"), ("IO43", "GPIO43/U0TXD")], right=[
    ("IO17", "GPIO17/RADAR_RX"), ("IO18", "GPIO18/RADAR_TX"), ("IO48", "GPIO48/RGB")], width=48, height=58))
RGB = register(make_def("WS2812", "D", "WS2812-COMPATIBLE TBD", left=[
    ("DIN", "DIN"), ("VDD", "VDD")], right=[("GND", "GND")], width=30, height=22))
DEBUG = register(make_def("DEBUG", "J", "TEST POINTS", right=[
    ("1", "+5V"), ("2", "3V3_MCU"), ("3", "RADAR_VCC"), ("4", "GND"),
    ("5", "UART0_TX"), ("6", "UART0_RX"), ("7", "EN"), ("8", "GPIO0")], width=30, height=54))
LD6002 = register(make_def("LD6002", "M", "HLK-LD6002", left=[
    ("1", "3V3"), ("2", "GND"), ("3", "P19/BOOT1")], right=[
    ("4", "TX2"), ("5", "AIO1"), ("6", "SCL0"), ("7", "TX0"), ("8", "RX0")],
    width=44, height=44))
FALL = register(make_def("FALL_RADAR", "M", "LD6003C / FD200-V-AD MODEL TBD", left=[
    ("VCC", "VCC TBD"), ("GND", "GND"), ("BOOT1", "P19_BOOT1")], right=[
    ("TX0", "TX0"), ("RX0", "RX0")], width=50, height=40))

ESP_STD = load_external("ESP32-S3-WROOM-1", "RF_Module:ESP32-S3-WROOM-1", 33.02, 58.42)
CH340_STD = load_external("CH340C", "Interface_USB:CH340C", 22.86, 33.02)
TPS_STD = load_external("TPS62130", "Regulator_Switching:TPS62130", 22.86, 27.94)
USB_STD = replace(
    load_external("USB_C_Receptacle_USB2.0_16P", "Connector:USB_C_Receptacle_USB2.0_16P", 25.4, 40.64),
    footprint="Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal",
    datasheet="https://gct.co/files/drawings/usb4105.pdf",
)
FUSE_STD = replace(
    load_external("Polyfuse", "Device:Polyfuse", 12.7, 7.62),
    footprint="Fuse:Fuse_1206_3216Metric",
    datasheet="https://www.littelfuse.com/assetdocs/resettable-ptcs-low-rho-smd-ptc-datasheet?assetguid=b786faf0-de16-4763-9d22-6b8080943caf",
)
TVS_STD = replace(
    load_external("D_Zener", "Device:D_Zener", 10.16, 10.16),
    footprint="Diode_SMD:D_SMB",
    datasheet="https://www.vishay.com/docs/88392/smbj.pdf",
)
ESD_STD = load_external("USBLC6-2P6", "aixs:USBLC6-2SC6", 12.7, 15.24)
ESD_STD = replace(
    ESD_STD,
    value="USBLC6-2SC6",
    raw=ESD_STD.raw
        .replace('(property "Value" "USBLC6-2P6"', '(property "Value" "USBLC6-2SC6"', 1)
        .replace('(property "Footprint" "Package_TO_SOT_SMD:SOT-666"', '(property "Footprint" "Package_TO_SOT_SMD:SOT-23-6"', 1)
        .replace('2 data-line, SOT-666', '2 data-line, SOT-23-6')
        .replace('(property "ki_fp_filters" "SOT?666*"', '(property "ki_fp_filters" "SOT?23*"', 1),
    footprint="Package_TO_SOT_SMD:SOT-23-6",
    datasheet="https://www.st.com/resource/en/datasheet/usblc6-2.pdf",
)
Q_NPN = load_external("Q_NPN_BEC", "Transistor_BJT:Q_NPN_BEC", 10.16, 12.7)
PWR_FLAG = load_external("PWR_FLAG", "power:PWR_FLAG", 2.54, 2.54)
RGB_STD = replace(
    load_external("WS2812B-2020", "LED:WS2812B-2020", 12.7, 12.7),
    datasheet="https://datasheet.lcsc.com/datasheet/pdf/a29e59ba4bc7e47e236b4d50b6c26345.pdf?productCode=C52917434",
)


@dataclass
class Component:
    definition: SymbolDef | ExternalDef
    reference: str
    value: str
    x: float
    y: float
    nets: dict[str, str]
    key: str
    footprint: str = ""
    datasheet: str = "TBD"
    mpn: str = ""

    def pin_xy(self, pin: Pin | ExternalPin):
        # KiCad symbol-library Y grows upward; sheet-instance Y grows downward.
        if isinstance(pin, ExternalPin):
            return grid(self.x + pin.x), grid(self.y - pin.y)
        if pin.side == "left":
            return grid(self.x - self.definition.width / 2), grid(self.y - pin.y)
        return grid(self.x + self.definition.width / 2), grid(self.y - pin.y)


PART_NUMBER_TOKENS = (
    "GRM32DR71E106KA12L", "GRM32ER71E226KE15L", "GRM188R71E104KA01D",
    "GRM1885C1H332JA01D", "GRM188R71C105KA12D", "RT0603BRB07312KL",
    "RT0603BRB07100KL", "RC0603FR-07100KL", "RC0603FR-075K1L",
    "RC0603FR-0710KL", "RC0603FR-071KL", "RC0603FR-070RL", "XAL5030-222MEC",
    "USB4105-GF-A", "1206L350SLTHYR", "SMBJ5.0A-E3/52", "USBLC6-2SC6",
    "WS2812B-2020-V6", "L8050QLT1G", "SKRTLAE010",
    "TPS62130ARGTR", "CH340C", "ESP32-S3-WROOM-1-N8",
)


def comp(d, ref, value, x, y, nets, key, footprint="", datasheet="TBD", mpn=""):
    if not mpn:
        mpn = next((token for token in PART_NUMBER_TOKENS if token in value), "")
    if mpn and value != mpn:
        value = re.sub(rf"\s*{re.escape(mpn)}\s*", " ", value).strip()
    return Component(d, ref, value, grid(x), grid(y), nets, key, footprint, datasheet, mpn)


def pin_label_angle(pin):
    if isinstance(pin, ExternalPin):
        return (pin.angle + 180) % 360
    return 180 if pin.side == "left" else 0


def label_position(component, pin):
    x, y = component.pin_xy(pin)
    if isinstance(pin, ExternalPin):
        direction = {0: (-1, 0), 90: (0, 1), 180: (1, 0), 270: (0, -1)}[pin.angle]
    else:
        direction = (-1, 0) if pin.side == "left" else (1, 0)
    return (x, y), (grid(x + 5.08 * direction[0]), grid(y + 5.08 * direction[1]))


def common_components():
    return [
        comp(USB, "J1", "USB-C 5V + UART", 35, 48,
             {"VBUS": "VBUS_RAW", "CC1": "USB_CC1", "CC2": "USB_CC2", "DP": "USB_D+", "DM": "USB_D-", "GND": "GND", "SHLD": "GND"}, "j1"),
        comp(FUSE, "F1", "OVERCURRENT LIMIT TBD", 88, 31, {"IN": "VBUS_RAW", "OUT": "+5V"}, "f1"),
        comp(TVS, "D1", "VBUS TVS TBD", 82, 58, {"A": "+5V", "K": "GND"}, "d1"),
        comp(R, "R1", "5.1k CC Rd", 60, 88, {"1": "USB_CC1", "2": "GND"}, "r1"),
        comp(R, "R2", "5.1k CC Rd", 88, 88, {"1": "USB_CC2", "2": "GND"}, "r2"),
        comp(ESD, "D2", "USB2.0 ESD TBD", 86, 120, {"DP": "USB_D+", "DM": "USB_D-", "GND": "GND"}, "d2"),
        comp(DCDC, "U1", "5V to 3V3_MCU; 2A TRANSIENT; TBD", 155, 37, {"IN": "+5V", "OUT": "3V3_MCU", "GND": "GND", "PGND": "GND"}, "u1"),
        comp(DCDC, "U2", "5V to RADAR_VCC; >=1A; TBD", 155, 85, {"IN": "+5V", "OUT": "RADAR_VCC", "GND": "GND", "PGND": "GND"}, "u2"),
        comp(C, "C1", "+5V BULK TBD", 118, 42, {"1": "+5V", "2": "GND"}, "c1"),
        comp(C, "C2", "3V3_MCU BULK TBD", 205, 28, {"1": "3V3_MCU", "2": "GND"}, "c2"),
        comp(C, "C3", "100nF", 205, 48, {"1": "3V3_MCU", "2": "GND"}, "c3"),
        comp(C, "C4", "RADAR BULK TBD", 205, 78, {"1": "RADAR_VCC", "2": "GND"}, "c4"),
        comp(C, "C5", "100nF", 205, 98, {"1": "RADAR_VCC", "2": "GND"}, "c5"),
        comp(CH340, "U3", "CH340C; VCC=V3=3V3_MCU", 75, 177,
             {"VCC": "3V3_MCU", "V3": "3V3_MCU", "GND": "GND", "UDP": "USB_D+", "UDM": "USB_D-",
              "TXD": "CH340_TX_TO_ESP_RX", "RXD": "ESP_TX_TO_CH340_RX", "DTR": "DTR_N", "RTS": "RTS_N"}, "u3"),
        comp(C, "C6", "100nF", 42, 217, {"1": "3V3_MCU", "2": "GND"}, "c6"),
        comp(AUTO, "U4", "ESPRESSIF 2-TRANSISTOR REF; TBD", 153, 170,
             {"DTR": "DTR_N", "RTS": "RTS_N", "GND": "GND", "EN": "ESP_EN", "BOOT": "GPIO0"}, "u4"),
        comp(R, "R3", "10k EN pull-up", 125, 211, {"1": "3V3_MCU", "2": "ESP_EN"}, "r3"),
        comp(C, "C7", "1uF EN", 153, 211, {"1": "ESP_EN", "2": "GND"}, "c7"),
        comp(SW, "SW2", "RESET", 181, 211, {"1": "ESP_EN", "2": "GND"}, "sw2"),
        comp(R, "R4", "10k GPIO0 pull-up", 125, 235, {"1": "3V3_MCU", "2": "GPIO0"}, "r4"),
        comp(SW, "SW1", "BOOT", 169, 235, {"1": "GPIO0", "2": "GND"}, "sw1"),
        comp(ESP, "U5", "ESP32-S3-WROOM; EXACT VARIANT TBD", 282, 130,
             {"3V3": "3V3_MCU", "GND": "GND", "EN": "ESP_EN", "IO0": "GPIO0",
              "IO44": "CH340_TX_TO_ESP_RX", "IO43": "ESP_TX_TO_CH340_RX",
              "IO17": "ESP_TX_TO_RADAR_RX", "IO18": "RADAR_TX_TO_ESP_RX", "IO48": "GPIO48_RGB"}, "u5"),
        comp(RGB, "D3", "GPIO48 RGB; 3V3 VIH CHECK TBD", 350, 178,
             {"DIN": "GPIO48_RGB", "VDD": "3V3_MCU", "GND": "GND"}, "d3"),
        comp(C, "C8", "100nF", 350, 211, {"1": "3V3_MCU", "2": "GND"}, "c8"),
        comp(DEBUG, "J2", "TEST POINTS", 355, 65,
             {"5V": "+5V", "3V3": "3V3_MCU", "RVCC": "RADAR_VCC", "GND": "GND",
              "TX": "ESP_TX_TO_CH340_RX", "RX": "CH340_TX_TO_ESP_RX", "EN": "ESP_EN", "BOOT": "GPIO0"}, "j2"),
    ]


def tps_power(ref, x, y, output_net):
    if ref == "U1":
        refs = dict(l="L1", ci="C1", co="C2", ca="C3", cs="C4", rt="R1", rb="R2", re="R3")
        nets = dict(sw="U1_SW", fb="U1_FB", ss="U1_SS", en="U1_EN")
    else:
        refs = dict(l="L2", ci="C201", co="C202", ca="C203", cs="C204", rt="R201", rb="R202", re="R203")
        nets = dict(sw="RADAR_SW", fb="RADAR_FB", ss="RADAR_SS", en="RADAR_EN")
    key = ref.lower()
    return [
        comp(TPS_STD, ref, "TPS62130ARGTR", x, y, {
            "1": nets["sw"], "2": nets["sw"], "3": nets["sw"],
            "5": nets["fb"], "6": "GND", "7": "GND", "8": "GND",
            "9": nets["ss"], "10": "+5V", "11": "+5V", "12": "+5V",
            "13": nets["en"], "14": output_net, "15": "GND", "16": "GND", "17": "GND",
        }, f"{key}-regulator"),
        comp(L, refs["l"], "2.2uH XAL5030-222MEC", x + 38, y - 5,
             {"1": nets["sw"], "2": output_net}, f"{key}-inductor",
             footprint="Inductor_SMD:L_Coilcraft_XAL5030-XXX",
             datasheet="https://www.coilcraft.com/getmedia/49bc46c8-4b2c-45b9-9b6c-2eaa235ea698/xal50xx.pdf"),
        comp(C, refs["ci"], "10uF/25V X7R GRM32DR71E106KA12L", x - 28, y - 25,
             {"1": "+5V", "2": "GND"}, f"{key}-input",
             footprint="Capacitor_SMD:C_1210_3225Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM32DR71E106KA12%23"),
        comp(C, refs["ca"], "100nF/25V X7R GRM188R71E104KA01D", x - 28, y,
             {"1": "+5V", "2": "GND"}, f"{key}-avin",
             footprint="Capacitor_SMD:C_0603_1608Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM188R71E104KA01%23"),
        comp(C, refs["cs"], "3.3nF/50V C0G GRM1885C1H332JA01D", x - 28, y + 25,
             {"1": nets["ss"], "2": "GND"}, f"{key}-softstart",
             footprint="Capacitor_SMD:C_0603_1608Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM1885C1H332JA01%23"),
        comp(C, refs["co"], "22uF/25V X7R GRM32ER71E226KE15L", x + 62, y - 22,
             {"1": output_net, "2": "GND"}, f"{key}-output",
             footprint="Capacitor_SMD:C_1210_3225Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM32ER71E226KE15%23"),
        comp(R, refs["rt"], "312k 0.1% RT0603BRB07312KL", x + 38, y + 22,
             {"1": output_net, "2": nets["fb"]}, f"{key}-fb-top",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/component-documentation/download/specsheet/RT0603BRB07312KL"),
        comp(R, refs["rb"], "100k 0.1% RT0603BRB07100KL", x + 62, y + 22,
             {"1": nets["fb"], "2": "GND"}, f"{key}-fb-bottom",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/component-documentation/download/specsheet/RT0603BRB07100KL"),
        comp(R, refs["re"], "100k 1% RC0603FR-07100KL EN pull-up", x - 45, y - 12,
             {"1": "+5V", "2": nets["en"]}, f"{key}-enable",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
    ]


def heart_common_components():
    return [
        comp(USB_STD, "J1", "USB4105-GF-A", 38, 48, {
            "A1": "GND", "B1": "GND", "A12": "GND", "B12": "GND", "SH": "GND",
            "A4": "VBUS_RAW", "A9": "VBUS_RAW", "B4": "VBUS_RAW", "B9": "VBUS_RAW",
            "A5": "USB_CC1", "B5": "USB_CC2", "A6": "USB_D+", "B6": "USB_D+",
            "A7": "USB_D-", "B7": "USB_D-",
        }, "heart-j1"),
        comp(FUSE_STD, "F1", "1206L350SLTHYR", 90, 30,
             {"1": "VBUS_RAW", "2": "+5V"}, "heart-f1"),
        comp(TVS_STD, "D1", "SMBJ5.0A-E3/52", 90, 65,
             {"1": "+5V", "2": "GND"}, "heart-d1"),
        comp(R, "R4", "5.1k 1% RC0603FR-075K1L CC1 Rd", 65, 95,
             {"1": "USB_CC1", "2": "GND"}, "heart-r4",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
        comp(R, "R5", "5.1k 1% RC0603FR-075K1L CC2 Rd", 95, 95,
             {"1": "USB_CC2", "2": "GND"}, "heart-r5",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
        comp(ESD_STD, "D2", "USBLC6-2SC6", 115, 55, {
            "1": "USB_D+", "6": "USB_D+", "3": "USB_D-", "4": "USB_D-",
            "2": "GND", "5": "VBUS_RAW",
        }, "heart-d2"),
        *tps_power("U1", 170, 45, "3V3_MCU"),
        comp(PWR_FLAG, "#FLG1", "PWR_FLAG +5V", 110, 15, {"1": "+5V"}, "heart-flag-5v"),
        comp(PWR_FLAG, "#FLG3", "PWR_FLAG GND", 125, 15, {"1": "GND"}, "heart-flag-gnd"),
        comp(CH340_STD, "U3", "CH340C 3.3V", 62, 160, {
            "16": "3V3_MCU", "4": "3V3_MCU", "1": "GND", "5": "USB_D+", "6": "USB_D-",
            "2": "CH340_TX_TO_ESP_RX", "3": "ESP_TX_TO_CH340_RX",
            "13": "DTR_N", "14": "RTS_N", "15": "CH340_R232",
        }, "heart-u3"),
        comp(C, "C5", "100nF/25V X7R GRM188R71E104KA01D", 38, 205,
             {"1": "3V3_MCU", "2": "GND"}, "heart-c5",
             footprint="Capacitor_SMD:C_0603_1608Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM188R71E104KA01%23"),
        comp(R, "R9", "0R RC0603FR-070RL R232 low", 38, 185,
             {"1": "CH340_R232", "2": "GND"}, "heart-r9",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
        comp(R, "R10", "10k 1% RC0603FR-0710KL", 105, 130,
             {"1": "DTR_N", "2": "DTR_BASE"}, "heart-r10",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
        comp(Q_NPN, "Q1", "L8050QLT1G", 140, 140,
             {"1": "DTR_BASE", "2": "RTS_N", "3": "ESP_EN_OD"}, "heart-q1",
             footprint="Package_TO_SOT_SMD:SOT-23",
             datasheet="https://www.lcsc.com/datasheet/C49581.pdf"),
        comp(R, "R8", "0R RC0603FR-070RL", 180, 135,
             {"1": "ESP_EN_OD", "2": "ESP_EN"}, "heart-r8",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
        comp(R, "R12", "10k 1% RC0603FR-0710KL", 105, 195,
             {"1": "RTS_N", "2": "RTS_BASE"}, "heart-r12",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
        comp(Q_NPN, "Q2", "L8050QLT1G", 140, 185,
             {"1": "RTS_BASE", "2": "DTR_N", "3": "GPIO0_OD"}, "heart-q2",
             footprint="Package_TO_SOT_SMD:SOT-23",
             datasheet="https://www.lcsc.com/datasheet/C49581.pdf"),
        comp(R, "R13", "0R RC0603FR-070RL", 180, 190,
             {"1": "GPIO0_OD", "2": "GPIO0"}, "heart-r13",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
        comp(R, "R6", "10k 1% RC0603FR-0710KL EN pull-up", 225, 110,
             {"1": "3V3_MCU", "2": "ESP_EN"}, "heart-r6",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
        comp(C, "C6", "1uF/16V X7R GRM188R71C105KA12D", 225, 135,
             {"1": "ESP_EN", "2": "GND"}, "heart-c6",
             footprint="Capacitor_SMD:C_0603_1608Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM188R71C105KA12%23"),
        comp(R, "R14", "10k 1% RC0603FR-0710KL", 270, 110,
             {"1": "3V3_MCU", "2": "USER_BTN_GPIO4"}, "heart-r14",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
        comp(C, "C10", "100nF/25V X7R GRM188R71E104KA01D", 270, 160,
             {"1": "USER_BTN_GPIO4", "2": "GND"}, "heart-c10",
             footprint="Capacitor_SMD:C_0603_1608Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM188R71E104KA01%23"),
        comp(R, "R7", "10k 1% RC0603FR-0710KL GPIO0 pull-up", 225, 185,
             {"1": "3V3_MCU", "2": "GPIO0"}, "heart-r7",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/content/datasheet/asset/file/PYU-RC_GROUP_51_ROHS_L"),
        comp(R, "R15", "1k 1% RC0603FR-071KL", 270, 185,
             {"1": "USER_BTN_GPIO4", "2": "USER_BTN_SW"}, "heart-r15",
             footprint="Resistor_SMD:R_0603_1608Metric",
             datasheet="https://yageogroup.com/component-documentation/download/specsheet/RC0603FR-071KL"),
        comp(SW, "SW3", "SKRTLAE010", 270, 210,
             {"1": "USER_BTN_SW", "2": "GND"}, "heart-sw3",
             footprint="Button_Switch_SMD:SW_Push_1P1T-MP_NO_Horizontal_Alps_SKRTLAE010",
             datasheet="https://tech.alpsalpine.com/cms.media/product_spec_skrtlae010_en_1db35b7ed3.pdf"),
        comp(ESP_STD, "U5", "ESP32-S3-WROOM-1-N8", 310, 145, {
            "1": "GND", "40": "GND", "41": "GND", "2": "3V3_MCU", "3": "ESP_EN", "4": "USER_BTN_GPIO4", "27": "GPIO0",
            "36": "CH340_TX_TO_ESP_RX", "37": "ESP_TX_TO_CH340_RX",
            "10": "ESP_TX_TO_RADAR_RX", "11": "RADAR_TX_TO_ESP_RX", "25": "GPIO48_RGB",
        }, "heart-u5"),
        comp(C, "C7", "10uF/25V X7R GRM32DR71E106KA12L", 280, 90,
             {"1": "3V3_MCU", "2": "GND"}, "heart-c7",
             footprint="Capacitor_SMD:C_1210_3225Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM32DR71E106KA12%23"),
        comp(C, "C8", "100nF/25V X7R GRM188R71E104KA01D", 305, 90,
             {"1": "3V3_MCU", "2": "GND"}, "heart-c8",
             footprint="Capacitor_SMD:C_0603_1608Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM188R71E104KA01%23"),
        comp(RGB_STD, "D3", "WS2812B-2020-V6", 375, 205,
             {"4": "3V3_MCU", "2": "GND", "3": "GPIO48_RGB"}, "heart-d3"),
        comp(C, "C9", "100nF/25V X7R GRM188R71E104KA01D", 375, 235,
             {"1": "3V3_MCU", "2": "GND"}, "heart-c9",
             footprint="Capacitor_SMD:C_0603_1608Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM188R71E104KA01%23"),
        comp(DEBUG, "J2", "TEST POINTS", 380, 65, {
            "1": "+5V", "2": "3V3_MCU", "3": "RADAR_VCC", "4": "GND",
            "5": "ESP_TX_TO_CH340_RX", "6": "CH340_TX_TO_ESP_RX", "7": "ESP_EN", "8": "GPIO0",
        }, "heart-j2",
             footprint="Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical",
             datasheet="https://www.hlktech.com/Goods-337.html", mpn="N/A"),
    ]


def heart_components():
    return [
        *tps_power("U2", 150, 70, "RADAR_VCC"),
        comp(PWR_FLAG, "#FLG4", "PWR_FLAG RADAR", 245, 30,
             {"1": "RADAR_VCC"}, "heart-flag-radar"),
        comp(LD6002, "M1", "HLK-LD6002 2.00mm 1x08", 330, 140,
             {"1": "RADAR_VCC", "2": "GND", "3": "GND",
              "7": "RADAR_TX_TO_ESP_RX", "8": "ESP_TX_TO_RADAR_RX"}, "heart-m1",
             footprint="Connector_PinSocket_2.00mm:PinSocket_1x08_P2.00mm_Vertical",
             datasheet="https://www.hlktech.com/Goods-337.html", mpn="HLK-LD6002"),
        comp(C, "C101", "100nF/25V X7R GRM188R71E104KA01D AT MODULE", 280, 105,
             {"1": "RADAR_VCC", "2": "GND"}, "heart-c101",
             footprint="Capacitor_SMD:C_0603_1608Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM188R71E104KA01%23"),
        comp(C, "C102", "22uF/25V X7R GRM32ER71E226KE15L", 280, 135,
             {"1": "RADAR_VCC", "2": "GND"}, "heart-c102",
             footprint="Capacitor_SMD:C_1210_3225Metric",
             datasheet="https://www.murata.com/en-us/products/productdetail?partno=GRM32ER71E226KE15%23"),
        comp(TP, "TP101", "RADAR TX", 385, 115, {"1": "RADAR_TX_TO_ESP_RX"}, "heart-tp101",
             footprint="TestPoint:TestPoint_THTPad_D1.5mm_Drill0.7mm", mpn="N/A"),
        comp(TP, "TP102", "RADAR RX", 385, 155, {"1": "ESP_TX_TO_RADAR_RX"}, "heart-tp102",
             footprint="TestPoint:TestPoint_THTPad_D1.5mm_Drill0.7mm", mpn="N/A"),
        comp(TP, "TP103", "RADAR_VCC", 280, 170, {"1": "RADAR_VCC"}, "heart-tp103",
             footprint="TestPoint:TestPoint_THTPad_D1.5mm_Drill0.7mm", mpn="N/A"),
    ]


def fall_components():
    return [
        comp(FALL, "M1", "PURCHASED FALL RADAR MODULE; MODEL TBD", 205, 90,
             {"VCC": "RADAR_VCC", "GND": "GND", "BOOT1": "P19_BOOT1",
              "TX0": "RADAR_TX_TO_ESP_RX", "RX0": "ESP_TX_TO_RADAR_RX"}, "fall-m1"),
        comp(R, "R101", "0R FIT: P19/BOOT1 TO GND", 137, 80, {"1": "P19_BOOT1", "2": "GND"}, "fall-r101"),
        comp(C, "C101", "DECOUPLING TBD", 137, 112, {"1": "RADAR_VCC", "2": "GND"}, "fall-c101"),
        comp(TP, "TP101", "RADAR TX", 290, 75, {"1": "RADAR_TX_TO_ESP_RX"}, "fall-tp101"),
        comp(TP, "TP102", "RADAR RX", 290, 110, {"1": "ESP_TX_TO_RADAR_RX"}, "fall-tp102"),
        comp(TP, "TP103", "VCC TBD", 137, 140, {"1": "RADAR_VCC"}, "fall-tp103"),
    ]


def lib_symbol(d: SymbolDef | ExternalDef, external=False):
    if isinstance(d, ExternalDef):
        raw = d.raw
        if external:
            raw = raw.replace(f'(symbol "{d.lib_id}"', f'(symbol "{d.lib_id.split(":")[-1]}"', 1)
        return "\n".join("  " + line if line.strip() else line for line in raw.splitlines())
    symbol_name = d.name if external else f"aixs:{d.name}"
    out = [f'  (symbol "{symbol_name}"', '    (pin_names (offset 0.5))',
           '    (exclude_from_sim no) (in_bom yes) (on_board yes)']
    for name, value, y, hide in (
        ("Reference", d.prefix, -d.height / 2 - 3, d.prefix == "#PWR"),
        ("Value", d.value, d.height / 2 + 3, False),
        ("Footprint", "", 0, True),
        ("Datasheet", "TBD", 0, True),
        ("Description", "AI Xiangshou review symbol; footprint and production pin mapping TBD", 0, True),
    ):
        out.append(f'    (property "{name}" "{esc(value)}" (at 0 {y} 0)\n{effects(1.27, hide=hide)}\n    )')
    out.append(f'    (symbol "{d.name}_0_1"')
    x0, y0, x1, y1 = -d.width / 2, -d.height / 2, d.width / 2, d.height / 2
    if d.shape in ("block", "r"):
        out.append(f'      (rectangle (start {x0} {y0}) (end {x1} {y1}) (stroke (width 0.254) (type default)) (fill (type none)))')
    elif d.shape == "c":
        out += [f'      (polyline (pts (xy -3 -2.5) (xy 3 -2.5)) (stroke (width 0.254) (type default)) (fill (type none)))',
                f'      (polyline (pts (xy -3 2.5) (xy 3 2.5)) (stroke (width 0.254) (type default)) (fill (type none)))']
    elif d.shape == "switch":
        out += [f'      (circle (center -4 0) (radius 0.8) (stroke (width 0.2) (type default)) (fill (type none)))',
                f'      (circle (center 4 0) (radius 0.8) (stroke (width 0.2) (type default)) (fill (type none)))',
                f'      (polyline (pts (xy -3.2 -0.8) (xy 2.5 -4)) (stroke (width 0.254) (type default)) (fill (type none)))']
    elif d.shape == "tp":
        out.append('      (circle (center 0 0) (radius 1.5) (stroke (width 0.254) (type default)) (fill (type none)))')
    out.append('    )')
    out.append(f'    (symbol "{d.name}_1_1"')
    for pin in d.pins:
        x = x0 if pin.side == "left" else x1
        angle = 0 if pin.side == "left" else 180
        out.append(f'      (pin {pin.electrical} line (at {x} {pin.y} {angle}) (length 2.54)')
        out.append(f'        (name "{esc(pin.name)}" {effects(1.0)})')
        out.append(f'        (number "{esc(pin.number)}" {effects(1.0)})')
        out.append('      )')
    out += ['    )', '    (embedded_fonts no)', '  )']
    return "\n".join(out)


def global_label(name, x, y, angle, key):
    justify = "right" if angle == 180 else "left"
    return (f'  (global_label "{esc(name)}" (shape passive) (at {x} {y} {angle})\n'
            f'    {effects(1.0, justify)}\n    (uuid "{uid(key)}")\n'
            f'    (property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {x} {y} 0) {effects(1.0, hide=True)})\n  )')


def component_instance(c: Component, project: str, path: str):
    d = c.definition
    lib_id = d.lib_id if isinstance(d, ExternalDef) else f"aixs:{d.name}"
    footprint = c.footprint or (d.footprint if isinstance(d, ExternalDef) else "")
    datasheet = c.datasheet if c.datasheet != "TBD" else (d.datasheet if isinstance(d, ExternalDef) else "TBD")
    in_bom = "no" if c.reference.startswith("TP") else "yes"
    out = ['  (symbol', f'    (lib_id "{lib_id}")', f'    (at {c.x} {c.y} 0)',
           f'    (unit 1) (exclude_from_sim no) (in_bom {in_bom}) (on_board yes) (dnp no)',
           f'    (uuid "{uid("symbol-" + c.key)}")']
    for name, value, y, hide in (
        ("Reference", c.reference, -d.height / 2 - 4, c.reference.startswith("#")),
        ("Value", c.value, d.height / 2 + 4, False),
        ("Footprint", footprint, 0, True),
        ("Datasheet", datasheet, 0, True),
        ("MPN", c.mpn, 0, True),
        ("Description", "AI相守设计评审稿；未获生产放行", 0, True),
    ):
        out.append(f'    (property "{name}" "{esc(value)}" (at {c.x} {c.y + y} 0)\n{effects(1.1, hide=hide)}\n    )')
    for pin in d.pins:
        out.append(f'    (pin "{pin.number}" (uuid "{uid(c.key + "-pin-" + pin.number)}"))')
    out += ['    (instances', f'      (project "{project}"', f'        (path "{path}"',
            f'          (reference "{c.reference}") (unit 1)', '        )', '      )', '    )', '  )']
    return "\n".join(out)


def sheet_symbol(project, root_uuid, sheet_uuid, variant_file, variant_name):
    return f'''  (sheet
    (at 280 225) (size 80 22) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)
    (stroke (width 0.254) (type solid)) (fill (color 0 0 0 0.0))
    (uuid "{sheet_uuid}")
    (property "Sheetname" "{variant_name}" (at 280 223 0) {effects(1.5, "left bottom")})
    (property "Sheetfile" "{variant_file}" (at 280 248 0) {effects(1.2, "left top")})
    (instances (project "{project}" (path "/{root_uuid}" (page "2"))))
  )'''


def schematic(path: Path, project: str, root_uuid: str, instance_path: str, title: str,
              components, notes, used_defs, child_sheet=None, page="1"):
    lines = ['(kicad_sch', '  (version 20250114)', '  (generator "eeschema")',
             '  (generator_version "10.0")', f'  (uuid "{root_uuid}")', '  (paper "A3")',
             f'  (title_block (title "{esc(title)}") (date "2026-11-11") (rev "B-PROTO-PCB")',
             '    (comment 1 "AI相守 - 原理图与工程原型 PCB 评审")',
             '    (comment 2 "未获投板或生产放行 / 采购结构测试 TBD 仍须关闭")',
             '    (comment 3 "原生 KiCad 工程；由设计源生成并经 kicad-cli 验证")', '  )',
             '  (lib_symbols']
    for d in used_defs:
        lines.append(lib_symbol(d))
    lines.append('  )')
    for c in components:
        lines.append(component_instance(c, project, instance_path))
        seen = {}
        for pin in c.definition.pins:
            x, y = c.pin_xy(pin)
            net = c.nets.get(pin.number)
            if net is None:
                if pin.electrical != "no_connect" and (x, y) not in seen:
                    lines.append(f'  (no_connect (at {x} {y}) (uuid "{uid("nc-" + c.key + "-" + pin.number)}"))')
                    seen[(x, y)] = None
                continue
            if (x, y) in seen:
                if seen[(x, y)] != net:
                    raise ValueError(f"Conflicting stacked pins on {c.reference} at {(x, y)}")
                continue
            seen[(x, y)] = net
            (px, py), (lx, ly) = label_position(c, pin)
            lines.append(
                f'  (wire (pts (xy {px} {py}) (xy {lx} {ly})) '
                f'(stroke (width 0.254) (type default)) (uuid "{uid("wire-" + c.key + "-" + pin.number)}"))'
            )
            lines.append(global_label(net, lx, ly, pin_label_angle(pin), f"label-{c.key}-{pin.number}"))
    for index, (text, x, y, size) in enumerate(notes):
        lines.append(f'  (text "{esc(text)}" (at {x} {y} 0) {effects(size, "left top")} (uuid "{uid(project + "-note-" + str(index))}"))')
    if child_sheet:
        lines.append(child_sheet)
        lines.append('  (sheet_instances (path "/" (page "1")))')
    lines += ['  (embedded_fonts no)', ')']
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_project(folder: Path, stem: str):
    data = {
        "meta": {"filename": f"{stem}.kicad_pro", "version": 1},
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "board": {
            "design_settings": {
                "rules": {
                    "min_hole_clearance": 0.15,
                    "min_hole_to_hole": 0.15,
                    "min_through_hole_diameter": 0.2,
                    "min_via_diameter": 0.45,
                    "min_track_width": 0.2,
                }
            }
        },
        "schematic": {"annotate_start_num": 0, "drawing": {"default_text_size": 50.0}},
        "sheets": [],
    }
    (folder / f"{stem}.kicad_pro").write_text(json.dumps(data, indent=2), encoding="utf-8")
    library = ['(kicad_symbol_lib', '  (version 20231120)', '  (generator "eeschema")',
               '  (generator_version "9.0")']
    library.extend(lib_symbol(d, external=True) for d in sorted(DEFS.values(), key=lambda item: item.name))
    library.append(lib_symbol(ESD_STD, external=True))
    library.append(')')
    (folder / "aixs.kicad_sym").write_text("\n".join(library) + "\n", encoding="utf-8")
    (folder / "sym-lib-table").write_text(
        '(sym_lib_table\n  (version 7)\n'
        '  (lib (name "aixs")(type "KiCad")(uri "${KIPRJMOD}/aixs.kicad_sym")'
        '(options "")(descr "AI Xiangshou design-review functional symbols"))\n)\n',
        encoding="utf-8",
    )


def build_variant(folder_name, stem, variant_file, variant_name, title, variant_components, variant_notes,
                  common_component_list=None, common_note_list=None):
    folder = ROOT / folder_name
    folder.mkdir(parents=True, exist_ok=True)
    root_uuid = uid(stem + "-root")
    sheet_uuid = uid(stem + "-sheet")
    write_project(folder, stem)
    if common_note_list is None:
        common_note_list = [
            ("COMMON PAGE - USB-C POWER / ESP32-S3 / CH340C UART0 / BOOT & RESET", 25, 15, 2.0),
            ("DESIGN REVIEW ONLY - NOT A PRODUCTION-READY SCHEMATIC", 25, 21, 1.6),
            ("USB-C source design target: 5 V / 3 A. Verify concurrent MCU and radar peaks, peak duration, thermal and adapter budget.", 25, 250, 1.25),
            ("UART0: GPIO44 RX <- CH340C TXD; GPIO43 TX -> CH340C RXD. Radar UART: GPIO18 RX <- radar TX0; GPIO17 TX -> radar RX0.", 25, 258, 1.15),
            ("Layout notes only: ESP32 antenna keep-out; 60 GHz radar antenna direction and enclosure; short radar decoupling loop. No PCB layout in this deliverable.", 25, 274, 1.2),
        ]
    if common_component_list is None:
        common_component_list = common_components()
    common_defs = sorted({c.definition for c in common_component_list}, key=lambda d: d.name)
    schematic(folder / f"{stem}.kicad_sch", stem, root_uuid, f"/{root_uuid}",
              f"{title} - 共用底板", common_component_list, common_note_list, common_defs,
              sheet_symbol(stem, root_uuid, sheet_uuid, variant_file, variant_name))
    schematic(folder / variant_file, stem, uid(stem + "-variant-root"), f"/{root_uuid}/{sheet_uuid}",
              f"{title} - 雷达差异", variant_components, variant_notes,
              sorted({c.definition for c in variant_components}, key=lambda d: d.name))


def build_heart():
    heart_common_notes = [
        ("心率设备共用底板：USB-C / ESP32-S3 / CH340C / 自动下载", 25, 12, 2.0),
        ("仅授权工程原型 PCB；未关闭的采购、结构和测试 TBD 仍禁止投板或生产放行", 25, 19, 1.5),
        ("SW3 独立用户键（侧按）：USER_BTN_GPIO4 接 U5-4；释放约3.3V，按下经R15=1k拉低约0.30V；R14=10k上拉，C10=100nF，固件另做30ms消抖", 25, 248, 1.15),
        ("维护需拆壳：J2-4=公共GND；J2-8↔J2-4=BOOT；J2-7↔J2-4=RESET", 330, 105, 1.15),
        ("仅用绝缘跳线/治具短接；外壳可达性与共同坐标系CAD仍未关闭，不代表机械匹配通过", 330, 112, 1.1),
        ("U1：TPS62130ARGTR；L1=XAL5030-222MEC；输入/输出电容按 MPN 与 DC Bias 复核；R1/R2=312k/100k、0.1%，标称 3.296 V", 25, 255, 1.2),
        ("UART0：GPIO44 RX <- CH340C TXD；GPIO43 TX -> CH340C RXD。雷达：GPIO18 RX <- M1 Pin7/TX0；GPIO17 TX -> M1 Pin8/RX0", 25, 262, 1.2),
        ("自动下载按 Espressif 双三极管参考：DTR/RTS 交叉接发射极；两路同时有效时 EN=1、GPIO0=1，不持续复位", 25, 269, 1.15),
        ("GPIO48 驱动 WS2812B-2020-V6：3.3 V 供电，VIH=0.55VDD=1.815 V < ESP VOH(min)=2.64 V；单灯 DOUT 不连接。USB-C Rd 不保证 3 A", 25, 276, 1.15),
        ("本 USB-C/CH340C 口仅用于烧录与 UART0 日志，不是雷达 CP2102 数据口；PCB 须保留 ESP32 与雷达天线净空", 25, 283, 1.15),
    ]
    heart_notes = [
        ("LD6002 心率/呼吸差异页：独立电源 + 外购模组 + UART", 25, 15, 2.0),
        ("RADAR_VCC = 3.3 V nominal; table 3.1-3.5 V; V1.1 operating note stricter 3.2-3.4 V; >=1 A; module-end ripple <=50 mV; DCDC >=2 MHz.", 25, 24, 1.25),
        ("UART IO = 3.3 V。M1 Pin7/TX0 -> GPIO18 RX；M1 Pin8/RX0 <- GPIO17 TX；方向由 RADAR_TX_TO_ESP_RX / ESP_TX_TO_RADAR_RX 表达", 25, 31, 1.2),
        ("V1.1(2024-12)=115200；V1.0(2023-09)/产品页=1382400；当前固件=115200-8N1；实际采购件波特率与固件版本仍为联调 TBD", 25, 38, 1.2),
        ("U2 采用 TPS62130ARGTR；FSW=Low=2.5 MHz，DEF=Low=标称输出；R201/R202=312k/100k、0.1%，标称 3.296 V，全误差预算 3.2153-3.3934 V", 25, 205, 1.2),
        ("C101/C102 必须靠近模组电源脚；纹波在模组脚测量。2.2uH 与总输出电容的有效值/直流偏压须按 TI 表 9-2 复核", 25, 214, 1.2),
        ("V1.1 要求 BOOT1=0、BOOT0=1：M1 Pin3/P19 已在底板接 GND，BOOT0 用模组内部上拉；实际采购件启动仍须核对", 25, 223, 1.2),
        ("装配边界：M1 是 separately purchased complete radar module（外购完整雷达模组）；不设计其内部 60 GHz 射频与信号处理", 25, 232, 1.2),
        ("工程原型接口为 2.00mm 1x08，Pin4/TX2、Pin5/AIO1、Pin6/SCL0 明确不连接；实物、固定孔和天线结构仍为 TBD", 25, 241, 1.2),
        ("本页只含 LD6002 心率、呼吸、在床/离床和体动接口；不含 SOS 音频、电池或跌倒雷达电路", 25, 250, 1.2),
    ]
    build_variant(
        "heart-monitor", "ai-xiangshou-heart", "ld6002.kicad_sch", "LD6002 HEART VARIANT",
        "AI相守卧室心率监测设备", heart_components(), heart_notes,
        heart_common_components(), heart_common_notes,
    )


def build_fall():
    fall_notes = [
        ("FALL DETECTION VARIANT - VERIFIED TEST WIRING + OPEN ITEMS", 30, 22, 2.0),
        ("M1 identity: LD6003C / FD200-V-AD; exact module MODEL TBD. VCC TBD; current, ripple, connector pin numbers and footprint TBD.", 30, 35, 1.35),
        ("Existing project test wiring only: TX0 -> GPIO18 RX; RX0 <- GPIO17 TX; GND common; P19/BOOT1 must be grounded. UART 115200-8N1.", 30, 47, 1.3),
        ("R101 is fitted as 0R so P19_BOOT1 has a deterministic ground strap and can be opened for authorized debug. Do not leave BOOT1 floating.", 30, 59, 1.25),
        ("RADAR_VCC remains connected to the independent U2 rail, but U2 output voltage and all power parts are TBD until the actual fall module label and datasheet are confirmed.", 30, 156, 1.25),
        ("The local docs/LD6003上位机/ld6003_manual.pdf describes a vital-signs/sleep radar. It is NOT accepted as evidence for this fall variant pinout or power specification.", 30, 171, 1.25),
        ("Direct UART wiring reflects the tested unit. Production UART voltage level must still be checked against the confirmed module specification.", 30, 185, 1.25),
        ("Assembly boundary: M1 is a separately purchased complete radar module mounted to the carrier board. No 60 GHz radar-internal circuit is designed here.", 30, 198, 1.2),
        ("Board-to-module connector/pin header, pin mapping and mechanical fixing are TBD against the purchased module. No SOS audio, battery or LD6002 circuit; review draft only.", 30, 211, 1.15),
    ]
    build_variant(
        "fall-monitor", "ai-xiangshou-fall", "fall-radar.kicad_sch", "FALL RADAR VARIANT",
        "AI Xiangshou Fall Monitor", fall_components(), fall_notes,
    )


def main():
    import sys
    selected = sys.argv[1] if len(sys.argv) > 1 else "all"
    if selected not in ("heart", "fall", "all"):
        raise SystemExit("Usage: python generate_schematics.py [heart|fall|all]")
    if selected in ("heart", "all"):
        build_heart()
    if selected in ("fall", "all"):
        build_fall()
    print(f"Generated {selected} native KiCad project(s) under {ROOT}")


if __name__ == "__main__":
    main()
