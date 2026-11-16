from pathlib import Path
import shutil
import sys

from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT.parent / "AI相守-雷达原理图评审稿"
PDF_DIR = ROOT / "review" / "pdf"
OUTPUT = PDF_DIR / "ai-xiangshou-radar-schematics-review.pdf"
VARIANTS = {
    "heart": {
        "folder": "heart-monitor",
        "stem": "ai-xiangshou-heart",
        "sheets": ("LD6002 HEART VARIANT",),
        "title": "AI相守卧室心率监测设备",
        "common": "共用底板",
        "variant": "雷达差异",
    },
    "fall": {
        "folder": "fall-monitor",
        "stem": "ai-xiangshou-fall",
        "sheets": ("FALL RADAR VARIANT",),
        "title": "AI Xiangshou Fall Monitor",
        "common": "COMMON",
        "variant": "RADAR VARIANT",
    },
}


def copy_file(source, target):
    if not source.is_file():
        raise RuntimeError(f"缺少交付文件：{source}")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def sync_variant(name):
    config = VARIANTS[name]
    stem = config["stem"]
    folder = config["folder"]
    for filename in (f"{stem}.kicad_pro", f"{stem}.kicad_sch", "aixs.kicad_sym", "sym-lib-table"):
        copy_file(ROOT / folder / filename, PACKAGE / folder / filename)
    variant_sch = "ld6002.kicad_sch" if name == "heart" else "fall-radar.kicad_sch"
    copy_file(ROOT / folder / variant_sch, PACKAGE / folder / variant_sch)
    for group, suffix in (("netlist", "net"), ("erc", "rpt")):
        copy_file(
            ROOT / "review" / group / f"{stem}.{suffix}",
            PACKAGE / "核对资料" / group / f"{stem}.{suffix}",
        )
    if name == "heart":
        copy_file(ROOT / folder / f"{stem}.kicad_pcb", PACKAGE / folder / f"{stem}.kicad_pcb")
        for filename in ("drc.json", "drc.rpt", "layout.png", "routed.png", "bom.csv", "cpl.csv", "3d-top.png", "3d-front.png", "3d-interface.png", "3d-before-top.png", "3d-before-front.png"):
            copy_file(
                ROOT / "review" / "pcb" / f"{stem}-{filename}",
                PACKAGE / "核对资料" / "pcb" / f"{stem}-{filename}",
            )
    copy_file(PDF_DIR / f"{stem}.pdf", PACKAGE / "独立PDF" / f"{stem}.pdf")
    for source in (ROOT / "review" / "svg" / name).glob("*.svg"):
        copy_file(source, PACKAGE / "SVG矢量图" / name / source.name)
    evidence_dir = ROOT / "evidence" / name
    if evidence_dir.is_dir():
        for source in evidence_dir.rglob("*"):
            if source.is_file():
                copy_file(source, PACKAGE / "核对资料" / "evidence" / name / source.relative_to(evidence_dir))


def verify_pdf(path, config):
    result = PdfReader(path)
    if len(result.pages) != 2:
        raise RuntimeError(f"{path.name} 应为 2 页，实际为 {len(result.pages)} 页")
    for index, token in enumerate((config["common"], config["variant"])):
        text = result.pages[index].extract_text()
        for expected in (config["title"], token):
            if expected not in text:
                raise RuntimeError(f"{path.name} 第 {index + 1} 页缺少预期标题：{expected}")
    return result


def merge_all():
    writer = PdfWriter()
    for name in ("heart", "fall"):
        config = VARIANTS[name]
        path = PDF_DIR / f"{config['stem']}.pdf"
        verify_pdf(path, config)
        writer.append(path, excluded_fields=["/Annots"])
    with OUTPUT.open("wb") as stream:
        writer.write(stream)
    result = PdfReader(OUTPUT)
    if len(result.pages) != 4:
        raise RuntimeError(f"合并审阅稿应为 4 页，实际为 {len(result.pages)} 页")
    copy_file(OUTPUT, PACKAGE / "AI相守-两款雷达原理图审阅稿.pdf")
    return result


def main():
    selected = sys.argv[1] if len(sys.argv) > 1 else "all"
    if selected not in ("heart", "fall", "all"):
        raise SystemExit("Usage: python package_review.py [heart|fall|all]")
    for name in VARIANTS:
        if selected in (name, "all"):
            verify_pdf(PDF_DIR / f"{VARIANTS[name]['stem']}.pdf", VARIANTS[name])
            sync_variant(name)
    for source, target in (
        ("hardware-design.md", "硬件设计稿.md"),
        ("tbd-register.md", "待确认项.md"),
        ("verification-report.md", "验证报告.md"),
    ):
        copy_file(ROOT / source, PACKAGE / target)
    result = merge_all() if selected == "all" else None
    print(f"已同步评审包：{selected}")
    if result is not None:
        print(f"合并稿页数：{len(result.pages)}")


if __name__ == "__main__":
    main()
