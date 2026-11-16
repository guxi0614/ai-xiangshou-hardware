"""SW3 实例与 KiCad 解析库副本的几何同一性核验（test_pcb 豁免绑定检查）。

比较 pad（编号/类型/形状/位置/尺寸/层）、图形（类型/起止/层/线宽）、
3D 模型引用与 attr；忽略实例固有项（uuid/at/net/Reference/Value/字段属性）。
输出同一性结论供 verification-report 引用。
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PCB = ROOT / "heart-monitor" / "ai-xiangshou-heart.kicad_pcb"
MOD = Path("D:/Dev/Tools/KiCad/10.0/share/kicad/footprints/Button_Switch_SMD.pretty/SW_SPST_B3U-3000P.kicad_mod")


def close(text, i):
    d = 0
    for j in range(i, len(text)):
        if text[j] == "(":
            d += 1
        elif text[j] == ")":
            d -= 1
            if d == 0:
                return j
    raise ValueError("unbalanced")


def blocks(text, token):
    return [text[m.start():close(text, m.start()) + 1]
            for m in re.finditer(re.escape(token), text)]


def norm(block):
    b = re.sub(r'\(uuid "[^"]*"\)', "", block)
    b = re.sub(r'\(net "[^"]*"\)', "", b)
    b = re.sub(r"\s+", " ", b)
    return b.strip()


def geometry(txt):
    pads = sorted(norm(b) for b in blocks(txt, '(pad "'))
    graphics = sorted(norm(b) for tok in ("(fp_line", "(fp_rect", "(fp_circle", "(fp_poly", "(fp_arc")
                      for b in blocks(txt, tok))
    models = re.findall(r'\(model "([^"]+)"', txt)
    attrs = re.findall(r'\(attr [^)]*\)', txt)
    return pads, graphics, models, attrs


text = PCB.read_text(encoding="utf-8")
i = text.index('(property "Reference" "SW3"')
s = text.rfind("(footprint ", 0, i)
inst = text[s:close(text, s) + 1]
mod = MOD.read_text(encoding="utf-8")
gi, gm = geometry(inst), geometry(mod)
names = ("pads", "graphics", "models", "attrs")
for name, a, b in zip(names, gi, gm):
    print(f"{name}: identical={a == b} count_inst={len(a)} count_lib={len(b)}")
    if a != b:
        for x in a:
            if x not in b:
                print("  inst-only:", x[:160])
        for x in b:
            if x not in a:
                print("  lib-only:", x[:160])
print("GEOMETRY_IDENTITY:", all(a == b for a, b in zip(gi, gm)))