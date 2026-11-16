"""心率板评审图像导出：3D 渲染 + 2D 铜层/贴装图（黑白负片）。

3D：kicad-cli pcb render --quality high（top/front）；接口局部由 4000x3000 顶视
按板坐标 (47,65.6) 裁切（Pillow，venv cadk）。
2D：kicad-cli pcb export svg --black-and-white --negative --fit-page-to-board
--exclude-drawing-sheet 指定层组合，内联进 HTML 后用 headless Chrome 截图为 PNG。
层组合：layout= paste+edge（焊盘贴装视图）；routed= 双层铜+edge；
top/bottom= 单面铜+丝印+edge。
"""
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PCB = ROOT / "heart-monitor" / "ai-xiangshou-heart.kicad_pcb"
REVIEW = ROOT / "review" / "pcb"
KICAD = "D:/Dev/Tools/KiCad/10.0/bin/kicad-cli.exe"
CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe"
VENV_PY = "D:/Dev/Cache/venvs/cadk/Scripts/python.exe"
STEM = "ai-xiangshou-heart"

VIEWS = {
    "layout": "F.Paste,B.Paste,Edge.Cuts",
    "routed": "F.Cu,B.Cu,Edge.Cuts",
    "top": "F.Cu,F.SilkS,Edge.Cuts",
    "bottom": "B.Cu,B.SilkS,Edge.Cuts",
}


def svg_to_png(svg_path, png_path):
    svg = svg_path.read_text(encoding="utf-8")
    svg = re.sub(r"<\?xml[^>]*\?>", "", svg)
    svg = re.sub(r"<!DOCTYPE[^>]*>", "", svg)
    svg = re.sub(r"<svg\b", '<svg style="width:1600px;height:auto;display:block;filter:invert(1)"', svg, count=1)
    with tempfile.TemporaryDirectory() as tmp:
        html = Path(tmp) / "wrap.html"
        html.write_text(
            '<html><head><style>body{margin:0;background:#000}</style></head><body>'
            + svg + "</body></html>", encoding="utf-8")
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        f"--screenshot={png_path}", "--window-size=1600,1600",
                        html.as_uri()], check=True, capture_output=True)


def main():
    REVIEW.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for view, layers in VIEWS.items():
            svg = Path(tmp) / f"{STEM}-{view}.svg"
            subprocess.run([KICAD, "pcb", "export", "svg", "--black-and-white", "--negative",
                            "--fit-page-to-board", "--exclude-drawing-sheet",
                            "--layers", layers, "-o", str(svg), str(PCB)], check=True)
            svg_to_png(svg, REVIEW / f"{STEM}-{view}.png")
    for side, name in (("top", "3d-top"), ("front", "3d-front")):
        subprocess.run([KICAD, "pcb", "render", "--quality", "high", "--side", side,
                        "-w", "1600", "-h", "1200", "-o", str(REVIEW / f"{STEM}-{name}.png"),
                        str(PCB)], check=True)
    # 接口局部：高分辨率顶视按板坐标裁切（正交顶视板面占满高度、水平居中）。
    with tempfile.TemporaryDirectory() as tmp:
        hires = Path(tmp) / "top-hires.png"
        subprocess.run([KICAD, "pcb", "render", "--quality", "high", "--side", "top",
                        "-w", "4000", "-h", "3000", "-o", str(hires), str(PCB)], check=True)
        crop = r'''
import sys
from PIL import Image
src, dst = sys.argv[1], sys.argv[2]
img = Image.open(src)
side = 3000.0
margin = (img.width - side) / 2.0
cx = margin + 47.0 / 68.0 * side
cy = 65.6 / 68.0 * side
box = (max(0, int(cx - 750)), max(0, int(cy - 550)),
       min(img.width, int(cx + 750)), min(img.height, int(cy + 180)))
img.crop(box).save(dst)
'''
        subprocess.run([VENV_PY, "-c", crop, str(hires), str(REVIEW / f"{STEM}-3d-interface.png")],
                       check=True)
    print("board images exported")


if __name__ == "__main__":
    main()