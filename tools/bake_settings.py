"""Blender 5: blender -b --factory-startup -P tools/bake_settings.py
Dimensions in drawing units (1 unit = 1 pixel at the faceplate in shot 3).
"""
import math
from math import sin, cos, radians, pi
from pathlib import Path
import random
import sys

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "images/UI/setting"
random.seed(19)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.render.resolution_percentage = 100
scene.render.resolution_x = 640
scene.render.resolution_y = 480
scene.cycles.samples = 128
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 3
scene.cycles.use_adaptive_sampling = False
scene.cycles.pixel_filter_type = 'GAUSSIAN'
scene.cycles.filter_width = .01
scene.render.filter_size = .01
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
prefs = bpy.context.preferences.addons['cycles'].preferences
if any(d.type == 'OPTIX' for d in prefs.get_devices_for_type('OPTIX')):
    prefs.compute_device_type = 'OPTIX'
    scene.cycles.device = 'GPU'
    for device in prefs.devices:
        device.use = device.type == 'OPTIX'
scene.world = bpy.data.worlds.new("Studio")
scene.world.color = (.55, .56, .62)
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'


def finish(name, rgb, rough=.42, metal=0, grain=0, glow=0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    surface = nodes.get('Principled BSDF')
    surface.inputs['Base Color'].default_value = (*rgb, 1)
    surface.inputs['Roughness'].default_value = rough
    surface.inputs['Metallic'].default_value = metal
    if glow:
        surface.inputs['Emission Color'].default_value = (*rgb, 1)
        surface.inputs['Emission Strength'].default_value = glow
    if grain:
        tex = nodes.new('ShaderNodeTexNoise')
        tex.inputs['Scale'].default_value = 1
        tex.inputs['Detail'].default_value = 4
        mapping = nodes.new('ShaderNodeVectorMath')
        mapping.operation = 'MULTIPLY'
        mapping.inputs[1].default_value = (.011, .29, .09) if grain == 2 else (.71,)*3
        link(nodes.new('ShaderNodeNewGeometry').outputs['Position'], mapping.inputs[0])
        if grain == 2:
            tex.inputs['Distortion'].default_value = 1.7
            mapping.inputs[1].default_value = (.019, .20, .09)
        link(mapping.outputs[0], tex.inputs[0])
        ramp = nodes.new('ShaderNodeValToRGB')
        for el, pos, mult in zip(ramp.color_ramp.elements, (.29, .71),
                                 (.35, 1.4) if grain == 2 else (.62, 1.3)):
            el.position = pos
            el.color = (*(c*mult for c in rgb), 1)
        link(tex.outputs[0], ramp.inputs[0])
        link(ramp.outputs[0], surface.inputs['Base Color'])
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = .28
        bump.inputs['Distance'].default_value = .45
        link(tex.outputs[0], bump.inputs['Height'])
        link(bump.outputs[0], surface.inputs['Normal'])
    return mat


paint = finish('Powder coated charcoal', (.023,.031,.033), .62, .14, 1)
rubber = finish('Black rubber', (.009,.010,.011), .54)
plastic = finish('ABS', (.019,.021,.022), .32)
slot = finish('Aperture', (.002,)*3, .95)
steel = finish('Nickel', (.55,.54,.49), .23, .93)
ivory = finish('Silk screen', (.83,.80,.66), .62)
paper = finish('Masking tape', (.85,.679,.406), .83, 0, 1)
ink = finish('Marker', (.019,.013,.009), .88)
red = finish('Rocker', (.49,.018,.006), .27)
led = finish('Pilot', (1,.034,.003), .22, 0, 3)
glass = finish('Smoked acrylic', (.002,.011,.009), .52)
caps = [finish(label, color, .34) for label,color in zip(
    ['Trim','High','Low','Aux','Pan'],
    [(.94,.165,.009),(.92,.61,.026),(.92,.61,.026),(.25,.57,.075),(.028,.35,.58)])]
parts = {}
group = scene.collection


def place(data, name, x,y,z, mat=None, angle=0):
    obj = bpy.data.objects.new(name, data)
    group.objects.link(obj)
    obj.location = (x,-y,z)
    obj.rotation_euler.z = radians(angle)
    if mat and not data.materials:
        data.materials.append(mat)
    return obj


def solid(x,y,z,w,h,depth,mat,bevel=0,angle=0,n=4):
    key = (w,h,depth,mat,n)
    if key not in parts:
        ring = [(.5,.5),(-.5,.5),(-.5,-.5),(.5,-.5)] if n==4 else [
            (.5*cos(i*2*pi/n), .5*sin(i*2*pi/n)) for i in range(n)]
        mesh = bpy.data.meshes.new(mat.name)
        mesh.from_pydata([(a*w,b*h,c*depth/2) for c in (-1,1) for a,b in ring], [],
                         [tuple(reversed(range(n))),tuple(range(n,2*n))]+
                         [(i,(i+1)%n,n+(i+1)%n,n+i) for i in range(n)])
        mesh.update()
        parts[key] = mesh
    obj = place(parts[key],mat.name,x,y,z,mat,angle)
    if bevel:
        mod = obj.modifiers.new('Edge radius', 'BEVEL')
        mod.width = bevel
        mod.segments = 3
        mod.harden_normals = True
    return obj


def disc(x,y,z,d,h,mat,r=0,n=32):
    return solid(x,y,z,d,d,h,mat,r,n=n)


bold = bpy.data.fonts.load('C:/Windows/Fonts/arialbd.ttf')
narrow = bpy.data.fonts.load('C:/Windows/Fonts/arialnb.ttf')
jp = bpy.data.fonts.load('C:/Windows/Fonts/yumindb.ttf')


def mark(x,y,z,string,size,mat=ivory,font=bold,angle=0):
    key = (string,size,mat,font)
    if key not in parts:
        data = bpy.data.curves.new(string,'FONT')
        data.font = font
        data.align_x = 'CENTER'
        data.align_y = 'CENTER'
        data.body = string
        data.size = size
        parts[key] = data
    return place(parts[key],string,x,y,z,mat,angle)


def collection(name):
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    return col


group = collection('Oak worktop')
for i in range(-6,7):
    stain = random.uniform(.8,1.1)
    oak = finish('Oak', (.38*stain,.154*stain,.047*stain), .49, 0, 2)
    solid(444,i*173+36,-91,1800,172,22,oak,2)
group = collection('Chassis')
solid(464,30,-42,834,692,67,rubber,8)
solid(464,29,-8,836,692,16,paint,4)
for x in (48,880):
    solid(x,30,-35,15,695,80,plastic,4)
    for y in (-289,349):
        disc(x,y,5,11,3,steel,1)
        for a in (30,120):
            solid(x,y,6.6,8,1.8,.4,slot,angle=a)
for x in (64,150,235,319,403,487,571,655,739):
    solid(x,27,.15,1.3,680,.3,rubber)
for i,x in enumerate((107,193,277,361,445,529,613,697)):
    group = collection(f'Input {i+1}')
    mark(x,-299,.3,'CHANNEL  '+str(i+1),10)
    mark(x,-273,.3,str(i+1),35)
    solid(x,-249,1,21,11,3,plastic,1)
    solid(x,-249,3,14,6,3,red if i else led,1)
    mark(x,-236,.3,'OVERLOAD',9)
    for j,y in enumerate((-194,-116,-38,40,118)):
        a = random.choice((-36,0,25,-15,0,8))
        disc(x,y,1,44,3,rubber,1)
        disc(x,y,12,37,22,plastic,2)
        disc(x,y,22,31,6,caps[j],1.6)
        for k in range(16):
            t = 2*pi*k/16
            disc(x+18*cos(t),y+18*sin(t),13,2.3,17,rubber,.45,8)
        for k in range(-5,6):
            t = radians(k*27)
            disc(x+27*sin(t),y-27*cos(t),.24,3 if k==0 else 2,.4,ivory,n=10)
        for off in (-8,-5,5,8):
            solid(x+off*cos(radians(a)),y-off*sin(radians(a)),25.2,1.1,22,.6,plastic,.25,a)
        solid(x-7*sin(radians(a)),y-7*cos(radians(a)),25.5,3,16,1,slot,.35,a)
        mark(x,y+30,.3,('GAIN','TREBLE','BASS','EFFECT','PAN')[j],10)
    if i < 6:
        solid(x,176,1,63,24,3,plastic,1)
        solid(x,176,2.6,57,19,1,glass,.4)
    else:
        mark(x,176,.4,'MONITOR',11)
        cy = 314 if i == 6 else 262
        solid(x,cy,9,36,48,16,plastic,3)
        for dy in (-19,-15,-11,-7,7,11,15,19):
            solid(x,cy+dy,17,33,2.7,3,plastic,1)
        solid(x,cy,17,35,3,1,ivory,.35)
    if i == 5:
        solid(x,278,1,58,91,5,rubber,2)
        solid(x,278,4,52,85,7,plastic,3)
        solid(x,278,8,43,76,3,slot,1)
        mark(x,217,.4,'ON',14)
        mark(x,339,.4,'OFF',14)
        continue
    solid(x,279,.3,19,139,.5,rubber)
    solid(x,279,.7,10,132,.6,slot)
    for k in range(21):
        y = 230+97*k/20
        for sign in (-1,1):
            solid(x+sign*18,y,.38,12 if k%2==0 else 6,1.35,.55,ivory)
            if k%10==0:
                mark(x+sign*31,y,.5,str(10-k//2),13,ivory,narrow)
    mark(x,358,.5,'VOLUME' if i!=4 else 'SPEED',10)
group = collection('Monitor bus')
mark(806,-266,.3,'MX-8',48)
mark(806,-237,.3,'STEREO MIXER',17,caps[4])
for y in range(-198,80,20):
    solid(805,y,4,124,14,13,plastic,2)
solid(805,-68,11,115,64,8,rubber,3)
for row in range(2):
    for i in range(10):
        solid(760+i*10,-87+26*row,16,7,9,3,led if i<4-row else red,1)
mark(805,-47,16,'-20   -10    -6    -3     0    +3',10)
for x in (779,833):
    disc(x,120,4,35,9,plastic,2)
    disc(x,120,10,24,9,steel,1,6)
    disc(x,120,15,14,3,slot)
    mark(x,150,.4,'PHONES',10)
    solid(x,279,1,11,130,2,slot)
    solid(x,300,8,34,46,16,plastic,3)
    solid(x,300,16,34,3,1,caps[0])
mark(805,358,.5,'MASTER',12)
group = collection('Tape labels')
lettering = collection('Tape lettering')
for x,label in zip((107,193,277,361,445,529),('全体音量','音楽','効果音','ボイス','文字速度','全画面')):
    a = random.uniform(-2,2)
    solid(x,385,1,80,36,1.5,paper,.55,a)
    obj = mark(x,385,2,label,24,ink,jp,a)
    group.objects.unlink(obj)
    lettering.objects.link(obj)
for x,width,a in ((83,134,1.4),(276,230,-1),(518,216,1.2)):
    solid(x,445,-79,width,34,1.7,paper,.6,a)

group = collection('Power switch')


def rocker(on):
    disc(552,217,1,10,2,plastic,1)
    disc(552,217,3,6,3,led if on else rubber,1)
    tilt = radians(-17 if on else 17)
    for dy,z,w,h,d,mat,bevel in [(0,0,38,66,14,red,3),(-16,7,4,14,1,ivory,.3),
                                  (16,7,14,14,1,ivory,.3),(16,7.6,9,9,1,red,.2)]:
        obj = solid(529,278+dy*cos(tilt)+z*sin(tilt),16+z*cos(tilt)-dy*sin(tilt),
                    w,h,d,mat,bevel,n=32 if w in (14,9) else 4)
        obj.rotation_euler.x = tilt


rocker(False)
off_group = group
group = collection('Switch depressed')
rocker(True)
on_group = group
on_group.hide_render = True
on_group.hide_viewport = True
group = collection('Fader cap')
solid(320,240,8,36,48,16,plastic,3)
for i in (-19,-15,-11,-7,7,11,15,19):
    solid(320,240+i,16,33,2.7,3,plastic,1)
solid(320,240,16,35,3,1,ivory,.35)
slider = group
slider.hide_render = slider.hide_viewport = True
installed = collection('Faders - movable assemblies')
for number, (x,y) in enumerate([(107,230),(193,264),(277,288),(361,249),(445,278)],1):
    handle = bpy.data.objects.new(f'Fader {number}', None)
    installed.objects.link(handle)
    handle.location = (x,-y,1)
    for part in slider.objects:
        copy = part.copy()
        installed.objects.link(copy)
        copy.parent = handle
        copy.location -= Vector((320,-240,0))
group = collection('Photography')
camera = place(bpy.data.cameras.new('Copy stand'),'Camera',0,0,0)
camera.data.type = 'ORTHO'
camera.data.clip_end = 5000
scene.camera = camera
for x,y,z,power,size,color in [(-115,50,980,10600000,540,(1,.86,.69)),
                                (935,148,620,3800000,510,(.79,.88,1))]:
    data = bpy.data.lights.new('Softbox','AREA')
    data.energy = power
    data.shape = 'DISK'
    data.size = size
    data.color = color
    lamp = place(data,'Softbox',x,y,z)
    lamp.rotation_euler = (Vector((395,-80,0))-lamp.location).to_track_quat('-Z','Y').to_euler()


def shot(cx,cy,width,angle):
    a = radians(angle)
    camera.location = (cx,-cy-1200*sin(a),1200*cos(a))
    camera.rotation_euler.x = a
    camera.data.ortho_scale = width


def render(name):
    scene.render.filepath = str(OUT / (name+'.png'))
    bpy.ops.render.render(write_still=True)


shot(320,240,640,9)
if '--proof' in sys.argv:
    scene.cycles.samples = 8
    render(str(ROOT/'outputs/mixer_proof'))
else:
    scene.frame_end = 3
    for frame, view in enumerate([(464,42,1090,5),(400,146,817,7),(320,240,640,9)],1):
        shot(*view)
        camera.keyframe_insert('location', frame=frame)
        camera.keyframe_insert('rotation_euler', frame=frame)
        camera.data.keyframe_insert('ortho_scale', frame=frame)
    scene.frame_set(3)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'outputs/MX8.blend'))
    lettering.hide_render = True
    installed.hide_render = True
    render('fader2')
    on_group.hide_render = False
    off_group.hide_render = True
    scene.render.use_border = scene.render.use_crop_to_border = True
    scene.render.border_min_x = 490/640
    scene.render.border_max_x = 568/640
    scene.render.border_min_y = 150/480
    scene.render.border_max_y = 275/480
    render('switch_on')
    scene.render.use_border = False
    on_group.hide_render = True
    off_group.hide_render = False
    scene.frame_set(2)
    render('fader1')
    scene.frame_set(1)
    render('fader0')
    for col in scene.collection.children:
        col.hide_render = col not in (slider,group)
    scene.render.film_transparent = True
    scene.render.resolution_x = 40
    scene.render.resolution_y = 52
    camera.animation_data_clear()
    camera.data.animation_data_clear()
    shot(320,238.7,52,9)
    render('button')

