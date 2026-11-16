from pathlib import Path
import hashlib
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
HEART = ROOT / "heart-monitor"
FALL = ROOT / "fall-monitor"


class SchematicDeliverableTests(unittest.TestCase):
    def test_native_projects_exist(self):
        for folder, stem, variant in (
            (HEART, "ai-xiangshou-heart", "ld6002"),
            (FALL, "ai-xiangshou-fall", "fall-radar"),
        ):
            with self.subTest(folder=folder):
                self.assertTrue((folder / f"{stem}.kicad_pro").is_file())
                self.assertTrue((folder / f"{stem}.kicad_sch").is_file())
                self.assertTrue((folder / f"{variant}.kicad_sch").is_file())
                self.assertTrue((folder / "aixs.kicad_sym").is_file())
                self.assertTrue((folder / "sym-lib-table").is_file())

    def test_common_page_has_required_firmware_interfaces(self):
        for folder, stem in (
            (HEART, "ai-xiangshou-heart"),
            (FALL, "ai-xiangshou-fall"),
        ):
            with self.subTest(folder=folder):
                text = (folder / f"{stem}.kicad_sch").read_text(encoding="utf-8")
                for token in (
                    "CH340C", "ESP32-S3-WROOM", "GPIO17", "GPIO18",
                    "GPIO43", "GPIO44", "GPIO48", "GPIO0", "ESP_EN",
                    "3V3_MCU", "RADAR_VCC", "ESP_TX_TO_RADAR_RX",
                    "RADAR_TX_TO_ESP_RX", "USB-C", "TBD",
                ):
                    self.assertIn(token, text)

    def test_heart_page_freezes_only_verified_ld6002_requirements(self):
        text = (HEART / "ld6002.kicad_sch").read_text(encoding="utf-8")
        for token in (
            "HLK-LD6002", "3.1-3.5 V", ">=1 A", "<=50 mV",
            ">=2 MHz", "1382400", "115200", "TBD",
            "RADAR_TX_TO_ESP_RX", "ESP_TX_TO_RADAR_RX",
            "2.00mm 1x08", "P19/BOOT1", "separately purchased complete radar module",
        ):
            self.assertIn(token, text)

    def test_fall_page_keeps_model_and_power_open_but_boot_grounded(self):
        text = (FALL / "fall-radar.kicad_sch").read_text(encoding="utf-8")
        for token in (
            "LD6003C / FD200-V-AD", "MODEL TBD", "VCC TBD",
            "P19_BOOT1", "GND", "115200", "TBD",
            "RADAR_TX_TO_ESP_RX", "ESP_TX_TO_RADAR_RX",
            "PURCHASED", "separately purchased complete radar module",
        ):
            self.assertIn(token, text)

    def test_design_documents_state_review_only_boundary(self):
        design = (ROOT / "hardware-design.md").read_text(encoding="utf-8")
        pending = (ROOT / "tbd-register.md").read_text(encoding="utf-8")
        self.assertIn("工程原型", design)
        self.assertIn("未获生产放行", design)
        self.assertIn("68×68 mm", design)
        self.assertIn("ld6003_manual.pdf", pending)
        self.assertIn("不能作为跌倒版", pending)

    def test_exported_netlists_have_exact_signal_directions(self):
        expectations = {
            "ai-xiangshou-heart": {
                "RADAR_TX_TO_ESP_RX": {("M1", "7"), ("U5", "11"), ("TP101", "1")},
                "ESP_TX_TO_RADAR_RX": {("M1", "8"), ("U5", "10"), ("TP102", "1")},
                "CH340_TX_TO_ESP_RX": {("U3", "2"), ("U5", "36"), ("J2", "6")},
                "ESP_TX_TO_CH340_RX": {("U3", "3"), ("U5", "37"), ("J2", "5")},
                "GPIO48_RGB": {("U5", "25"), ("D3", "3")},
                "3V3_MCU": {("U1", "14"), ("U3", "16"), ("U3", "4"), ("U5", "2")},
            },
            "ai-xiangshou-fall": {
                "RADAR_TX_TO_ESP_RX": {("M1", "TX0"), ("U5", "IO18"), ("TP101", "1")},
                "ESP_TX_TO_RADAR_RX": {("M1", "RX0"), ("U5", "IO17"), ("TP102", "1")},
                "P19_BOOT1": {("M1", "BOOT1"), ("R101", "1")},
            },
        }
        for stem, nets in expectations.items():
            text = (ROOT / "review" / "netlist" / f"{stem}.net").read_text(encoding="utf-8")
            for net_name, required_nodes in nets.items():
                with self.subTest(stem=stem, net=net_name):
                    nodes = self.net_nodes(text, net_name)
                    self.assertTrue(nodes, f"missing net {net_name}")
                    self.assertTrue(required_nodes.issubset(nodes), (net_name, required_nodes - nodes, nodes))
            if stem == "ai-xiangshou-fall":
                self.assertIn(("R101", "2"), self.net_nodes(text, "GND"))

    def test_erc_has_no_library_footprint_or_grid_warnings(self):
        for stem in ("ai-xiangshou-heart", "ai-xiangshou-fall"):
            report = (ROOT / "review" / "erc" / f"{stem}.rpt").read_text(encoding="utf-8")
            for violation in ("lib_symbol_issues", "footprint_link_issues", "endpoint_off_grid"):
                self.assertNotIn(violation, report, f"{stem}: {violation}")


    @staticmethod
    def net_nodes(text, net_name):
        match = re.search(
            rf'\(net\s+\(code "\d+"\)\s+\(name "{re.escape(net_name)}"\)(.*?)\n\s*\)\s*\n\s*\(net\s|\Z',
            text,
            re.DOTALL,
        )
        if match is None or match.group(1) is None:
            return set()
        return set(re.findall(r'\(ref "([^"]+)"\)\s+\(pin "([^"]+)"\)', match.group(1)))

    def test_tvs_cathode_faces_protected_rail(self):
        text = (ROOT / "review" / "netlist" / "ai-xiangshou-heart.net").read_text(encoding="utf-8")
        self.assertIn(("D1", "1"), self.net_nodes(text, "+5V"))
        self.assertIn(("D1", "2"), self.net_nodes(text, "GND"))

    def test_real_module_pin_mapping_and_uart_direction(self):
        expectations = {
            "ESP_TX_TO_RADAR_RX": {("U5", "10"), ("M1", "8")},
            "RADAR_TX_TO_ESP_RX": {("U5", "11"), ("M1", "7")},
            "GPIO48_RGB": {("U5", "25")},
            "GPIO0": {("U5", "27")},
            "CH340_TX_TO_ESP_RX": {("U3", "2"), ("U5", "36")},
            "ESP_TX_TO_CH340_RX": {("U3", "3"), ("U5", "37")},
        }
        text = (ROOT / "review" / "netlist" / "ai-xiangshou-heart.net").read_text(encoding="utf-8")
        for net_name, required_nodes in expectations.items():
            with self.subTest(net=net_name):
                self.assertTrue(required_nodes.issubset(self.net_nodes(text, net_name)))
        schematic = (HEART / "ai-xiangshou-heart.kicad_sch").read_text(encoding="utf-8")
        self.assertIn('lib_id "RF_Module:ESP32-S3-WROOM-1"', schematic)
        self.assertIn('lib_id "Interface_USB:CH340C"', schematic)

    def test_variant_pages_own_radar_power(self):
        common = (HEART / "ai-xiangshou-heart.kicad_sch").read_text(encoding="utf-8")
        radar = (HEART / "ld6002.kicad_sch").read_text(encoding="utf-8")
        self.assertNotIn('property "Reference" "U2"', common)
        self.assertIn('property "Reference" "U2"', radar)

    def test_auto_download_matches_espressif_reference(self):
        text = (ROOT / "review" / "netlist" / "ai-xiangshou-heart.net").read_text(encoding="utf-8")
        expectations = {
            "DTR_N": {("R10", "1"), ("Q2", "2")},
            "DTR_BASE": {("R10", "2"), ("Q1", "1")},
            "RTS_N": {("R12", "1"), ("Q1", "2")},
            "RTS_BASE": {("R12", "2"), ("Q2", "1")},
            "ESP_EN_OD": {("Q1", "3"), ("R8", "1")},
            "GPIO0_OD": {("Q2", "3"), ("R13", "1")},
            "ESP_EN": {("R8", "2"), ("U5", "3")},
            "GPIO0": {("R13", "2"), ("U5", "27")},
        }
        for net_name, required_nodes in expectations.items():
            with self.subTest(net=net_name):
                self.assertTrue(required_nodes.issubset(self.net_nodes(text, net_name)))

    def test_heart_user_button_gpio4_and_maintenance_access(self):
        schematic = (HEART / "ai-xiangshou-heart.kicad_sch").read_text(encoding="utf-8")
        netlist = (ROOT / "review" / "netlist" / "ai-xiangshou-heart.net").read_text(encoding="utf-8")
        for reference in ("SW3", "R14", "C10", "R15"):
            with self.subTest(required_component=reference):
                self.assertIsNotNone(self.component(schematic, reference)[0])
        expected_nets = {
            "USER_BTN_GPIO4": {("U5", "4"), ("R14", "2"), ("C10", "1"), ("R15", "1")},
            "USER_BTN_SW": {("R15", "2"), ("SW3", "1")},
            "GPIO0": {("U5", "27"), ("R7", "2"), ("R13", "2"), ("J2", "8")},
            "ESP_EN": {("U5", "3"), ("R6", "2"), ("C6", "1"), ("R8", "2"), ("J2", "7")},
            "DTR_N": {("R10", "1"), ("Q2", "2")},
            "DTR_BASE": {("R10", "2"), ("Q1", "1")},
            "RTS_N": {("R12", "1"), ("Q1", "2")},
            "RTS_BASE": {("R12", "2"), ("Q2", "1")},
            "ESP_EN_OD": {("Q1", "3"), ("R8", "1")},
            "GPIO0_OD": {("Q2", "3"), ("R13", "1")},
        }
        for net_name, required_nodes in expected_nets.items():
            with self.subTest(net=net_name):
                self.assertTrue(required_nodes.issubset(self.net_nodes(netlist, net_name)))
        self.assertIn(("R14", "1"), self.net_nodes(netlist, "3V3_MCU"))
        self.assertIn(("C10", "2"), self.net_nodes(netlist, "GND"))
        self.assertIn(("SW3", "2"), self.net_nodes(netlist, "GND"))
        self.assertIn(("J2", "4"), self.net_nodes(netlist, "GND"))
        self.assertNotIn("unconnected-(U5-IO4-Pad4)", netlist)
        self.assertNotRegex(netlist, r'\(ref "U5"\)\s+\(pin "4"\)[^\n]*\(pintype "[^"]*no_connect')

        expected_parts = {
            "R14": ("10k 1%", "RC0603FR-0710KL", "Resistor_SMD:R_0603_1608Metric"),
            "C10": ("100nF/25V X7R", "GRM188R71E104KA01D", "Capacitor_SMD:C_0603_1608Metric"),
            "R15": ("1k 1%", "RC0603FR-071KL", "Resistor_SMD:R_0603_1608Metric"),
            "SW3": ("B3U-3000P", "B3U-3000P", "Button_Switch_SMD:SW_SPST_B3U-3000P"),
        }
        for reference, (value, mpn, footprint) in expected_parts.items():
            with self.subTest(reference=reference):
                _, block = self.component(schematic, reference)
                self.assertEqual(value, self.property_value(block, "Value"))
                self.assertEqual(mpn, self.property_value(block, "MPN"))
                self.assertEqual(footprint, self.property_value(block, "Footprint"))
                self.assertTrue(self.property_value(block, "Datasheet").startswith("https://"))
        for net_name in ("GPIO0", "ESP_EN"):
            self.assertFalse({("SW3", "1"), ("SW3", "2")}.intersection(self.net_nodes(netlist, net_name)))
        for reference in ("SW1", "SW2"):
            self.assertIsNone(self.component(schematic, reference)[0])
            self.assertNotIn(f'(ref "{reference}")', netlist)
        for token in ("J2-8↔J2-4=BOOT", "J2-7↔J2-4=RESET", "J2-4=公共GND", "拆壳"):
            self.assertIn(token, schematic)

    def test_schematic_suite_has_no_task_ledger_dependency(self):
        source = Path(__file__).read_text(encoding="utf-8")
        forbidden = (
            "." + "superpowers",
            "drax-" + "storm-impulse",
            "task-2-" + "report.md",
        )
        for token in forbidden:
            with self.subTest(forbidden_reference=token):
                self.assertNotIn(token, source)

    def test_heart_sw3_footprint_pad_counts_match_documents(self):
        footprint_path = Path(
            "D:/Dev/Tools/KiCad/10.0/share/kicad/footprints/Button_Switch_SMD.pretty/"
            "SW_SPST_B3U-3000P.kicad_mod"
        )
        footprint = footprint_path.read_text(encoding="utf-8")
        pads = re.findall(r'^\s*\(pad\s+"([^"]*)"\s+(\S+)', footprint, re.MULTILINE)
        actual = {
            name: sum(number == name for number, _ in pads)
            for name in ("1", "2", "MP")
        }
        actual["NPTH"] = sum(not number and kind == "np_thru_hole" for number, kind in pads)
        self.assertEqual({"1": 1, "2": 1, "MP": 0, "NPTH": 0}, actual)

        documents = {
            "hardware-design.md": (ROOT / "hardware-design.md").read_text(encoding="utf-8"),
        }
        for name, text in documents.items():
            with self.subTest(document=name):
                self.assertIn("Pin1/Pin2 两个 SMD 焊盘，无 NPTH、无 MP", text)
                self.assertNotIn("Pin1/Pin2 各有重复焊盘", text)
                self.assertNotIn("重复 Pin1/Pin2", text)

    def test_heart_yageo_search_html_is_only_client_shell_evidence(self):
        directory = ROOT / "evidence" / "heart"
        data = json.loads((directory / "sources.json").read_text(encoding="utf-8"))
        documents = {item["id"]: item for item in data["documents"]}
        search = documents["yageo-user-button-1k-search"]
        html = (directory / search["file"]).read_text(encoding="utf-8")
        for token in ("Total records", "Resistance", "1,000", "0.1W", "0.1 W"):
            with self.subTest(absent_from_raw_html=token):
                self.assertNotIn(token, html)
        visible = re.sub(r"<(script|style)\b.*?</\1>", "", html, flags=re.IGNORECASE | re.DOTALL)
        visible = re.sub(r"<[^>]+>", "\n", visible)
        self.assertNotIn(search["model"], visible)

        for token in ("Total records", "Resistance=", "0603(1608)", "±1%", "0.1W", "纸带"):
            with self.subTest(unsupported_manifest_claim=token):
                self.assertNotIn(token, search["supports"])
        self.assertIn("客户端渲染页面外壳", search["supports"])
        self.assertEqual("yageo-user-button-1k-spec", search.get("parameter_evidence"))
        self.assertIn("不作为R15参数依据", search["limitations"])
        spec = documents["yageo-user-button-1k-spec"]
        self.assertEqual("yageo-rc0603fr-071kl.pdf", spec["file"])
        for token in ("1kΩ", "±1%", "0603/1608", "0.1W"):
            self.assertIn(token, spec["supports"])

    def test_tps62130_power_reference_circuits(self):
        text = (ROOT / "review" / "netlist" / "ai-xiangshou-heart.net").read_text(encoding="utf-8")
        for ref, sw_net, fb_net, output_net, inductor, r_top, r_bottom in (
            ("U1", "U1_SW", "U1_FB", "3V3_MCU", "L1", "R1", "R2"),
            ("U2", "RADAR_SW", "RADAR_FB", "RADAR_VCC", "L2", "R201", "R202"),
        ):
            with self.subTest(ref=ref):
                self.assertTrue({(ref, "10"), (ref, "11"), (ref, "12")}.issubset(self.net_nodes(text, "+5V")))
                self.assertTrue({(ref, "1"), (ref, "2"), (ref, "3"), (inductor, "1")}.issubset(self.net_nodes(text, sw_net)))
                self.assertIn((inductor, "2"), self.net_nodes(text, output_net))
                self.assertTrue({(ref, "5"), (r_top, "2"), (r_bottom, "1")}.issubset(self.net_nodes(text, fb_net)))
                self.assertIn((r_top, "1"), self.net_nodes(text, output_net))
                self.assertIn((r_bottom, "2"), self.net_nodes(text, "GND"))
                self.assertIn((ref, "7"), self.net_nodes(text, "GND"))
                self.assertIn((ref, "8"), self.net_nodes(text, "GND"))
        for schematic in (
            (HEART / "ai-xiangshou-heart.kicad_sch").read_text(encoding="utf-8"),
            (HEART / "ld6002.kicad_sch").read_text(encoding="utf-8"),
        ):
            for token in ("TPS62130ARGTR", "2.2uH", "22uF", "3.3nF"):
                self.assertIn(token, schematic)
        self.assertIn("312k", (HEART / "ai-xiangshou-heart.kicad_sch").read_text(encoding="utf-8"))
        self.assertIn("312k", (HEART / "ld6002.kicad_sch").read_text(encoding="utf-8"))

    def test_heart_review_package_matches_source(self):
        package = ROOT.parent / "AI相守-雷达原理图评审稿"
        pairs = []
        for name in ("ai-xiangshou-heart.kicad_pro", "ai-xiangshou-heart.kicad_sch", "ld6002.kicad_sch", "aixs.kicad_sym", "sym-lib-table"):
            pairs.append((HEART / name, package / "heart-monitor" / name))
        for group, name in (
            ("netlist", "ai-xiangshou-heart.net"),
            ("erc", "ai-xiangshou-heart.rpt"),
        ):
            pairs.append((ROOT / "review" / group / name, package / "核对资料" / group / name))
        pairs.append((ROOT / "review" / "pdf" / "ai-xiangshou-heart.pdf", package / "独立PDF" / "ai-xiangshou-heart.pdf"))
        for name in ("ai-xiangshou-heart.svg", "ai-xiangshou-heart-LD6002 HEART VARIANT.svg"):
            pairs.append((ROOT / "review" / "svg" / "heart" / name, package / "SVG矢量图" / "heart" / name))
        pairs.append((HEART / "ai-xiangshou-heart.kicad_pcb", package / "heart-monitor" / "ai-xiangshou-heart.kicad_pcb"))
        for name in ("ai-xiangshou-heart-drc.json", "ai-xiangshou-heart-drc.rpt", "ai-xiangshou-heart-layout.png", "ai-xiangshou-heart-routed.png", "ai-xiangshou-heart-bom.csv", "ai-xiangshou-heart-cpl.csv", "ai-xiangshou-heart-3d-top.png", "ai-xiangshou-heart-3d-front.png", "ai-xiangshou-heart-3d-interface.png", "ai-xiangshou-heart-3d-before-top.png", "ai-xiangshou-heart-3d-before-front.png"):
            pairs.append((ROOT / "review" / "pcb" / name, package / "核对资料" / "pcb" / name))
        for src_name, pkg_name in (
            ("hardware-design.md", "硬件设计稿.md"),
            ("tbd-register.md", "待确认项.md"),
            ("verification-report.md", "验证报告.md"),
        ):
            pairs.append((ROOT / src_name, package / pkg_name))
        evidence_dir = ROOT / "evidence" / "heart"
        for source in evidence_dir.rglob("*"):
            if source.is_file():
                pairs.append((source, package / "核对资料" / "evidence" / "heart" / source.relative_to(evidence_dir)))
        for source, target in pairs:
            with self.subTest(target=target.name):
                self.assertTrue(target.is_file(), f"missing {target}")
                self.assertEqual(source.read_bytes(), target.read_bytes(), f"stale {target}")

    def test_erc_reports_zero_errors_and_warnings(self):
        for stem in ("ai-xiangshou-heart", "ai-xiangshou-fall"):
            report = (ROOT / "review" / "erc" / f"{stem}.rpt").read_text(encoding="utf-8")
            with self.subTest(stem=stem):
                match = re.search(r"ERC messages:\s*(\d+)\s+Errors\s+(\d+)\s+Warnings", report)
                self.assertIsNotNone(match)
                self.assertEqual((0, 0), tuple(int(value) for value in match.groups()))


    @staticmethod
    def component(text, reference):
        match = re.search(
            rf'\n  \(symbol\n\s+\(lib_id "([^"]+)"\)(.*?)(?=\n  \(symbol\n|\n  \(sheet|\n  \(embedded_fonts|\Z)',
            text,
            re.DOTALL,
        )
        for candidate in re.finditer(
            r'\n  \(symbol\n\s+\(lib_id "([^"]+)"\)(.*?)(?=\n  \(symbol\n|\n  \(sheet|\n  \(embedded_fonts|\Z)',
            text,
            re.DOTALL,
        ):
            block = candidate.group(0)
            if f'property "Reference" "{reference}"' in block:
                return candidate.group(1), block
        return None, ""

    @staticmethod
    def property_value(block, name):
        match = re.search(rf'\(property "{re.escape(name)}" "((?:\\.|[^"])*)"', block)
        return match.group(1) if match else ""

    def test_d2_uses_sc6_symbol_and_footprint(self):
        text = (HEART / "ai-xiangshou-heart.kicad_sch").read_text(encoding="utf-8")
        lib_id, block = self.component(text, "D2")
        self.assertEqual("aixs:USBLC6-2SC6", lib_id)
        self.assertEqual("USBLC6-2SC6", self.property_value(block, "Value"))
        self.assertEqual("Package_TO_SOT_SMD:SOT-23-6", self.property_value(block, "Footprint"))
        self.assertIn('(symbol "aixs:USBLC6-2SC6"', text)
        self.assertIn('(symbol "USBLC6-2SC6_0_0"', text)
        self.assertIn('(symbol "USBLC6-2SC6_1_1"', text)
        netlist = (ROOT / "review" / "netlist" / "ai-xiangshou-heart.net").read_text(encoding="utf-8")
        for net, pins in (
            ("USB_D+", {("D2", "1"), ("D2", "6")}),
            ("USB_D-", {("D2", "3"), ("D2", "4")}),
            ("GND", {("D2", "2")}),
            ("VBUS_RAW", {("D2", "5")}),
        ):
            with self.subTest(net=net):
                self.assertTrue(pins.issubset(self.net_nodes(netlist, net)))

    def test_heart_local_symbol_library_unit_names(self):
        text = (HEART / "aixs.kicad_sym").read_text(encoding="utf-8")
        self.assertIn('(symbol "USBLC6-2SC6"', text)
        self.assertIn('(symbol "USBLC6-2SC6_0_0"', text)
        self.assertIn('(symbol "USBLC6-2SC6_0_1"', text)
        self.assertIn('(symbol "USBLC6-2SC6_1_1"', text)
        self.assertNotIn('(symbol "aixs:USBLC6-2SC6"', text)
        self.assertIn('(property "Footprint" "Package_TO_SOT_SMD:SOT-23-6"', text)
        self.assertNotIn('(property "Footprint" "Package_TO_SOT_SMD:SOT-666"', text)
        self.assertIn('(property "Description" "Very low capacitance ESD protection diode, 2 data-line, SOT-23-6"', text)
        self.assertIn('(property "ki_fp_filters" "SOT?23*"', text)

    def test_heart_prototype_pcb_authorization_preserves_open_risks(self):
        pending = (ROOT / "tbd-register.md").read_text(encoding="utf-8")
        self.assertIn("PCB布局：允许（仅工程原型）", pending)
        open_blockers = set(re.findall(r'^\| (TBD-\d+) \| 阻塞 \| 未关闭 \|', pending, re.MULTILINE))
        self.assertEqual({"TBD-001", "TBD-012", "TBD-016", "TBD-017", "TBD-019"}, open_blockers)
        self.assertRegex(pending, r'\| TBD-014 \| 联调 \| 未关闭 \|')
        self.assertIn("不等于投板或量产放行", pending)


    def test_rgb_v6_symbol_logic_and_footprint(self):
        text = (HEART / "ai-xiangshou-heart.kicad_sch").read_text(encoding="utf-8")
        lib_id, block = self.component(text, "D3")
        self.assertEqual("LED:WS2812B-2020", lib_id)
        self.assertEqual("WS2812B-2020-V6", self.property_value(block, "Value"))
        self.assertEqual("WS2812B-2020-V6", self.property_value(block, "MPN"))
        self.assertEqual("LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm", self.property_value(block, "Footprint"))
        self.assertIn("a29e59ba4bc7e47e236b4d50b6c26345", self.property_value(block, "Datasheet"))
        netlist = (ROOT / "review" / "netlist" / "ai-xiangshou-heart.net").read_text(encoding="utf-8")
        self.assertIn(("D3", "4"), self.net_nodes(netlist, "3V3_MCU"))
        self.assertIn(("D3", "2"), self.net_nodes(netlist, "GND"))
        self.assertIn(("D3", "3"), self.net_nodes(netlist, "GPIO48_RGB"))
        self.assertIn(("D3", "1"), self.net_nodes(netlist, "unconnected-(D3-DOUT-Pad1)"))
        self.assertRegex(netlist, r'\(ref "D3"\)\s+\(pin "1"\)\s+\(pinfunction "DOUT_1"\)\s+\(pintype "output\+no_connect"\)')
        pending = (ROOT / "tbd-register.md").read_text(encoding="utf-8")
        self.assertRegex(pending, r'\| TBD-011 \| 阻塞 \| 已关闭 \|')


    def test_heart_input_and_power_parts_have_exact_footprints(self):
        text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (HEART / "ai-xiangshou-heart.kicad_sch", HEART / "ld6002.kicad_sch")
        )
        expected = {
            "J1": ("Connector:USB_C_Receptacle_USB2.0_16P", "USB4105-GF-A", "Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal"),
            "F1": ("Device:Polyfuse", "1206L350SLTHYR", "Fuse:Fuse_1206_3216Metric"),
            "D1": ("Device:D_Zener", "SMBJ5.0A-E3/52", "Diode_SMD:D_SMB"),
            "L1": ("aixs:L", "XAL5030-222MEC", "Inductor_SMD:L_Coilcraft_XAL5030-XXX"),
            "L2": ("aixs:L", "XAL5030-222MEC", "Inductor_SMD:L_Coilcraft_XAL5030-XXX"),
        }
        for reference, (lib_id, mpn, footprint) in expected.items():
            with self.subTest(reference=reference):
                actual_lib_id, block = self.component(text, reference)
                self.assertEqual(lib_id, actual_lib_id)
                self.assertEqual(mpn, self.property_value(block, "MPN"))
                self.assertEqual(footprint, self.property_value(block, "Footprint"))
                self.assertTrue(self.property_value(block, "Datasheet").startswith("http"))
        for reference, value, mpn in (
            ("R1", "312k 0.1%", "RT0603BRB07312KL"),
            ("R201", "312k 0.1%", "RT0603BRB07312KL"),
            ("R2", "100k 0.1%", "RT0603BRB07100KL"),
            ("R202", "100k 0.1%", "RT0603BRB07100KL"),
        ):
            with self.subTest(reference=reference):
                _, block = self.component(text, reference)
                self.assertEqual(value, self.property_value(block, "Value"))
                self.assertEqual(mpn, self.property_value(block, "MPN"))
                self.assertEqual("Resistor_SMD:R_0603_1608Metric", self.property_value(block, "Footprint"))
        for reference, value, mpn, footprint in (
            ("C1", "10uF/25V X7R", "GRM32DR71E106KA12L", "Capacitor_SMD:C_1210_3225Metric"),
            ("C201", "10uF/25V X7R", "GRM32DR71E106KA12L", "Capacitor_SMD:C_1210_3225Metric"),
            ("C7", "10uF/25V X7R", "GRM32DR71E106KA12L", "Capacitor_SMD:C_1210_3225Metric"),
            ("C2", "22uF/25V X7R", "GRM32ER71E226KE15L", "Capacitor_SMD:C_1210_3225Metric"),
            ("C202", "22uF/25V X7R", "GRM32ER71E226KE15L", "Capacitor_SMD:C_1210_3225Metric"),
            ("C102", "22uF/25V X7R", "GRM32ER71E226KE15L", "Capacitor_SMD:C_1210_3225Metric"),
        ):
            with self.subTest(reference=reference):
                _, block = self.component(text, reference)
                self.assertEqual(value, self.property_value(block, "Value"))
                self.assertEqual(mpn, self.property_value(block, "MPN"))
                self.assertEqual(footprint, self.property_value(block, "Footprint"))


    def test_heart_small_bom_and_download_parts_are_frozen(self):
        text = (HEART / "ai-xiangshou-heart.kicad_sch").read_text(encoding="utf-8")
        expected = {
            "R4": "RC0603FR-075K1L", "R5": "RC0603FR-075K1L",
            "R6": "RC0603FR-0710KL", "R7": "RC0603FR-0710KL",
            "R8": "RC0603FR-070RL", "R9": "RC0603FR-070RL",
            "R10": "RC0603FR-0710KL", "R12": "RC0603FR-0710KL",
            "R13": "RC0603FR-070RL", "C5": "GRM188R71E104KA01D",
            "C6": "GRM188R71C105KA12D", "R14": "RC0603FR-0710KL",
            "C10": "GRM188R71E104KA01D", "R15": "RC0603FR-071KL",
        }
        for reference, mpn in expected.items():
            with self.subTest(reference=reference):
                _, block = self.component(text, reference)
                self.assertEqual(mpn, self.property_value(block, "MPN"))
                self.assertTrue(self.property_value(block, "Footprint"))
                self.assertTrue(self.property_value(block, "Datasheet").startswith("http"))
        for reference in ("Q1", "Q2"):
            with self.subTest(reference=reference):
                _, block = self.component(text, reference)
                self.assertEqual("L8050QLT1G", self.property_value(block, "MPN"))
                self.assertEqual("Package_TO_SOT_SMD:SOT-23", self.property_value(block, "Footprint"))
        _, sw3 = self.component(text, "SW3")
        self.assertEqual("B3U-3000P", self.property_value(sw3, "MPN"))
        self.assertEqual(
            "Button_Switch_SMD:SW_SPST_B3U-3000P",
            self.property_value(sw3, "Footprint"),
        )
        for reference in ("SW1", "SW2"):
            with self.subTest(removed=reference):
                self.assertIsNone(self.component(text, reference)[0])
        pending = (ROOT / "tbd-register.md").read_text(encoding="utf-8")
        self.assertRegex(pending, r'\| TBD-009 \| 阻塞 \| 已关闭 \|')
        self.assertRegex(pending, r'\| TBD-013 \| 阻塞 \| 已关闭 \|')


    def test_heart_values_are_review_readable_and_keep_mpn(self):
        text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (HEART / "ai-xiangshou-heart.kicad_sch", HEART / "ld6002.kicad_sch")
        )
        for reference in ("R1", "R201", "R2", "R202", "C1", "C201", "C2", "C202", "C102", "R4", "R6", "C6"):
            with self.subTest(reference=reference):
                _, block = self.component(text, reference)
                self.assertLessEqual(len(self.property_value(block, "Value")), 32)
                self.assertTrue(self.property_value(block, "MPN"))


    def test_heart_evidence_manifest(self):
        directory = ROOT / "evidence" / "heart"
        path = directory / "sources.json"
        self.assertTrue(path.is_file(), "missing heart evidence manifest")
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(data["documents"], "no evidence documents")
        for item in data["documents"]:
            with self.subTest(document=item.get("id", "unknown")):
                for key in ("publisher", "model", "version", "url", "retrieved", "sha256", "file"):
                    self.assertTrue(item.get(key), f"missing {key}")
                evidence = directory / item["file"]
                self.assertTrue(evidence.is_file(), f"missing {evidence.name}")
                self.assertEqual(item["sha256"], hashlib.sha256(evidence.read_bytes()).hexdigest())

    def test_heart_power_budget_bounds(self):
        data = json.loads((ROOT / "evidence" / "heart" / "sources.json").read_text(encoding="utf-8"))
        self.assertIn("power_budget", data)
        budget = data["power_budget"]
        self.assertEqual(0.001, budget["feedback_resistor_tolerance"])
        self.assertAlmostEqual(3.296, 0.8 * (1 + 312 / 100), places=9)
        low = 0.7816 * (1 + 312 * 0.999 / (100 * 1.001))
        high = 0.8224 * (1 + 312 * 1.001 / (100 * 0.999))
        self.assertAlmostEqual(3.2153196883, low, places=9)
        self.assertAlmostEqual(3.3934249129, high, places=9)
        self.assertTrue(3.2 <= low <= high <= 3.4)
        self.assertAlmostEqual(low, budget["feedback_output_min_v"], places=9)
        self.assertAlmostEqual(high, budget["feedback_output_max_v"], places=9)
        self.assertEqual(10, budget.get("feedback_tcr_ppm_per_c", 25))
        low_85 = 0.7816 * (1 + 312 * 0.999 * 0.9994 / (100 * 1.001 * 1.0006))
        high_85 = 0.8224 * (1 + 312 * 1.001 * 1.0006 / (100 * 0.999 * 0.9994))
        self.assertAlmostEqual(3.2124009759, low_85, places=9)
        self.assertAlmostEqual(3.3965119951, high_85, places=9)
        self.assertTrue(3.2 <= low_85 <= high_85 <= 3.4)
        self.assertAlmostEqual(low_85, budget["feedback_output_85c_min_v"], places=9)
        self.assertAlmostEqual(high_85, budget["feedback_output_85c_max_v"], places=9)
        self.assertAlmostEqual(1.056, budget["soft_start_ms"], places=9)
        self.assertAlmostEqual(0.204, budget["inductor_ripple_a_pp"], places=9)
        efficiency = budget["conservative_efficiency"]
        u1_output = 3.3 * (0.5 + 0.012 + 0.036) + 0.05
        u2_output = 3.3 * 0.6
        total_input = (u1_output + u2_output) / efficiency
        input_current = total_input / 5
        self.assertAlmostEqual(1.8584, u1_output, places=9)
        self.assertAlmostEqual(1.98, u2_output, places=9)
        self.assertAlmostEqual(5.1178666667, total_input, places=8)
        self.assertAlmostEqual(1.0235733333, input_current, places=8)
        self.assertAlmostEqual(total_input, budget["simultaneous_input_w"], places=8)
        self.assertAlmostEqual(input_current, budget["simultaneous_input_a"], places=8)
        self.assertGreater(total_input, 5.0)
        self.assertLess(total_input, 15.0)
        self.assertGreater(budget["fuse_hold_85c_a"], input_current)
        dynamic_peak = 4.9 + (5 - 3.3) / (2.2e-6 * 0.8) * 30e-9
        self.assertAlmostEqual(4.9289772727, dynamic_peak, places=8)
        self.assertAlmostEqual(dynamic_peak, budget["inductor_dynamic_peak_a"], places=8)
        self.assertLess(dynamic_peak, budget["inductor_isat_a"])
        self.assertGreaterEqual(budget["effective_output_capacitance_uf"], 23.5)
        self.assertAlmostEqual(31.08, budget["effective_output_capacitance_uf"], places=9)
        self.assertAlmostEqual(0.3281853282, budget["capacitive_ripple_mv"], places=8)
        self.assertEqual(50, sum(budget[key] for key in ("steady_ripple_mv", "transient_ripple_mv", "interconnect_ripple_mv", "measurement_margin_mv")))
        self.assertLess(budget["u1_tj_at_85c_c"], 125)
        self.assertLess(budget["u2_tj_at_85c_c"], 125)
        self.assertAlmostEqual(27.876, budget["u1_tj_at_85c_c"] - 85, places=8)
        self.assertAlmostEqual(29.7, budget["u2_tj_at_85c_c"] - 85, places=8)
        self.assertLess(budget["tvs_clamp_v"], 17)
        pending = (ROOT / "tbd-register.md").read_text(encoding="utf-8")
        for tbd in ("TBD-002", "TBD-003", "TBD-004", "TBD-010"):
            with self.subTest(tbd=tbd):
                self.assertRegex(pending, rf'\| {tbd} \| 阻塞 \| 已关闭 \|')

    def test_remaining_pcb_blockers_are_explicit(self):
        pending = (ROOT / "tbd-register.md").read_text(encoding="utf-8")
        self.assertIn("剩余 PCB 前阻塞输入（一次性汇总）", pending)
        actual = set(re.findall(r'^\| (TBD-\d+) \| 阻塞 \| 未关闭 \|', pending, re.MULTILINE))
        self.assertEqual({"TBD-001", "TBD-012", "TBD-016", "TBD-017", "TBD-019"}, actual)
        self.assertIn("TBD-014", pending)
        self.assertIn("联调", pending)

    def test_ld6002_procurement_and_uart_remain_unclosed(self):
        data = json.loads((ROOT / "evidence" / "heart" / "sources.json").read_text(encoding="utf-8"))
        boundaries = data["ld6002_boundaries"]
        for key in ("actual_purchase_model_confirmed", "connector_footprint_confirmed", "actual_module_uart_confirmed"):
            with self.subTest(boundary=key):
                self.assertFalse(boundaries[key])
        pending = (ROOT / "tbd-register.md").read_text(encoding="utf-8")
        self.assertRegex(pending, r'\| TBD-012 \| 阻塞 \| 未关闭 \|')
        self.assertRegex(pending, r'\| TBD-014 \| 联调 \| 未关闭 \|')
        self.assertIn("V1.1", pending)
        self.assertIn("V1.0", pending)
        self.assertIn("BOOT1=0", pending)
        self.assertIn("BOOT0=1", pending)
        self.assertIn("工程原型", pending)

    def test_heart_pcb_interface_footprints_and_boot(self):
        common = (HEART / "ai-xiangshou-heart.kicad_sch").read_text(encoding="utf-8")
        radar = (HEART / "ld6002.kicad_sch").read_text(encoding="utf-8")
        _, m1 = self.component(radar, "M1")
        self.assertEqual(
            "Connector_PinSocket_2.00mm:PinSocket_1x08_P2.00mm_Vertical",
            self.property_value(m1, "Footprint"),
        )
        _, j2 = self.component(common, "J2")
        self.assertEqual(
            "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical",
            self.property_value(j2, "Footprint"),
        )
        for reference in ("TP101", "TP102", "TP103"):
            _, test_point = self.component(radar, reference)
            self.assertEqual(
                "TestPoint:TestPoint_THTPad_D1.5mm_Drill0.7mm",
                self.property_value(test_point, "Footprint"),
            )
        netlist = (ROOT / "review" / "netlist" / "ai-xiangshou-heart.net").read_text(encoding="utf-8")
        self.assertTrue({("M1", "2"), ("M1", "3")}.issubset(self.net_nodes(netlist, "GND")))
        self.assertTrue({("M1", "7"), ("U5", "11")}.issubset(self.net_nodes(netlist, "RADAR_TX_TO_ESP_RX")))
        self.assertTrue({("M1", "8"), ("U5", "10")}.issubset(self.net_nodes(netlist, "ESP_TX_TO_RADAR_RX")))
        active_m1_pins = set()
        for match in re.finditer(
            r'\(net\s+\(code "\d+"\)\s+\(name "([^"]+)"\)(.*?)(?=\n\s*\(net\s|\Z)',
            netlist,
            re.DOTALL,
        ):
            if not match.group(1).startswith("unconnected-(M1-"):
                active_m1_pins.update(re.findall(r'\(ref "M1"\)\s+\(pin "([^"]+)"\)', match.group(2)))
        self.assertFalse({"4", "5", "6"}.intersection(active_m1_pins))
        for pin, name in (("4", "TX2"), ("5", "AIO1"), ("6", "SCL0")):
            net = f"unconnected-(M1-{name}-Pad{pin})"
            self.assertIn(("M1", pin), self.net_nodes(netlist, net))


if __name__ == "__main__":
    unittest.main()
