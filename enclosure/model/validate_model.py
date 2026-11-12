from pathlib import Path
import json, math, zipfile, struct
from xml.etree import ElementTree as ET
import cadquery as cq
import trimesh
import build_model as b

OUT=Path('/mnt/agents/output/model')
report={'geometry':{},'interference_0deg':{},'motion_sweep':{},'insertion_paths':{},'exports':{}}
# 实际STL网格：有限顶点、封闭性、尺寸。
for name in b.parts:
    m=trimesh.load_mesh(OUT/f'{name}.stl',process=True)
    report['geometry'][name]={
        'watertight':bool(m.is_watertight),'finite':bool(__import__('numpy').isfinite(m.vertices).all() and __import__('numpy').isfinite(m.faces).all()),
        'triangles':int(len(m.faces)),'bounds_mm':m.bounds.tolist(),
        'extents_mm':m.extents.tolist(),'volume_mm3':float(m.volume)}

moving_names=['前盖','PCBA','后盖','功能键','转动托架']
fixed_names=['壁挂墙板','铰链销']
def moved(shape,angle=0,y=0,z=0,x=0):
    s=shape
    if angle: s=s.rotate((0,-25,-5),(1,-25,-5),angle)
    if x or y or z: s=s.translate((x,y,z))
    return s

def vol(a,c):
    try:return a.intersect(c).Volume()
    except Exception:return float('nan')

pairs=[('前盖','后盖'),('前盖','PCBA'),('后盖','PCBA'),('后盖','功能键'),
       ('后盖','壁挂墙板'),('后盖','转动托架'),('后盖','铰链销'),('后盖','锁止销'),
       ('转动托架','壁挂墙板'),('转动托架','铰链销'),('转动托架','锁止销'),
       ('壁挂墙板','铰链销'),('壁挂墙板','锁止销')]
for a,c in pairs:
    report['interference_0deg'][f'{a} / {c}']=vol(b.parts[a],b.parts[c])

# 0~10度每1度检查主机和托架相对墙板、铰链销；锁止销必须先拔出。
collisions=[]
for angle in range(11):
    moving=cq.Compound.makeCompound([moved(b.parts[n],angle) for n in moving_names])
    for fixed in fixed_names:
        v=vol(moving,b.parts[fixed])
        if not math.isfinite(v) or v>1e-4:collisions.append({'angle':angle,'fixed':fixed,'volume':v})
report['motion_sweep']={'angles_tested':list(range(11)),'lock_pin_removed':True,'collisions':collisions}
# 10度最终锁止销孔位检查。
lock10pin=b.parts['锁止销'].rotate((0,-25,-5),(1,-25,-5),10)
moving10=cq.Compound.makeCompound([moved(b.parts[n],10) for n in moving_names])
report['motion_sweep']['lock_pin_10deg_intersection']=vol(lock10pin,b.parts['壁挂墙板'])
report['motion_sweep']['lock_pin_10deg_cradle_intersection']=vol(lock10pin,b.parts['转动托架'].rotate((0,-25,-5),(1,-25,-5),10))

# 前盖从+Z 40mm装配到后盖与PCBA。
front_path=[]
for dz in [40,20,10,5,2,1,0]:
    f=moved(b.parts['前盖'],z=dz)
    fixed=cq.Compound.makeCompound([b.parts['后盖'],b.parts['PCBA']])
    v=vol(f,fixed)
    if v>1e-4:front_path.append({'offset_z':dz,'volume':v})
report['insertion_paths']['front_Z']={'offsets_mm':[40,20,10,5,2,1,0],'collisions':front_path}
# PCBA从+Z 30mm放入后盖。
pcb_path=[]
for dz in [30,15,8,4,2,1,0]:
    v=vol(moved(b.parts['PCBA'],z=dz),b.parts['后盖'])
    if v>1e-4:pcb_path.append({'offset_z':dz,'volume':v})
report['insertion_paths']['pcba_Z']={'offsets_mm':[30,15,8,4,2,1,0],'collisions':pcb_path}
# 主机后盖沿-Y滑入已固定托架，锁止销未插入。
slide_path=[]
for dy in [30,20,10,5,2,1,0]:
    rear=b.parts['后盖'].translate((0,dy,0))
    fixed=cq.Compound.makeCompound([b.parts['壁挂墙板'],b.parts['转动托架']])
    v=vol(rear,fixed)
    if v>1e-4:slide_path.append({'offset_y':dy,'volume':v})
report['insertion_paths']['rear_slide_minus_Y']={'offsets_mm':[30,20,10,5,2,1,0],'collisions':slide_path}
# 两销沿-X插入，检查完整轴向路径。
for pinname,key in [('铰链销','hinge_pin_X'),('锁止销','lock_pin_X')]:
    hits=[]
    fixed=cq.Compound.makeCompound([b.parts['壁挂墙板'],b.parts['转动托架']])
    for dx in [70,50,30,15,5,0]:
        v=vol(b.parts[pinname].translate((dx,0,0)),fixed)
        if v>1e-4:hits.append({'offset_x':dx,'volume':v})
    report['insertion_paths'][key]={'offsets_mm':[70,50,30,15,5,0],'collisions':hits}

# STEP重新导入。
step=cq.importers.importStep(str(OUT/'AI相守.step'))
report['exports']['STEP']={'valid':bool(step.val().isValid()),'solids':len(step.solids().vals()),
                            'bbox_mm':[step.val().BoundingBox().xlen,step.val().BoundingBox().ylen,step.val().BoundingBox().zlen]}
# GLB容器、节点、单位和尺寸。
glb=(OUT/'AI相守.glb').read_bytes()
length,typ=struct.unpack_from('<II',glb,12)
g=json.loads(glb[20:20+length])
scene=trimesh.load(OUT/'AI相守.glb',force='scene')
report['exports']['GLB']={'scenes':len(g.get('scenes',[])),'nodes':len(g.get('nodes',[])),
    'meshes':len(g.get('meshes',[])),'materials':len(g.get('materials',[])),
    'node_names':[n.get('name') for n in g.get('nodes',[])],
    'mesh_primitive_counts':[len(m['primitives']) for m in g.get('meshes',[])],
    'bounds_m':scene.bounds.tolist(),'extents_m':scene.extents.tolist(),
    'triangles':int(sum(len(f) for f in scene.triangles)) if hasattr(scene,'triangles') else None,
    'external_buffers':[x for x in g.get('buffers',[]) if 'uri' in x],
    'up_axis_extras':g.get('asset',{}).get('extras',{}).get('up_axis')}
# 3MF ZIP/XML/对象/单位与重新读取。
with zipfile.ZipFile(OUT/'AI相守.3mf') as z:
    bad=z.testzip(); names=z.namelist(); root=ET.fromstring(z.read('3D/3dmodel.model'))
ns={'m':'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
objs=root.findall('m:resources/m:object',ns); items=root.findall('m:build/m:item',ns)
objids={o.attrib['id'] for o in objs}
report['exports']['3MF']={'zip_bad_member':bad,'files':names,'unit':root.attrib.get('unit'),
    'objects':len(objs),'object_names':[o.attrib.get('name') for o in objs],'build_items':len(items),
    'all_build_refs_valid':all(i.attrib['objectid'] in objids for i in items),
    'all_meshes_nonempty':all(len(o.findall('m:mesh/m:triangles/m:triangle',ns))>0 for o in objs)}
try:
    tm=trimesh.load(OUT/'AI相守.3mf',force='scene')
    report['exports']['3MF']['reopen_extents_mm']=tm.extents.tolist()
    report['exports']['3MF']['reopen_geometry_count']=len(tm.geometry)
except Exception as e:
    report['exports']['3MF']['reopen_error']=str(e)
(OUT/'验证记录.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
