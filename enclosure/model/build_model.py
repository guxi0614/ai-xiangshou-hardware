# AI相守居家长者毫米波监护终端
# 参数化CAD源文件；单位：mm；坐标：X宽度，Y高度（向上），Z深度（向前）
from pathlib import Path
import json, math, zipfile
from xml.etree.ElementTree import Element, SubElement, ElementTree
import cadquery as cq
from cadquery import Vector

OUT = Path('/mnt/agents/output/model')
OUT.mkdir(parents=True, exist_ok=True)
P = {
    'width': 78.0, 'height': 78.0, 'depth': 22.0,
    'front_wall': 1.5, 'rear_wall': 2.0, 'seam': 0.25,
    'slide_clearance_per_side': 0.20, 'pin_clearance_diametral': 0.30,
    'pcba': [54.0, 54.0, 1.6], 'pcba_bottom_z': 5.6,
    'usb_opening': [10.0, 4.0], 'button_opening': [11.0, 4.8],
}

def rr_wire(w, h, r, z=0.0):
    return (cq.Workplane('XY').workplane(offset=z)
        .moveTo(-w/2+r, -h/2).lineTo(w/2-r, -h/2)
        .radiusArc((w/2, -h/2+r), -r).lineTo(w/2, h/2-r)
        .radiusArc((w/2-r, h/2), -r).lineTo(-w/2+r, h/2)
        .radiusArc((-w/2, h/2-r), -r).lineTo(-w/2, -h/2+r)
        .radiusArc((-w/2+r, -h/2), -r).close().val())

def loft(sections):
    return cq.Workplane(obj=cq.Solid.makeLoft([rr_wire(*s) for s in sections], True))

def rounded_prism(w,h,r,z0,z1):
    return loft([(w,h,r,z0),(w,h,r,z1)])

def rounded_box(w,d,h,r,center):
    return (cq.Workplane('XY').box(w,d,h).edges('|Y').fillet(r)
            .translate(center))

def cyl_x(radius,length,center,inner=0):
    wp = cq.Workplane('YZ').center(center[1],center[2]).circle(radius)
    if inner: wp = wp.circle(inner)
    return wp.extrude(length/2,both=True).translate((center[0],0,0))

# 1. 前盖：连续圆润截面放样，中央平面到内表面的法向厚度为1.5mm。
front_outer = loft([
    (76.6,76.6,15.0,6.25), (78.0,78.0,16.0,8.0),
    (78.0,78.0,16.0,18.0), (74.0,74.0,15.0,20.8),
    (66.0,66.0,13.0,22.0)])
front_inner = loft([
    (73.4,73.4,13.4,5.85), (75.0,75.0,14.5,7.9),
    (75.0,75.0,14.5,17.8), (71.0,71.0,13.4,19.5),
    (63.0,63.0,11.5,20.5)])
front = front_outer.cut(front_inner)
# 固定柱仅位于四角雷达净空区之外。
for x in (-29,29):
    for y in (-29,29):
        boss = (cq.Workplane('XY').workplane(offset=6.0).center(x,y)
                .circle(3.1).circle(1.35).extrude(7.0))
        front = front.union(boss)
# 微型品牌字样为0.05mm浅浮雕，实际量产建议移印。
try:
    logo = (cq.Workplane('XY').workplane(offset=21.995).center(0,-24)
            .text('AI相守',4.0,0.055,font='Noto Sans CJK SC',
                  fontPath='/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',
                  halign='center',valign='center',combine=False))
    front = front.union(logo)
except Exception as e:
    print('Logo emboss warning:',e)
front = front.clean()

# 2. 后盖：浅灰底座、四螺丝固定、背部燕尾滑舌、底部接口。
rear_outer = loft([
    (73.0,73.0,14.0,0.0), (76.6,76.6,15.3,1.2),
    (76.6,76.6,15.3,6.0)])
rear_inner = loft([
    (69.0,69.0,12.0,2.0), (72.4,72.4,13.2,2.8),
    (72.4,72.4,13.2,6.4)])
rear = rear_outer.cut(rear_inner)
# PCBA支撑柱在四角，不进入雷达正面区域。
for x in (-23,23):
    for y in (-23,23):
        rear = rear.union(cq.Workplane('XY').workplane(offset=2.0).center(x,y)
                          .circle(2.8).circle(1.15).extrude(3.6))
        rear = rear.cut(cq.Workplane('XY').workplane(offset=-0.2).center(x,y)
                        .circle(1.2).extrude(2.4))
# 前后盖连接孔及背面沉孔。
for x in (-29,29):
    for y in (-29,29):
        rear = rear.cut(cq.Workplane('XY').workplane(offset=-0.2).center(x,y)
                        .circle(1.2).extrude(2.5))
        rear = rear.cut(cq.Workplane('XY').workplane(offset=-0.2).center(x,y)
                        .circle(2.3).extrude(0.9))
# 底部USB-C开口（左侧）与微凹椭圆功能键开口（右侧）。
usb_cut = rounded_box(10.0,18.0,4.0,1.85,(-12,-37.0,3.8))
button_cut = rounded_box(11.0,18.0,4.8,2.25,(14,-37.0,3.8))
rear = rear.cut(usb_cut).cut(button_cut)
# 背部燕尾滑舌：底端宽、根部窄；Y向下滑入托架。
tongue = (cq.Workplane('XZ').moveTo(-8,0.05).lineTo(8,0.05)
          .lineTo(11,-2.0).lineTo(-11,-2.0).close().extrude(18,both=True))
rear = rear.union(tongue).clean()

# 3. PCBA视觉装配体：板、ESP32-S3、60GHz雷达模块、USB连接器及元件。
pcb = rounded_prism(54,54,4.0,5.6,7.2)
for x in (-23,23):
    for y in (-23,23):
        pcb = pcb.cut(cq.Workplane('XY').workplane(offset=5.4).center(x,y)
                      .circle(1.25).extrude(2.0))
radar = rounded_prism(18,18,1.2,7.2,9.0).translate((0,8,0))
esp = rounded_prism(16,20,0.8,7.2,8.6).translate((-13,-10,0))
usb_metal = rounded_box(8.8,8.0,3.0,1.45,(-12,-31.0,3.8))
usb_tongue = cq.Workplane('XY').box(6.0,5.0,0.7).translate((-12,-32.0,3.8))
switch = cq.Workplane('XY').box(5.0,4.0,2.0).translate((14,-29,4.3))
chips = []
for x,y,w,h in [(13,14,7,7),(15,-7,8,5),(-17,15,5,8),(5,-17,6,4)]:
    chips.append(cq.Workplane('XY').box(w,h,1.2).translate((x,y,7.8)).val())
pcba = cq.Compound.makeCompound([pcb.val(),radar.val(),esp.val(),usb_metal.val(),
                                 usb_tongue.val(),switch.val()]+chips)

# 4. 底部功能键：外表面比后盖外表面内缩0.5mm，带内侧防脱翻边。
button = rounded_box(10.2,4.0,4.0,1.85,(14,-35.8,3.8))
flange = rounded_box(11.8,1.0,3.0,1.45,(14,-33.5,3.8))
button = button.union(flange).clean()

# 5. 可拆壁挂支架：墙板 + 转动托架 + 铰链销 + 两档锁止销。
wall = rounded_prism(60,64,6,-8.5,-5.5)
# 中央让位窗避免转动筒与锁止耳扫过墙板实体。
wall = wall.cut(cq.Workplane('XY').box(42,58,5).translate((0,-1,-7)))
for x in (-26,26):
    for y in (-25,25):
        wall = wall.cut(cq.Workplane('XY').workplane(offset=-8.7).center(x,y)
                        .circle(2.25).extrude(3.4))
        wall = wall.cut(cq.Workplane('XY').workplane(offset=-8.7).center(x,y)
                        .circle(3.6).extrude(1.0))
# 铰轴和锁止孔位置。
hinge = (0,-25.0,-5.0)
lock0 = (0,-5.0,-6.0)
a = math.radians(10)
dy,dz = 20.0,-1.0
lock10 = (0, hinge[1]+dy*math.cos(a)-dz*math.sin(a),
             hinge[2]+dy*math.sin(a)+dz*math.cos(a))
for x in (-26,26):
    # 墙板耳座：铰链孔 + 两个独立锁止孔。
    ear_h = cyl_x(5.0,4.0,(x,*hinge[1:]),2.15)
    ear_0 = cyl_x(4.0,4.0,(x,*lock0[1:]),1.20)
    ear_10 = cyl_x(2.2,4.0,(x,*lock10[1:]),1.20)
    support = cq.Workplane('XY').box(4,14,5).translate((x,-19,-7))
    wall = wall.union(ear_h).union(ear_0).union(ear_10).union(support)
# 合并后重新钻孔，避免连接根填封口孔。
wall = wall.cut(cyl_x(2.15,60.0,hinge))
wall = wall.cut(cyl_x(1.20,60.0,lock0)).cut(cyl_x(1.20,60.0,lock10))
wall = wall.clean()

cradle = rounded_prism(46,48,4,-4.8,-0.2)
# 与后盖滑舌配对的0.20mm/侧间隙燕尾槽。
channel = (cq.Workplane('XZ').moveTo(-8.2,0.10).lineTo(8.2,0.10)
           .lineTo(11.2,-2.0).lineTo(11.2,-2.4).lineTo(-11.2,-2.4)
           .lineTo(-11.2,-2.0).close().extrude(25,both=True))
cradle = cradle.cut(channel)
# 上端实体止挡，防止主机继续上滑；下端开放用于向下滑装。
# 铰链筒、连接根与锁止耳。
cradle = cradle.union(cyl_x(5.0,42.0,hinge,2.15))
cradle = cradle.union(cq.Workplane('XY').box(42,8,4.6).translate((0,-23,-3.0)))
cradle = cradle.union(cyl_x(4.0,42.0,lock0,1.20))
cradle = cradle.cut(cyl_x(2.15,48.0,hinge)).cut(cyl_x(1.20,48.0,lock0)).clean()
hinge_pin = cyl_x(2.0,56.0,hinge)
lock_pin = cyl_x(1.15,56.0,lock0)

# 状态灯仅为视觉件，不在完整透波前盖上开孔。
led = cq.Workplane('XY').workplane(offset=22.0).center(0,-10).circle(0.55).extrude(0.05)

parts = {
    '前盖': front.val(), 'PCBA': pcba, '后盖': rear.val(), '功能键': button.val(),
    '壁挂墙板': wall.val(), '转动托架': cradle.val(),
    '铰链销': hinge_pin.val(), '锁止销': lock_pin.val(), '状态灯标识': led.val()
}
colors = {
    '前盖': (0.91,0.885,0.82), 'PCBA': (0.08,0.34,0.16),
    '后盖': (0.55,0.56,0.55), '功能键': (0.62,0.63,0.61),
    '壁挂墙板': (0.48,0.49,0.48), '转动托架': (0.52,0.53,0.51),
    '铰链销': (0.65,0.66,0.64), '锁止销': (0.65,0.66,0.64),
    '状态灯标识': (0.05,0.75,0.68)
}
assy = cq.Assembly(name='AI相守')
for name,shape in parts.items():
    assy.add(shape,name=name,color=cq.Color(*colors[name]))
assy.export(str(OUT/'AI相守.step'))
assy.export(str(OUT/'AI相守.glb'),tolerance=0.08,angularTolerance=0.12)

# 单件STL用于几何验证和后续切片拆件。
for name,shape in parts.items():
    shape.exportStl(str(OUT/f'{name}.stl'),tolerance=0.06,angularTolerance=0.12)

# 由同一CAD网格生成米制GLB；每个逻辑零件只保留一个命名节点。
import trimesh, struct
scene=trimesh.Scene()
for name in parts:
    mesh=trimesh.load_mesh(OUT/f'{name}.stl',process=True)
    mesh.apply_scale(0.001)
    rgba=tuple(int(255*c) for c in colors[name])+(255,)
    material=trimesh.visual.material.PBRMaterial(name=name,
        baseColorFactor=[c/255 for c in rgba],metallicFactor=0.0,roughnessFactor=0.68)
    mesh.visual=trimesh.visual.TextureVisuals(material=material)
    scene.add_geometry(mesh,geom_name=name,node_name=name)
glb=scene.export(file_type='glb')
# 写入实际上轴元数据，不改变几何方向。
magic,ver,total=struct.unpack_from('<III',glb,0)
json_len,json_type=struct.unpack_from('<II',glb,12)
g=json.loads(glb[20:20+json_len])
g.setdefault('asset',{}).setdefault('extras',{})['up_axis']='y'
rest=glb[20+json_len:]
js=json.dumps(g,ensure_ascii=False,separators=(',',':')).encode('utf-8')
js+=b' '*((-len(js))%4)
glb=struct.pack('<III',magic,ver,12+8+len(js)+len(rest))+struct.pack('<II',len(js),json_type)+js+rest
(OUT/'AI相守.glb').write_bytes(glb)

# 单色3MF：保留各零件名称和装配坐标，单位mm。
def tess(shape):
    vs,ts = shape.tessellate(0.08,0.12)
    return [(v.x,v.y,v.z) for v in vs],ts
NS='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
model=Element('model',{'unit':'millimeter','xml:lang':'zh-CN','xmlns':NS})
res=SubElement(model,'resources'); build=SubElement(model,'build')
for idx,(name,shape) in enumerate(parts.items(),1):
    vs,ts=tess(shape)
    obj=SubElement(res,'object',{'id':str(idx),'name':name,'type':'model'})
    mesh=SubElement(obj,'mesh'); verts=SubElement(mesh,'vertices'); tris=SubElement(mesh,'triangles')
    for x,y,z in vs: SubElement(verts,'vertex',{'x':f'{x:.6f}','y':f'{y:.6f}','z':f'{z:.6f}'})
    for a,b,c in ts: SubElement(tris,'triangle',{'v1':str(a),'v2':str(b),'v3':str(c)})
    SubElement(build,'item',{'objectid':str(idx)})
ct='''<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>'''
rels='''<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'''
with zipfile.ZipFile(OUT/'AI相守.3mf','w',zipfile.ZIP_DEFLATED) as z:
    z.writestr('[Content_Types].xml',ct); z.writestr('_rels/.rels',rels)
    ElementTree(model).write(z.open('3D/3dmodel.model','w'),encoding='utf-8',xml_declaration=True)

meta={'parameters':P,'parts':list(parts),'hinge_pivot_mm':hinge,'lock0_mm':lock0,
      'lock10_mm':lock10,'tilt_axis':'X','tilt_angle_deg':10,
      'print_parts':[n for n in parts if n not in ('状态灯标识',)],
      'notes':['GLB长度单位由导出检查确认','3MF为单色完整装配，未做打印摆盘',
               'PCBA和接口尺寸为外观结构占位，须按实物更新']}
(OUT/'model_meta.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
print('Built:', ', '.join(parts))
for n,s in parts.items():
    bb=s.BoundingBox()
    print(n,'valid=',s.isValid(),'solids=',len(s.Solids()),'bbox=',(bb.xlen,bb.ylen,bb.zlen),'volume=',round(s.Volume(),2))
