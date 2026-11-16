from pathlib import Path
import csv
import hashlib
import json
import re
import struct
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
PCB = ROOT / "heart-monitor" / "ai-xiangshou-heart.kicad_pcb"
NETLIST = ROOT / "review" / "netlist" / "ai-xiangshou-heart.net"


def footprint_block(text, reference):
    marker = f'(property "Reference" "{reference}"'
    property_at = text.index(marker)
    start = text.rfind("(footprint ", 0, property_at)
    next_footprint = re.search(r'\n\s*\(footprint\s', text[property_at:])
    end = property_at + next_footprint.start() if next_footprint else len(text)
    return text[start:end]


def load_board_snapshot():
    command = r'''
import json
import pcbnew

board = pcbnew.LoadBoard(r"__PCB_PATH__")
footprints = {}
for footprint in board.GetFootprints():
    pads = []
    for pad in footprint.Pads():
        pads.append({
            "number": pad.GetNumber(),
            "net": pad.GetNetname(),
            "position": [pad.GetPosition().x / 1e6, pad.GetPosition().y / 1e6],
            "npth": pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH,
            "drill": pad.GetDrillSizeX() / 1e6,
        })
    footprints[footprint.GetReference()] = {
        "id": footprint.GetFPID().GetUniStringLibId(),
        "position": [footprint.GetPosition().x / 1e6, footprint.GetPosition().y / 1e6],
        "rotation": footprint.GetOrientationDegrees(),
        "pads": pads,
    }
zones = []
for zone in board.Zones():
    layers = list(zone.GetLayerSet().Seq())
    outline = zone.Outline().Outline(0)
    zones.append({
        "name": zone.GetZoneName(),
        "net": zone.GetNetname(),
        "layers": [pcbnew.LayerName(layer) for layer in layers],
        "rule_area": zone.GetIsRuleArea(),
        "filled": zone.IsFilled(),
        "filled_polygons": {
            pcbnew.LayerName(layer): zone.GetFilledPolysList(layer).OutlineCount()
            for layer in layers
        },
        "polygon": [
            [outline.CPoint(index).x / 1e6, outline.CPoint(index).y / 1e6]
            for index in range(outline.PointCount())
        ],
    })
print(json.dumps({
    "footprints": footprints,
    "zones": zones,
    "track_layers": [
        pcbnew.LayerName(track.GetLayer())
        for track in board.GetTracks()
        if not isinstance(track, pcbnew.PCB_VIA)
    ],
}))
'''.replace("__PCB_PATH__", str(PCB))
    result = subprocess.run(
        ["D:/Dev/Tools/KiCad/10.0/bin/python.exe", "-c", command],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


class HeartPcbTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = load_board_snapshot()

    def assert_placement(self, reference, x, y, rotation=0):
        footprint = self.board["footprints"].get(reference)
        self.assertIsNotNone(footprint, f"missing footprint {reference}")
        self.assertEqual([x, y], footprint["position"], reference)
        self.assertEqual(rotation, footprint["rotation"], reference)

    def assert_pad_nets(self, net, expected):
        actual = {
            (reference, pad["number"])
            for reference, footprint in self.board["footprints"].items()
            for pad in footprint["pads"]
            if pad["net"] == net
        }
        self.assertTrue(expected <= actual, f"{net}: missing {expected - actual}")

    def test_heart_user_button_footprint_and_fixed_placement(self):
        footprints = self.board["footprints"]
        for reference in ("SW3", "R14", "R15", "C10"):
            with self.subTest(required_component=reference):
                self.assertIn(reference, footprints)
        for reference in ("SW1", "SW2"):
            with self.subTest(removed_component=reference):
                self.assertNotIn(reference, footprints)

        fixed = {
            "J1": (38, 63, 0),
            "F1": (48, 62, 0),
            "D1": (55, 63, 0),
            "U5": (52, 34, -90),
            "M1": (12, 14, 0),
            "U1": (22, 39, 0),
            "U2": (35, 6, 0),
            "J2": (6, 40, 0),
            "MH1": (4, 4, 0),
            "MH2": (64, 4, 0),
            "MH3": (4, 64, 0),
            "MH4": (64, 65.5, 0),
        }
        for reference, (x, y, rotation) in fixed.items():
            with self.subTest(fixed_component=reference):
                self.assert_placement(reference, x, y, rotation)

        self.assert_placement("SW3", 47.0, 65.6, 180)
        self.assertGreater(footprints["SW3"]["position"][0], footprints["J1"]["position"][0])
        self.assertEqual(
            "Button_Switch_SMD:SW_SPST_B3U-3000P",
            footprints["SW3"]["id"],
        )
        pads = footprints["SW3"]["pads"]
        expected_pads = {
            ("1", 48.7, 65.6),
            ("2", 45.3, 65.6),
        }
        actual_pads = {(pad["number"], *pad["position"]) for pad in pads if not pad["npth"]}
        self.assertEqual(expected_pads, actual_pads)
        self.assertEqual([], [pad for pad in pads if pad["npth"]])

    def test_heart_user_button_and_maintenance_networks(self):
        self.assert_pad_nets("USER_BTN_GPIO4", {("U5", "4"), ("R14", "2"), ("C10", "1"), ("R15", "1")})
        self.assert_pad_nets("USER_BTN_SW", {("R15", "2"), ("SW3", "1")})
        self.assert_pad_nets("3V3_MCU", {("R14", "1")})
        self.assert_pad_nets("GND", {("C10", "2"), ("SW3", "2"), ("J2", "4")})
        self.assert_pad_nets("GPIO0", {("J2", "8"), ("U5", "27")})
        self.assert_pad_nets("ESP_EN", {("J2", "7"), ("U5", "3")})

    def test_heart_copper_zones_and_rule_areas_are_preserved(self):
        zones = self.board["zones"]
        for layer in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"):
            with self.subTest(gnd_layer=layer):
                matching = [
                    zone for zone in zones
                    if not zone["rule_area"] and zone["net"] == "GND" and zone["layers"] == [layer]
                ]
                self.assertEqual(1, len(matching))
                self.assertTrue(matching[0]["filled"])
                self.assertGreater(matching[0]["filled_polygons"][layer], 0)
        rule_areas = {zone["name"]: zone["polygon"] for zone in zones if zone["rule_area"]}
        self.assertEqual(
            {
                "ESP32_ANTENNA_KEEPOUT": [[64.8, 20.0], [68.0, 20.0], [68.0, 48.0], [64.8, 48.0]],
                "LD6002_60GHZ_KEEPOUT": [[13.8, 9.5], [35.0, 9.5], [35.0, 32.5], [13.8, 32.5]],
            },
            rule_areas,
        )
        self.assertNotIn("In1.Cu", self.board["track_layers"])

    def test_board_structure_and_interface_mapping(self):
        self.assertTrue(PCB.is_file(), f"missing {PCB}")
        text = PCB.read_text(encoding="utf-8")
        for layer in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"):
            self.assertRegex(text, rf'\(\d+ "{layer}" signal\)')

        edge_entities = re.findall(
            r'\(gr_(?:line|rect)\b.*?\(layer "Edge.Cuts"\).*?\n\s*\)',
            text,
            re.DOTALL,
        )
        points = [
            (float(x), float(y))
            for entity in edge_entities
            for x, y in re.findall(r'\((?:start|end) (-?[\d.]+) (-?[\d.]+)\)', entity)
        ]
        self.assertTrue(points)
        self.assertAlmostEqual(68.0, max(x for x, _ in points) - min(x for x, _ in points))
        self.assertAlmostEqual(68.0, max(y for _, y in points) - min(y for _, y in points))

        netlist = NETLIST.read_text(encoding="utf-8")
        expected_refs = set(re.findall(r'\(comp\s+\(ref "([^"]+)"', netlist))
        board_refs = set(re.findall(r'\(property "Reference" "([^"]+)"', text))
        self.assertTrue(expected_refs)
        self.assertFalse(expected_refs - board_refs)

        m1 = footprint_block(text, "M1")
        pads = {
            number: (float(x), float(y))
            for number, x, y in re.findall(r'\(pad "(\d+)"[^\n]*\n\s*\(at (-?[\d.]+) (-?[\d.]+)', m1)
        }
        self.assertEqual(set(map(str, range(1, 9))), set(pads))
        self.assertAlmostEqual(pads["1"][0], pads["8"][0])
        self.assertLess(pads["1"][1], pads["8"][1])
        self.assertAlmostEqual(14.0, pads["8"][1] - pads["1"][1])
        self.assertRegex(m1, r'(?s)\(pad "3".*?\(net "GND"\)')

        self.assertIn("Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical", text)
        self.assertEqual(3, text.count("TestPoint:TestPoint_THTPad_D1.5mm_Drill0.7mm"))
        self.assertEqual(4, text.count('(footprint "MountingHole:MountingHole_3.2mm_M3"'))
        self.assertGreaterEqual(text.count("(keepout"), 2)

    def test_all_nets_connected(self):
        command = (
            "import pcbnew;"
            f"b=pcbnew.LoadBoard(r'{PCB}');"
            "c=b.GetConnectivity();c.RecalculateRatsnest();"
            "print(c.GetUnconnectedCount(False))"
        )
        result = subprocess.run(
            ["D:/Dev/Tools/KiCad/10.0/bin/python.exe", "-c", command],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("0", result.stdout.strip().splitlines()[-1], result.stdout)

    def test_final_drc_and_schematic_parity_are_clean(self):
        report = ROOT / "review" / "pcb" / "ai-xiangshou-heart-drc.json"
        self.assertTrue(report.is_file(), f"missing {report}")
        data = json.loads(report.read_text(encoding="utf-8"))
        sw3_warning = any(
            violation["type"] == "lib_footprint_mismatch"
            and len(violation["items"]) == 1
            and violation["items"][0]["description"] == "封装 SW3"
            for violation in data["violations"]
        )
        if sw3_warning:
            # SW3 豁免与几何同一性核验绑定：库漂移若改变几何，此检查失败。
            tool = ROOT / "tools" / "check_sw3_library_identity.py"
            result = subprocess.run(
                [sys.executable, str(tool)], capture_output=True, text=True, check=False)
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn("GEOMETRY_IDENTITY: True", result.stdout)
        unexpected = [
            violation
            for violation in data["violations"]
            if not (
                violation["type"] == "lib_footprint_mismatch"
                and len(violation["items"]) == 1
                # U5: baseline library drift. SW3: geometry verified token-identical to the
                # resolved KiCad library mod (pads/graphics/model/attr); warning is library-sync
                # metadata only. Evidence: verification-report.md, task-6 geometry identity check.
                and violation["items"][0]["description"] in ("封装 U5", "封装 SW3")
            )
        ]
        self.assertEqual([], unexpected)
        self.assertEqual([], data["unconnected_items"])
        self.assertEqual([], data["schematic_parity"])

    def test_project_preserves_pcb_manufacturing_rules(self):
        project = json.loads((ROOT / "heart-monitor" / "ai-xiangshou-heart.kicad_pro").read_text(encoding="utf-8"))
        self.assertIn("board", project)
        rules = project["board"]["design_settings"]["rules"]
        self.assertEqual(0.15, rules["min_hole_clearance"])
        self.assertEqual(0.15, rules["min_hole_to_hole"])
        self.assertEqual(0.2, rules["min_through_hole_diameter"])
        self.assertEqual(0.45, rules["min_via_diameter"])
        self.assertEqual(0.2, rules["min_track_width"])


    def test_heart_bom_and_cpl_content(self):
        review = ROOT / "review" / "pcb"
        bom_path = review / "ai-xiangshou-heart-bom.csv"
        self.assertTrue(bom_path.is_file(), f"missing {bom_path}")
        with bom_path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        by_reference = {}
        for row in rows:
            for reference in row["Refs"].split(","):
                by_reference[reference.strip()] = row
        expected = {
            "SW3": ("B3U-3000P", "Button_Switch_SMD:SW_SPST_B3U-3000P", "B3U-3000P"),
            "R14": ("10k 1%", "Resistor_SMD:R_0603_1608Metric", "RC0603FR-0710KL"),
            "R15": ("1k 1%", "Resistor_SMD:R_0603_1608Metric", "RC0603FR-071KL"),
            "C10": ("100nF/25V X7R", "Capacitor_SMD:C_0603_1608Metric", "GRM188R71E104KA01D"),
        }
        for reference, (value, footprint, mpn) in expected.items():
            with self.subTest(reference=reference):
                self.assertIn(reference, by_reference)
                self.assertEqual(value, by_reference[reference]["Value"])
                self.assertEqual(footprint, by_reference[reference]["Footprint"])
                self.assertEqual(mpn, by_reference[reference]["MPN"])
                self.assertEqual(str(len(by_reference[reference]["Refs"].split(","))), by_reference[reference]["Qty"])
                self.assertIn(by_reference[reference]["DNP"], ("", "0", "no"))
        netlist = NETLIST.read_text(encoding="utf-8")
        expected_refs = set(re.findall(r'\(comp\s+\(ref "([^"]+)"', netlist)) - {"TP101", "TP102", "TP103"}
        self.assertEqual(expected_refs, set(by_reference))
        for reference in ("SW1", "SW2"):
            self.assertNotIn(reference, by_reference)

        cpl_path = review / "ai-xiangshou-heart-cpl.csv"
        self.assertTrue(cpl_path.is_file(), f"missing {cpl_path}")
        with cpl_path.open(encoding="utf-8-sig", newline="") as stream:
            placements = {row["Ref"]: row for row in csv.DictReader(stream)}
        self.assertIn("SW3", placements)
        self.assertAlmostEqual(47.0, float(placements["SW3"]["PosX"]))
        self.assertAlmostEqual(-65.6, float(placements["SW3"]["PosY"]))
        self.assertAlmostEqual(180.0, float(placements["SW3"]["Rot"]))
        self.assertEqual("top", placements["SW3"]["Side"])
        self.assertAlmostEqual(38.0, float(placements["J1"]["PosX"]))
        self.assertAlmostEqual(-63.0, float(placements["J1"]["PosY"]))
        for reference in ("SW1", "SW2"):
            self.assertNotIn(reference, placements)

    def test_heart_before_and_after_3d_images(self):
        review = ROOT / "review" / "pcb"
        images = {}
        for view in ("top", "front"):
            for phase in ("before", "after"):
                name = f"ai-xiangshou-heart-3d-{phase}-{view}.png" if phase == "before" else f"ai-xiangshou-heart-3d-{view}.png"
                path = review / name
                self.assertTrue(path.is_file(), f"missing {path}")
                if phase == "after":
                    self.assertGreaterEqual(path.stat().st_mtime, PCB.stat().st_mtime, f"stale render {path}")
                payload = path.read_bytes()
                self.assertGreater(len(payload), 10000)
                self.assertEqual(b"\x89PNG\r\n\x1a\n", payload[:8])
                width, height = struct.unpack(">II", payload[16:24])
                self.assertGreater(width, 1000)
                self.assertGreater(height, 500)
                images[phase, view] = hashlib.sha256(payload).hexdigest()
            self.assertNotEqual(images["before", view], images["after", view])
        interface = review / "ai-xiangshou-heart-3d-interface.png"
        self.assertTrue(interface.is_file(), f"missing {interface}")
        self.assertGreaterEqual(interface.stat().st_mtime, PCB.stat().st_mtime, f"stale render {interface}")
        payload = interface.read_bytes()
        self.assertGreater(len(payload), 10000)
        self.assertEqual(b"\x89PNG\r\n\x1a\n", payload[:8])


    def test_heart_pcb_review_images_are_current(self):
        review = ROOT / "review" / "pcb"
        for name in ("layout.png", "routed.png", "top.png", "bottom.png"):
            path = review / f"ai-xiangshou-heart-{name}"
            with self.subTest(name=name):
                self.assertTrue(path.is_file(), f"missing {path}")
                self.assertGreaterEqual(path.stat().st_mtime, PCB.stat().st_mtime, f"stale board image {path}")
                self.assertEqual(b"\x89PNG\r\n\x1a\n", path.read_bytes()[:8])

    def test_all_referenced_3d_models_exist(self):
        text = PCB.read_text(encoding="utf-8")
        models = re.findall(r'\(model "([^"]+)"', text)
        self.assertTrue(models)
        base = "D:/Dev/Tools/KiCad/10.0/share/kicad/3dmodels"
        missing = [
            model
            for model in (
                entry.replace("${KICAD10_3DMODEL_DIR}", base).replace("${KIPRJMOD}", str(PCB.parent))
                for entry in models
            )
            if not Path(model).is_file()
        ]
        self.assertEqual([], missing, "3D renders would silently omit these bodies")


if __name__ == "__main__":
    unittest.main()
