"""Blender 5 background bake. Pass frame numbers after -- or omit for all."""
import bpy as b
import json, sys, os
from pathlib import Path
from math import sin, cos, pi, radians
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

root = Path(__file__).resolve().parents[1]
out = root / "outputs/handset"
out.mkdir(exist_ok=True, parents=True)
os.chdir(out)
b.ops.wm.read_factory_settings(use_empty=True)
scene = b.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 24
scene.cycles.max_bounces = 4
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 640,480
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.render.image_settings.color_mode = 'RGBA'
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = .001
scene.world = b.data.worlds.new('Window light')
scene.world.color = (.32,.34,.38)
scene.view_settings.look = 'AgX - Medium High Contrast'
prefs=b.context.preferences.addons['cycles'].preferences
if any(d.type=='OPTIX' for d in prefs.get_devices_for_type('OPTIX')):
    prefs.compute_device_type='OPTIX'
    for d in prefs.devices:
        d.use=d.type=='OPTIX'
    scene.cycles.device='GPU'

def material(name, color, rough=.4, metal=0, grain=0):
    m=b.data.materials.new(name)
    m.diffuse_color=(*color,1)
    m.use_nodes=True
    n=m.node_tree.nodes
    link=m.node_tree.links.new
    s=n.get('Principled BSDF')
    s.inputs['Base Color'].default_value=(*color,1)
    s.inputs['Roughness'].default_value=rough
    s.inputs['Metallic'].default_value=metal
    if grain:
        noise=n.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value=grain
        link(n.new('ShaderNodeTexCoord').outputs['Object'],noise.inputs[0])
        bump=n.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value=.24
        bump.inputs['Distance'].default_value=.09
        link(noise.outputs[0],bump.inputs['Height'])
        link(bump.outputs[0],s.inputs['Normal'])
    return m

skin=material('Palm',(.57,.295,.19),.49,0,2.1)
shader=skin.node_tree.nodes.get('Principled BSDF')
shader.inputs['Subsurface Weight'].default_value=.27
shader.inputs['Subsurface Scale'].default_value=1.8
nail=material('Nail',(.57,.264,.196),.36)
ivory=material('Pad print',(.89,.85,.73))
shell=material('Warm graphite',(.023,.024,.028),.33,.21,4)
rear=material('Battery cover',(.082,.079,.074),.41,.2,3)
chrome=material('Chrome',(.68,.65,.59),.23,.85)
dark=material('Recess',(.002,.003,.004),.62)
key=material('Black keycap',(.014,.015,.02),.26,.08)
lcd=material('LCD blank',(.36,.45,.26),.28)
blue=material('Call',(.22,.64,.65))
red=material('Hang up',(.87,.23,.14))
b.ops.object.empty_add()
rig=b.context.object
rig.name='Grip'
def obj(o,name,m):
    o.name=name
    o.parent=rig
    o.data.materials.append(m)
    for p in getattr(o.data,'polygons',()):
        p.use_smooth=True
    return o

def box(name,xyz,size,r,m):
    b.ops.mesh.primitive_cube_add(location=xyz)
    o=b.context.object
    o.dimensions=size
    b.ops.object.transform_apply(location=False,rotation=False,scale=True)
    mod=o.modifiers.new('Mould','BEVEL')
    mod.width=r
    mod.segments=5
    o.modifiers.new('Normals','WEIGHTED_NORMAL')
    return obj(o,name,m)

def ball(name,pos,scale,m):
    b.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=20,location=pos)
    o=b.context.object
    o.scale=scale
    return obj(o,name,m)

def loft(name,rings,m,sub=2):
    count=len(rings[0])
    verts=[p for ring in rings for p in ring]
    faces=[tuple(reversed(range(count)))]
    for j in range(len(rings)-1):
        for i in range(count):
            a=j*count+i
            d=j*count+(i+1)%count
            faces.append((a,d,d+count,a+count))
    faces.append(tuple(range(len(verts)-count,len(verts))))
    mesh=b.data.meshes.new(name)
    mesh.from_pydata(verts,[],faces)
    o=b.data.objects.new(name,mesh)
    scene.collection.objects.link(o)
    mod=o.modifiers.new('Contour','SUBSURF')
    mod.levels=mod.render_levels=sub
    return obj(o,name,m)

angles=[2*pi*i/48 for i in range(48)]
def power(x,p):
    return abs(x)**p*(1 if x>=0 else -1)

def body(name,sections,m):
    return loft(name,[[(w*power(cos(a),.32),h*power(sin(a),.32),z)
                       for a in angles] for z,w,h in sections],m)

body('Back',[(-10,15,60),(-9.6,18,64),(-7,20.1,66),(-2,20.4,66.4),(-1,20.3,66.4)],rear)
body('Seam',[(-1.2,20,66),(-.4,20.4,66.3),(0,20.2,66)],dark)
body('Metal rim',[(-.4,20,66),(0,20.5,66.5),(6,20.5,66.5),(9,19.3,65.6),(9.3,18,64.5)],chrome)
body('Faceplate',[(6,19.9,65.7),(8,19.6,65.6),(9.9,18.3,64.4),(10,17.5,63.8),(10,14,60)],shell)
for yy,hh,rr,m in [(66,7,3.8,chrome),(70,2,3.4,rear),(78,15,2.9,rear)]:
    b.ops.mesh.primitive_cylinder_add(vertices=48,radius=rr,depth=hh,location=(16,yy,-3),rotation=(pi/2,0,0))
    obj(b.context.object,'Antenna',m)
ball('Tip',(16,85.3,-3),(2.9,3.2,2.9),rear)
box('Earpiece rim',(0,56,10),(13,2.5,.7),.34,rear)
box('Receiver',(0,56,10.37),(12,1.5,.3),.14,dark)
for i in range(-9,10):
    ball('Grille',(i*.59,56,10.52),(.07,.64,.07),rear)
ball('Lamp',(0,63,9.96),(1.1,1.35,.42),ivory)
box('LCD well',(0,28.5,9.9),(33,32,1.4),.65,dark)
box('LCD glass',(0,28.5,10.52),(30.8,29.8,.42),.2,lcd)
font=b.data.fonts.load('C:/Windows/Fonts/arialbd.ttf')
jp=b.data.fonts.load('C:/Windows/Fonts/msgothic.ttc')
def print_on(text,x,y,z,size,m=ivory):
    data=b.data.curves.new(text,'FONT')
    data.body=text
    data.font=font if text.isascii() else jp
    data.size=size
    data.align_x=data.align_y='CENTER'
    o=b.data.objects.new(text,data)
    scene.collection.objects.link(o)
    o.location=(x,y,z)
    return obj(o,'Ink '+text,m)

print_on('DoCoMo',-10,48,10.12,3.2)
print_on('NTT',-13.5,50.3,10.12,1.45)
print_on('F501i',0,10.3,10.12,3.25)
def button(x,y,w,h,text,sz=2.5,m=ivory):
    box('Seat',(x,y,10),(w+.65,h+.65,1.1),.53,dark)
    o=box('Key '+text,(x,y,10.6),(w,h,2.1),1,key)
    print_on(text,x,y,11.69,sz,m)
    return o

for x,t in [(-12.6,'メニュー'),(12.6,'クリア')]:
    button(x,4.5,9.2,4.6,t,1.95)
for x,t in [(-12.6,'TEL'),(12.6,'END')]:
    button(x,-10.5,9,4.8,t,2.5,blue if x<0 else red)
for i,t in enumerate(['▲','▼','◀','▶','●']):
    x,y=[(0,4),(0,-10),(-10,-3),(10,-3),(0,-3)][i]
    button(x,y,11 if i!=4 else 7,5.5 if i!=4 else 7,t,3.1)
for i,v in enumerate('123456789*0#'):
    x,y=12*(i%3-1),-19-8.3*(i//3)
    button(x,y,10.7,6,'')
    print_on(v,x-2.6,y,11.7,4.4)
    print_on(['あ','か','さ','た','な','は','ま','や','ら','゛','わ','記'][i],x+1.9,y+.9,11.7,1.9)
    print_on(['','ABC','DEF','GHI','JKL','MNO','PQRS','TUV','WXYZ','','+',''][i],x+1.8,y-1,11.7,1.52)
for i,t in enumerate(['文字','マナー','機能']):
    button((i-1)*12,-52,10,4.4,t,2.05)
for i in range(4):
    ball('Mic',((i-1.5)*.97,-59,10),(.32,.38,.18),dark)

# Elliptic cross sections along each finger. A separate mesh for the thumbnail.
def digit(name,sections,axis):
    rings=[]
    for i,(x,y,z,w,h) in enumerate(sections):
        tangent=Vector(sections[min(i+1,len(sections)-1)][:3])-Vector(sections[max(0,i-1)][:3])
        side=Vector(axis).cross(tangent).normalized()
        up=tangent.cross(side).normalized()
        rings.append([Vector((x,y,z))+w*cos(a)*side+h*sin(a)*up for a in angles])
    return loft(name,rings,skin)

palm=digit('Palm and forearm',[(157,-180,-68,36,27),(96,-128,-43,33,24),(68,-103,-30,30,22),
    (54,-87,-24,28,21),(44,-78,-21,29,21),(26,-66,-17,35,20),(13,-56,-16,39,16),
    (9,-38,-18,36,13),(5,-21,-20,34,11),(2,-6,-21,31,10),(1,3,-21,25,7),
    (0,7,-21,17,1)],(0,0,1))
nails=[]
for i,(yy,reach,rad) in enumerate([(0,1,8.4),(-17,3,8.6),(-34,2,8.1),(-50,-1,7)]):
    finger=digit(['Index','Middle','Ring','Little'][i],[
        (5,yy-4,-21,7,6),(-13,yy-2,-19,9,rad),(-22,yy,-17,8,rad),
        (-27-reach,yy,-10,7.6,rad),(-28-reach,yy-1,-2,7.1,rad*.96),
        (-27-reach,yy-1,3,7,rad*.94),(-26-reach,yy-1,4,6.65,rad*.89),
        (-26-reach,yy-1,5,6.7,rad*.94),(-22-reach,yy-1,10,6.1,rad*.94),
        (-19-reach,yy-1,12,5.2,rad*.83),(-17-reach,yy-1,13.5,3,rad*.62),
        (-16-reach,yy-1,14,1,1)],(0,1,0))
    nails.append((finger, -22.7-reach,yy-1,3.7,rad*.62,-.20+i*.14))
thumb=digit('Thumb',[(46,-80,-23,10,10),(40,-62,-17,15,15),(35,-44,-9,16,16),
    (37,-29,0,13,12),(35,-19,8,11,10),(32,-13,13,10,9.8),
    (26,-10,17,9,8.5),(23,-9,18,8.9,8.5),(21,-8,18.8,9,8.7),
    (19,-7,19,8.6,8.1),(17,-6,19.6,8.8,8.4),(12,-4,20,9,8),
    (8,-3,20,8,7.3),(5,-2,19.8,6,6),(3,-1.5,19.5,3,3),(2.6,-1,19.3,1,1)],(0,0,1))

def activate(o):
    b.ops.object.select_all(action='DESELECT')
    o.select_set(True)
    b.context.view_layer.objects.active=o

for o in (palm,thumb):
    activate(o)
    b.ops.object.convert(target='MESH')
palm.select_set(True)
b.ops.object.join()
thumb.data.remesh_voxel_size=.59
b.ops.object.voxel_remesh()
sm=thumb.modifiers.new('Thenar blend','SMOOTH')
sm.factor=.84
sm.iterations=16
for f in thumb.data.polygons:
    f.use_smooth=True
nails.append((thumb,10.7,-3.7,5.6,5.3,-.36))
b.context.view_layer.update()
for finger,x,y,w,h,theta in nails:
    surface=finger.evaluated_get(b.context.evaluated_depsgraph_get())
    rings=[]
    for radius in (.01,.36,.72,.94,1,1.025):
        points=[]
        for a in angles:
            u,v=w*radius*power(cos(a),.69),h*radius*power(sin(a),.69)
            px=x+u*cos(theta)-v*sin(theta)
            py=y+v*cos(theta)+u*sin(theta)
            hit,pt,normal,_=surface.ray_cast((px,py,50),(0,0,-1))
            assert hit
            points.append(pt+normal*(.08+.25*(1-radius**2) if radius<=1 else -.22))
        rings.append(points)
    plate=loft('Nail plate',rings,nail,1)
    import bmesh
    bm=bmesh.new()
    bm.from_mesh(plate.data)
    bm.faces.ensure_lookup_table()
    bm.faces.remove(bm.faces[-1])
    bm.normal_update()
    bm.to_mesh(plate.data)
    bm.free()
def light(loc,power,size,color):
    b.ops.object.light_add(type='AREA',location=loc)
    l=b.context.object
    l.rotation_euler=(-Vector(loc)).to_track_quat('-Z','Y').to_euler()
    l.data.energy=power
    l.data.shape='DISK'
    l.data.size=size
    l.data.color=color
light((-130,190,240),1450000,175,(1,.93,.84))
light((180,70,50),640000,130,(.79,.89,1))
light((-90,10,-130),520000,150,(.84,.88,1))
b.ops.object.camera_add(location=(0,0,465))
cam=scene.camera=b.context.object
cam.data.lens=76
cam.data.clip_end=2000
scene.frame_end=5
b.context.preferences.filepaths.save_version=0
corners={}
for frame,(x,y,z,rx,ry,rz) in enumerate([
        (62,-118,-61,37,-49,-26),(36,-77,-46,26,-32,-15),
        (9,-27,-17,13,-14,-2),(-6,-10,2,2,-4,6),(-4,-12,0,5,-6,3)],1):
    rig.location=(x,y,z)
    rig.rotation_euler=tuple(map(radians,(rx,ry,rz)))
    for attr in ('location','rotation_euler'):
        rig.keyframe_insert(attr,frame=frame)
    scene.frame_set(frame)
    corners[frame]=[]
    for u,v in [(-14.9,42.9),(14.9,42.9),(14.9,14.1),(-14.9,14.1)]:
        p=world_to_camera_view(scene,cam,rig.matrix_world @ Vector((u,v,10.74)))
        corners[frame].append([640*p.x,480*(1-p.y)])
(out/'lcd.json').write_text(json.dumps(corners))
b.ops.wm.save_as_mainfile(filepath=str(out/'F501i.blend'))
for f in (list(map(int,sys.argv[sys.argv.index('--')+1:])) if '--' in sys.argv else []) or [5,1,2,3,4]:
    scene.frame_set(f)
    scene.render.filepath=str(out/f'raw{f}.png')
    b.ops.render.render(write_still=True)

