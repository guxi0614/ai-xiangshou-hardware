"""生成 U1/U2/D3 缺失 3D 实体的简化表征 STEP（AP214）。

KiCad 10.0.7 标准 3D 库缺少 VQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm
（U1/U2=TPS62130ARGTR）与 LED_WS2812B-2020_PLCC4_2.0x2.0mm（D3）的 STEP
（封装存在、模型未贡献）。本脚本按封装 F.Fab 轮廓与公开标称高度生成
长方体组合表征模型，仅用于评审渲染完整性，不是原厂 CAD，不用于机械/结构验证。
高度来源：WS2812B-2020=0.84mm（LCSC C965555 / JLCPCB C52917434 参数）；
TPS62130 VQFN-16 3x3=0.9mm（行业标称，表征用）。
"""
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "heart-monitor" / "3dmodels"

VERTS = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0),
         (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
EDGES = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6),
         (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
# (edge, orientation)  loops, outward normal
FACES = [
    ([(3, False), (2, False), (1, False), (0, False)], (0, 0, -1), (1, 0, 0)),
    ([(4, True), (5, True), (6, True), (7, True)], (0, 0, 1), (1, 0, 0)),
    ([(0, True), (9, True), (4, False), (8, False)], (0, -1, 0), (1, 0, 0)),
    ([(11, True), (6, False), (10, False), (2, True)], (0, 1, 0), (1, 0, 0)),
    ([(8, True), (7, True), (11, False), (3, True)], (-1, 0, 0), (0, 1, 0)),
    ([(1, True), (10, True), (5, False), (9, False)], (1, 0, 0), (0, 1, 0)),
]


class StepWriter:
    def __init__(self):
        self.lines = []
        self.n = 0

    def add(self, text):
        self.n += 1
        self.lines.append(f"#{self.n}={text};")
        return self.n

    def point(self, x, y, z):
        return self.add(f"CARTESIAN_POINT('',({x:.6f},{y:.6f},{z:.6f}))")

    def direction(self, x, y, z):
        return self.add(f"DIRECTION('',({x:.6f},{y:.6f},{z:.6f}))")

    def solid(self, x0, y0, z0, x1, y1, z1):
        coords = [(x0 + (x1 - x0) * vx, y0 + (y1 - y0) * vy, z0 + (z1 - z0) * vz)
                  for vx, vy, vz in VERTS]
        pts = [self.point(*c) for c in coords]
        vps = [self.add(f"VERTEX_POINT('',#{p})") for p in pts]
        ecs = []
        for a, b in EDGES:
            pa, pb = coords[a], coords[b]
            d = [pb[i] - pa[i] for i in range(3)]
            length = max(abs(v) for v in d)
            dn = [v / length for v in d]
            vec = self.add(f"VECTOR('',#{self.direction(*dn)},{length:.6f})")
            line = self.add(f"LINE('',#{pts[a]},#{vec})")
            ecs.append(self.add(f"EDGE_CURVE('',#{vps[a]},#{vps[b]},#{line},.T.)"))
        face_ids = []
        for loop, normal, refdir in FACES:
            oes = [self.add(f"ORIENTED_EDGE('',*,*,#{ecs[e]},{'.T.' if o else '.F.'})")
                   for e, o in loop]
            loop_id = self.add("EDGE_LOOP('',(" + ",".join(f"#{i}" for i in oes) + "))")
            bound = self.add(f"FACE_OUTER_BOUND('',#{loop_id},.T.)")
            first_edge, first_orient = loop[0]
            va, vb = EDGES[first_edge]
            origin = pts[va if first_orient else vb]
            axis = self.add(f"AXIS2_PLACEMENT_3D('',#{origin},#{self.direction(*normal)},#{self.direction(*refdir)})")
            plane = self.add(f"PLANE('',#{axis})")
            face_ids.append(self.add(f"ADVANCED_FACE('',(#{bound}),#{plane},.T.)"))
        shell = self.add("CLOSED_SHELL('',(" + ",".join(f"#{i}" for i in face_ids) + "))")
        return self.add(f"MANIFOLD_SOLID_BREP('',#{shell})")


def write_step(path, name, boxes):
    w = StepWriter()
    solids = [w.solid(*b) for b in boxes]
    ctx = w.add("APPLICATION_CONTEXT('core data for automotive mechanical design processes')")
    w.add(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#{ctx})")
    pctx = w.add(f"PRODUCT_CONTEXT('',#{ctx},'mechanical')")
    pdctx = w.add(f"PRODUCT_DEFINITION_CONTEXT('part definition',#{ctx},'design')")
    lu = w.add("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))")
    pu = w.add("(PLANE_ANGLE_UNIT()NAMED_UNIT(*)SI_UNIT(.RADIAN.))")
    su = w.add("(STERADIAN_UNIT()NAMED_UNIT(*)SI_UNIT(.STERADIAN.))")
    unc = w.add(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),#{lu},'distance_accuracy_value','')")
    gctx = w.add(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#{unc}))GLOBAL_UNIT_ASSIGNED_CONTEXT((#{lu},#{pu},#{su}))REPRESENTATION_CONTEXT('','3D'))")
    top_prod = w.add(f"PRODUCT('{name}','{name}','',(#{pctx}))")
    top_pdf = w.add(f"PRODUCT_DEFINITION_FORMATION('','',#{top_prod})")
    top_pd = w.add(f"PRODUCT_DEFINITION('design','',#{top_pdf},#{pdctx})")
    top_pds = w.add(f"PRODUCT_DEFINITION_SHAPE('','',#{top_pd})")
    origin = w.add(f"AXIS2_PLACEMENT_3D('',#{w.point(0, 0, 0)},#{w.direction(0, 0, 1)},#{w.direction(1, 0, 0)})")
    top_sr = w.add(f"SHAPE_REPRESENTATION('',(#{origin}," + ",".join(f"#{s}" for s in solids) + f"),#{gctx})")
    w.add(f"SHAPE_DEFINITION_REPRESENTATION(#{top_pds},#{top_sr})")
    header = (
        "ISO-10303-21;\nHEADER;\n"
        f"FILE_DESCRIPTION(('Project-derived simplified representation from footprint outline and public nominal height; not manufacturer CAD'),'2;1');\n"
        f"FILE_NAME('{path.name}','2026-11-16T00:00:00',('AI XiangShou hardware'),('AI XiangShou'),'generate_3d_models.py','','');\n"
        "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n"
    )
    path.write_text(header + "\n".join(w.lines) + "\nENDSEC;\nEND-ISO-10303-21;\n", encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tps = [(-1.5, -1.5, 0.0, 1.5, 1.5, 0.9)]
    for k in range(4):
        t = -0.75 + 0.5 * k
        tps += [(-1.5, t - 0.125, 0.0, -1.2, t + 0.125, 0.2),
                  (1.2, t - 0.125, 0.0, 1.5, t + 0.125, 0.2),
                  (t - 0.125, -1.5, 0.0, t + 0.125, -1.2, 0.2),
                  (t - 0.125, 1.2, 0.0, t + 0.125, 1.5, 0.2)]
    ws = [(-1.0, -1.0, 0.0, 1.0, 1.0, 0.84)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            x0, x1 = (0.6, 1.0) if sx > 0 else (-1.0, -0.6)
            ws.append((x0, sy * 0.6 - 0.2, 0.0, x1, sy * 0.6 + 0.2, 0.2))
    write_step(OUT / "VQFN-16-1EP_3x3mm_P0.5mm_EP1.68x1.68mm.step", "TPS62130_VQFN16_simplified", tps)
    write_step(OUT / "LED_WS2812B-2020_PLCC4_2.0x2.0mm.step", "WS2812B-2020_simplified", ws)
    print("written:", *[p.name for p in sorted(OUT.glob("*.step"))])


if __name__ == "__main__":
    main()