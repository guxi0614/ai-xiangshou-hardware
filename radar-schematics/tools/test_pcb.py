from pathlib import Path
import json
import re
import subprocess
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


class HeartPcbTests(unittest.TestCase):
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
        unexpected = [
            violation
            for violation in data["violations"]
            if not (
                violation["type"] == "lib_footprint_mismatch"
                and len(violation["items"]) == 1
                and violation["items"][0]["description"] == "封装 U5"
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


if __name__ == "__main__":
    unittest.main()
