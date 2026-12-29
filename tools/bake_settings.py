"""Blender 5: blender -b --factory-startup -P tools/bake_settings.py
Dimensions in drawing units (1001 units across the 325 mm faceplate).
"""
from math import sin, cos, radians, pi
from pathlib import Path
import random
from cycles import osl

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/bx800"
OUT.mkdir(parents=True, exist_ok=True)
random.seed(19)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
# BX-800: 325 x 236 x 76 mm including feet and knobs.
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = .325 / 1001
scene.unit_settings.length_unit = 'MILLIMETERS'
scene.render.engine = 'CYCLES'
scene.render.resolution_percentage = 100
scene.render.resolution_x = 640
scene.render.resolution_y = 480
scene.cycles.samples = 64
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 3
scene.cycles.use_adaptive_sampling = False
scene.cycles.pixel_filter_type = 'BOX'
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
        mapping.inputs[1].default_value = (.52,)*3
        link(nodes.new('ShaderNodeNewGeometry').outputs['Position'], mapping.inputs[0])
        link(mapping.outputs[0], tex.inputs[0])
        ramp = nodes.new('ShaderNodeValToRGB')
        for el, pos, mult in zip(ramp.color_ramp.elements, (.29, .71),
                                 (.37, 1.63)):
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


paint = finish('Powder coated charcoal', (.034,.036,.037), .48, .22, 1)
rubber = finish('Black rubber', (.009,.010,.011), .54)
plastic = finish('ABS', (.019,.021,.022), .32)
slot = finish('Aperture', (.002,)*3, .95)
steel = finish('Nickel', (.55,.54,.49), .23, .93)
ivory = finish('Silk screen', (.83,.80,.66), .62)
red = finish('Rocker', (.49,.018,.006), .27)
led = finish('Pilot', (1,.034,.003), .22, 0, 3)
caps = [finish(label, color, .34) for label,color in zip(
    ['Trim','High','Low','Aux','Pan'],
    [(.94,.165,.009),(.92,.61,.026),(.92,.61,.026),(.32,.58,.09),(.054,.38,.58)])]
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


# The source texture is CC0, https://polyhaven.com/a/wood_table_large
group = collection('Wood table')
wood = finish('Varnished timber', (.35,.12,.04), .55)
nodes, link = wood.node_tree.nodes, wood.node_tree.links.new
texture = nodes.new('ShaderNodeTexImage')
texture.image = bpy.data.images.load(str(ROOT/'outputs/wood_table_large_diff_2k.jpg'))
texture.image.pack()
texture.interpolation = 'Closest'
link(nodes.new('ShaderNodeTexCoord').outputs['Generated'],texture.inputs[0])
link(texture.outputs[0],nodes.get('Principled BSDF').inputs['Base Color'])
solid(530,0,-211,2020,2020,46,wood)

def cord(points, radius):
    curve = bpy.data.curves.new('Cable','CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = radius
    curve.bevel_resolution = 3
    path = curve.splines.new('BEZIER')
    path.bezier_points.add(len(points)-1)
    for point,(x,y,z) in zip(path.bezier_points,points):
        point.co = (x,-y,z)
        point.handle_left_type = point.handle_right_type = 'AUTO'
    place(curve,'Cable',0,0,0,rubber)


group = collection('BOSS BX-800')
solid(599.5,11.5,-90,996,724,168,plastic,7)
solid(599.5,11.5,-13,1001,727,26,paint,4)
for x in (140,1059):
    for y in (-302,332):
        disc(x,y,-181,51,14,rubber,3)
cord([(1009,-336,-84),(1013,-387,-84),(985,-473,-155),(789,-510,-180),
      (628,-580,-180),(592,-770,-180)],7)
# Rear panel sockets and switches.
for x in (164,217,270,323,376,429,482,535,611,666,727,781):
    obj = disc(x,-356,-65,36,10,steel,1,6)
    obj.rotation_euler.x = pi/2
    obj = disc(x,-362,-65,22,4,slot)
    obj.rotation_euler.x = pi/2
solid(1046,-356,-55,52,12,29,plastic,2)
for x in (212,296,380,464,548,632,716,795):
    solid(x,44,.21,3,660,.4,rubber)
    solid(x+2,44,.25,1,660,.5,paint)
for x,label in zip((611,666,727,781,1036),
                   ('SEND','RETURN','LEFT','RIGHT','POWER')):
    mark(x,-327,.3,label,11)
    mark(x,-339,.3,'^',14)
mark(640,-314,.3,'--- EFFECT ---',11)
mark(752,-314,.3,'--- OUTPUT ---',11)


def rotary(x,y,j,a):
    disc(x,y,1,45,3,rubber,1)
    disc(x,y,22,37,42,plastic,2)
    disc(x,y,43,32,5,caps[j],1.2)
    for k in range(16):
        t = 2*pi*k/16
        disc(x+18*cos(t),y+18*sin(t),23,2.3,32,rubber,.45,8)
    for k in range(-5,6):
        t = radians(k*27)
        disc(x+28*sin(t),y-28*cos(t),.24,3,.4,ivory,n=10)
    for off in (-9,-6,6,9):
        solid(x+off*cos(radians(a)),y-off*sin(radians(a)),45.5,1,21,.55,plastic,.2,a)
    solid(x-7*sin(radians(a)),y-7*cos(radians(a)),45.5,3,15,1,slot,.35,a)


def rail(x, label, resting=None, stripe=ivory):
    solid(x,283,.25,34,140,.5,rubber)
    solid(x,283,.6,9,136,.6,slot)
    for k in range(21):
        y = 235+100*k/20
        for sign in (-1,1):
            solid(x+sign*21,y,.38,11 if k%2==0 else 6,1.5,.55,ivory)
            if k%10==0:
                mark(x+sign*32,y,.5,str(10-k//2),13,ivory,narrow)
    mark(x,362,.5,label,11)
    if resting is not None:
        cap(x,resting,stripe)


def cap(x,y,stripe):
    solid(x,y,10,37,46,18,plastic,3)
    for dy in (-19,-14,-9,9,14,19):
        solid(x,y+dy,19,35,4,4,plastic,1.4)
    solid(x,y,19,36,3,1,stripe,.35)


for i,x in enumerate((166,250,334,418,502,586,670,754)):
    group = collection(f'Input {i+1}')
    label_x = 164 + i*53
    mark(label_x,-327,.3,'CHANNEL '+str(i+1),10,ivory,narrow)
    mark(label_x,-339,.3,'^',14)
    mark(x,-300,.3,str(i+1),39).scale.x = 1.5
    solid(x,-271,1,23,13,3,plastic,1)
    solid(x,-271,3,16,7,3,red,1)
    mark(x,-254,.3,'OVERLOAD',11)
    for j,y in enumerate((-207,-122,-37,48,133)):
        a = random.choice((30,40,45)) if j in (0,3) else random.choice((-6,0,0,0,7))
        rotary(x,y,j,a)
        mark(x,y+34,.3,('GAIN','TREBLE','BASS','EFFECT','PANPOT')[j],11)
        ends = (('LINE','MIC'),('-10','+10'),('-10','+10'),('0','10'),('L','R'))[j]
        for dx,text in zip((-25,25),ends):
            mark(x+dx,y+25,.3,text,9)
    rail(x,'VOLUME',None if i<5 else (335,287,335)[i-5])

group = collection('Stereo output')
for y in (-294,-271):
    solid(812,y,.2,24,2,.4,ivory)
for x in (801,823):
    solid(x,-282,.2,2,24,.4,ivory)
disc(812,-283,.4,18,.4,ivory)
disc(812,-283,.7,13,.4,paint)
solid(804,-288,.9,3,14,.4,ivory)
mark(883,-283,.3,'BOSS',38).scale.x = 1.22
mark(1006,-283,.3,'BX-800',38).scale.x = 1.18
mark(946,-255,.3,'8 CHANNEL STEREO MIXER',19,caps[4]).scale.x = 1.35
for y in range(-215,70,32):
    solid(946,y,7,305,27,15,plastic,2)
solid(938,-73,14,181,98,9,paint,2)
for row in range(2):
    y = -108+44*row
    mark(861,y,19,'LR'[row],13)
    for i,db in enumerate(('-20','-10','-6','-3','0','+3','+6')):
        x = 880+i*21
        solid(x,y,20,19,11,3,rubber,1)
        solid(x,y,22,15,6,3,ivory if i<5 else caps[0],1)
        mark(x,y+12,19,db,9)
mark(996,-33,19,'POWER',10)
solid(996,-11,16,17,6,4,led,1)
for x,label,j in ((855,'EFFECT',3),(940,'PHONES',0)):
    rotary(x,133,j,22)
    mark(x,165,.3,label,10)
    rail(x,'LEFT' if x==855 else 'RIGHT',335,caps[0])
disc(1022,125,4,43,9,plastic,2)
disc(1022,125,10,35,9,steel,1,6)
disc(1022,125,15,24,3,slot)
solid(1022,154,.2,1.5,22,.4,ivory)
solid(996,165,.2,53,1.5,.4,ivory)
mark(1040,362,.5,'MASTER VOLUME',11)

# Independent inline switch on the worktop. A 21 x 15 mm KCD1-style bezel.
group = collection('Inline rocker housing')
housing = group
cord([(48,191,-152),(32,83,-173),(55,-33,-172),(9,-121,-177),(-220,-89,-174)],6)
cord([(48,297,-158),(52,385,-173),(26,459,-175),(-200,570,-176)],6)
solid(48,245,-154,81,121,68,plastic,13)
for y in (184,306):
    solid(48,y,-155,21,28,21,rubber,5)
solid(48,245,-119,48,66,8,rubber,3)
solid(48,245,-115,42,61,5,slot,2)
for y in (200,290):
    disc(48,y,-120,9,3,steel,1)
    for a in (20,110):
        solid(48,y,-118,7,1.7,.6,slot,angle=a)


def rocker(on):
    tilt = radians(-18 if on else 18)
    face = finish('Illuminated rocker',(.8,.046,.007),.26,0,1.6) if on else red
    for dy,z,w,h,d,mat,r in [(0,0,36,54,14,face,3),(-13,7,3,12,1,ivory,.3),
                             (13,7,13,13,1,ivory,.3),(13,7.6,8,8,1,face,.2)]:
        obj = solid(48,245+dy*cos(tilt)+z*sin(tilt),-107+z*cos(tilt)-dy*sin(tilt),
                    w,h,d,mat,r,n=32 if w in (13,8) else 4)
        obj.rotation_euler.x = tilt


group = collection('Switch OFF')
rocker(False)
off_group = group
group = collection('Switch ON')
rocker(True)
on_group = group
on_group.hide_render = on_group.hide_viewport = True
# Leave the switch visible past the left edge of the raised chassis in every shot.
for assembly in (housing, off_group, on_group):
    for part in assembly.objects:
        part.location.x -= 36
group = collection('Fader cap')
cap(320,240,ivory)
slider = group
slider.hide_render = slider.hide_viewport = True
installed = collection('Faders - movable assemblies')
for number,x in enumerate((166,250,334,418,502),1):
    handle = bpy.data.objects.new(f'Fader {number}', None)
    installed.objects.link(handle)
    handle.location = (x,-(235 if number<5 else 285),0)
    for part in slider.objects:
        copy = part.copy()
        installed.objects.link(copy)
        copy.parent = handle
        copy.location -= Vector((320,-240,0))

def fixed_pixel_camera(camera):
    # All paths through a given pixel use one primary ray. Secondary rays
    # still sample area lights and glossy reflections independently.
    cam = camera.data
    cam.type='CUSTOM'
    cam.custom_mode='INTERNAL'
    shader = bpy.data.texts.new('PointSample.osl')
    shader.write("""
    shader fixed_pixel(float span = 640.0, float w = 640.0, float h = 480.0,
                       output point position = 0.0,
                       output vector direction = 0.0,
                       output color throughput = 1.0)
    {
      point p = camera_shader_raster_position();
      float step_size = span / w;
      float x = (floor(p.x * w) + 0.5 - 0.5*w)*step_size;
      float y = (floor(p.y * h) + 0.5 - 0.5*h)*step_size;
      direction = normalize(vector(x,y,1200.0));
    }
    """)
    cam.custom_shader = shader
    if not osl.update_custom_camera_shader(cam, print):
        raise RuntimeError("Cannot compile the pixel camera")


# The VALUESTAR desk imports the physical model without the copy stand.
if __name__ == "__main__":
    group = collection('Photography')
    camera = place(bpy.data.cameras.new('Copy stand'),'Camera',0,0,0)
    fixed_pixel_camera(camera)
    cam = camera.data
    camera.data.clip_end = 5000
    scene.camera = camera
    # Cool room light plus a small, near-camera flash. Keep the colour grade
    # common to all dialogue photos; the lighting is part of the original shot.
    for x,y,z,power,size,color in [(-85,-160,1020,5400000,470,(1,.91,.79)),
                                    (1020,113,720,2900000,500,(.68,.86,1)),
                                    (299,386,800,7000000,64,(.84,.95,1))]:
        data = bpy.data.lights.new('Softbox','AREA')
        data.energy = power
        data.shape = 'DISK'
        data.size = size
        data.color = color
        lamp = place(data,'Softbox',x,y,z)
        lamp.rotation_euler = (Vector((465,-40,0))-lamp.location).to_track_quat('-Z','Y').to_euler()


    def shot(cx,cy,width,angle):
        a = radians(angle)
        camera.location = (cx,-cy-1200*sin(a),1200*cos(a))
        camera.rotation_euler.x = a
        cam.cycles_custom["span"] = float(width)
        cam.cycles_custom["w"] = float(scene.render.resolution_x)
        cam.cycles_custom["h"] = float(scene.render.resolution_y)


    def render(name):
        scene.render.filepath = str(OUT / (name+'.png'))
        bpy.ops.render.render(write_still=True)


    # The last shot ends at the seam between channels 5 and 6.
    views = [(553,33,1230,10), (488,95,1025,11), (428,151,865,12),
             (348,207,700,13), (269,260,552,14)]
    scene.frame_end = len(views)
    for frame, view in enumerate(views,1):
        shot(*view)
        camera.keyframe_insert('location', frame=frame)
        camera.keyframe_insert('rotation_euler', frame=frame)
        cam.keyframe_insert('cycles_custom["span"]', frame=frame)
    scene.frame_set(scene.frame_end)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'BX-800.blend'))
    installed.hide_render = True
    for index in range(len(views)):
        scene.frame_set(index+1)
        off_group.hide_render, on_group.hide_render = False,True
        render(f'fader{index}')
        off_group.hide_render, on_group.hide_render = True,False
        render(f'on{index}')
    for col in scene.collection.children:
        col.hide_render = col not in (installed,group)
    for part in installed.objects:
        if part.type == 'EMPTY':
            part.location.y = -285
    scene.render.film_transparent = True
    for index in range(len(views)):
        scene.frame_set(index+1)
        render(f'caps{index}')
