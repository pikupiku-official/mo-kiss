"""Blender 5.0, run in background. See docs/携帯ポーズ画面_静止画撮影.md."""
import argparse
import json
from math import radians
from pathlib import Path
import sys
import bpy
from cycles import osl
from mathutils import Euler, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from grip import make_hand, GRIP

out = HERE.parents[1]/'outputs/f501i-study'
parser = argparse.ArgumentParser()
parser.add_argument('--samples',type=int,default=64)
parser.add_argument('--scale',type=int,default=1)
parser.add_argument('--view',default='hero')
parser.add_argument('--test',action='store_true')
parser.add_argument('--save',action='store_true')
parser.add_argument('--check',action='store_true')
parser.add_argument('--reach',action='store_true',help='Test reach to the left key without pressing it')
parser.add_argument('--optical',action='store_true',help='Compare conventional box-filtered sampling')
parser.add_argument('--button',help='Shoot a frame of the interactive LCD study')
parser.add_argument('--body-only',action='store_true',help='Render the bare phone for the photographic hand layers')
args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system='METRIC'
sc.unit_settings.scale_length=.001
sc.unit_settings.length_unit='MILLIMETERS'
sc.render.engine='CYCLES'
sc.cycles.samples=args.samples
sc.cycles.use_denoising=False
sc.cycles.max_bounces=4
sc.cycles.use_adaptive_sampling=False
sc.cycles.pixel_filter_type='BOX'
sc.render.resolution_percentage=100
sc.render.film_transparent=True
sc.render.image_settings.file_format='PNG'
sc.render.image_settings.color_mode='RGBA'
prefs=bpy.context.preferences.addons['cycles'].preferences
if any(d.type=='OPTIX' for d in prefs.get_devices_for_type('OPTIX')):
    prefs.compute_device_type='OPTIX'
    sc.cycles.device='GPU'
    for device in prefs.devices:
        device.use=device.type=='OPTIX'
sc.world=bpy.data.worlds.new('Available light')
sc.world.color=(.36,.405,.465)
sc.view_settings.view_transform='AgX'
sc.view_settings.look='AgX - Medium High Contrast'

def collection(name):
    c=bpy.data.collections.new(name)
    sc.collection.children.link(c)
    return c

def mount(data, name, parent, pos):
    obj=bpy.data.objects.new(name,data)
    parent.objects.link(obj)
    obj.location=pos
    return obj

hand=collection('01   Grip')
body=collection('02   F501i')
studio=collection('03   Photography')
pose=GRIP.copy()
if args.reach:
    pose[0]=[(40,-54,-13),(29,-34,5),(5,-14,14),(-15,-2,4)]
refs=out/'refs'
pressed=None
if args.button:
    from button_poses import place_thumb
    out=out/'lcd'
    out.mkdir(exist_ok=True)
    pressed,label=place_thumb(pose,args.button)
if args.body_only:
    if not args.button:
        parser.error('--body-only requires --button')
    out=out/'photo'/'body'
    out.mkdir(exist_ok=True,parents=True)
skin=make_hand(refs,hand,pose,slim=bool(args.button))
if args.test:
    bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,-9.5))
    dummy=bpy.context.object
    dummy.dimensions=(43,135,19)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    mod=dummy.modifiers.new('Round','BEVEL')
    mod.width=3
    mod.segments=6
    mat=bpy.data.materials.new('Mockup')
    mat.diffuse_color=(.045,.046,.05,1)
    dummy.data.materials.append(mat)
    corners=[]
else:
    from handset import model
    corners=model(body,pressed)
    from contact import seat
    if pressed:
        seat(skin,body,*pressed,pressed=True)
    else:
        seat(skin,body,-10.65 if args.reach else 10.65)
    if args.check:
        from contact import check
        report=check(skin,body,label if args.button else ('Switch ◀' if args.reach else 'Switch ▶'))
        print(report)
        report_file=args.button+'-contact.json' if args.button else ('reach-contact.json' if args.reach else 'contact.json')
        (out/report_file).write_text(json.dumps(report,indent=2))
        if (report['overlap_pairs'] or report['self_intersections'] or ((not args.button or pressed) and report['thumb_to_key_mm']>.25)
                or report['other_fingers_key_clearance_capped_at_3mm']<.25):
            raise RuntimeError('Check the grip before rendering. See contact report.')

cam=bpy.data.cameras.new('Fixed pixel centre')
camera=mount(cam,'Viewfinder',studio,(0,0,0))
sc.camera=camera
cam.clip_end=5000
cam.type='CUSTOM'
cam.custom_mode='INTERNAL'
shader=bpy.data.texts.new('Viewfinder.osl')
shader.write("""
shader pixel(float span=192.0, float w=640.0, float h=480.0, float range_mm=360.0,
             output point position=0.0, output vector direction=0.0,
             output color throughput=1.0) {
    point p = camera_shader_raster_position();
    float x = (floor(p.x*w)+0.5-0.5*w)*span/w;
    float y = (floor(p.y*h)+0.5-0.5*h)*span/w;
    direction = normalize(vector(x,y,range_mm));
}
""")
cam.custom_shader=shader
if not osl.update_custom_camera_shader(cam,print):
    raise RuntimeError('Cannot compile OSL pixel camera')
if args.optical:
    cam.type='PERSP'
    cam.sensor_width=36

for name,pos,energy,size,color in [
        ('Window',(-245,215,280),850000,209,(1,.88,.77)),
        ('Rim',(218,52,38),445000,149,(.68,.8,1)),
        ('Strip',(-167,-46,45),103000,65,(.78,.91,1)),
        ('Bounce',(-10,-94,288),66000,73,(.79,.89,1)),
        ('Skylight',(98,85,-165),200000,154,(.87,.92,1)),
        ('Flash',(-62,-12,345),435000,43,(.92,.95,1))]:
    if args.button and name=='Flash':
        pos=(-127,18,335)
    lamp=bpy.data.lights.new(name,'AREA')
    lamp.energy=energy
    lamp.shape='DISK'
    lamp.size=size
    lamp.color=color
    light=mount(lamp,name,studio,pos)
    light.rotation_euler=(-light.location).to_track_quat('-Z','Y').to_euler()

# width, distance, target (mm), apparent handset rotations (degrees)
views={
    # Yaw stays negative so the thumb and the right edge face the viewer.
    'rise1': (270,978,(11.41,199.78,20.63),(-13,-66,36)),
    'rise2': (250,905,(-4.99,110.84,20.32),(-11,-56,31)),
    'rise3': (225,814,(-10.35,49.24,-3.45),(-8,-34,18)),
    'rise4': (207,749,(1,5,0),(-2,-1,0)),
    'lcd': (210,760,(-1.84,7.99,.22),(-3,-3,1.4)),
    'hero': (185.8,236,(-2,23.4,0),(28,1.5,5)),
    'full': (192,300,(-3,21,0),(27,5,5)),
    'turn': (192,325,(-3,20,0),(25,8,1)),
    'tilt': (187,278,(-2,23,0),(30,6,-8)),
    'near': (176,244,(-3,26,0),(26,6,6)),
    'wide': (173,230,(-1,25,0),(30,5,4)),
    'upright': (183,245,(-2,21,0),(20,4,3)),
    'low': (177,228,(-1,23,0),(32,4,-4)),
    'fit': (180,235,(-2,25,0),(31,5,5)),
    'still': (181,232,(-2,24,0),(28,1,5)),
    'cut': (174,220,(-2,26,0),(25,1,5)),
    'rest': (184,247,(-3,23,0),(27,8,-4)),
    'detail': (178,238,(-3,25,0),(26,-3,6)),
    'straight': (213,600,(3,9,0),(2,0,3)),
    'close': (189,315,(-4,21,0),(29,5,7)),
    'angle': (192,310,(-3,18,0),(24,8,-6)),
    'normal': (202,340,(-2,16,0),(15,-6,5)),
    'grip': (160,370,(17,-34,-8),(3,0,1)),
    'side': (193,385,(8,-33,-7),(6,51,-6)),
    'thumb': (194,385,(10,-28,-9),(4,-55,0)),
    'front': (225,2000,(0,8,0),(0,0,0)),
    'back': (220,450,(0,-24,-4),(5,170,0)),
    'device': (228,530,(0,7,-8),(-8,31,0)),
}
for name in args.view.split(','):
    width, distance, center, angles = views[name]
    hand.hide_render=args.body_only or name in ('front','device')
    rot=Euler([radians(a) for a in angles],'XYZ').to_matrix()
    camera.rotation_euler=rot.transposed().to_euler()
    camera.location=Vector(center)+rot.transposed() @ Vector((0,0,distance))
    W=sc.render.resolution_x=640*args.scale
    H=sc.render.resolution_y=480*args.scale
    cam.cycles_custom['span']=float(width)
    cam.cycles_custom['range_mm']=float(distance)
    cam.cycles_custom['w']=float(W)
    cam.cycles_custom['h']=float(H)
    if args.optical:
        cam.lens=36*distance/width
    def project(point):
        x,y,z=rot @ (Vector(point)-camera.location)
        k=distance*W/(-z*width)
        return [round(W/2+x*k,4),round(H/2-y*k,4)]
    stem=('test-' if args.test else '')+('reach-' if args.reach else '')+name+('' if args.scale==1 else '-%dx'%args.scale)
    if args.optical:
        stem+='-optical'
    if args.button:
        stem=args.button if name=='lcd' else name
    if corners:
        (out/(stem+'.json')).write_text(json.dumps(dict(width=W,height=H,lcd=list(map(project,corners))),indent=2))
    sc.render.filepath=str(out/(stem+'.png'))
    if args.save and stem in ('hero-optical','idle'):
        bpy.context.preferences.filepaths.save_version=0
        for area in bpy.context.screen.areas:
            if area.type=='VIEW_3D':
                area.spaces.active.region_3d.view_perspective='CAMERA'
                area.spaces.active.overlay.show_overlays=False
                area.spaces.active.shading.color_type='MATERIAL'
        sc.render.filepath='//retake.png'
        bpy.ops.wm.save_as_mainfile(filepath=str(out/'F501i-study.blend'))
        sc.render.filepath=str(out/(stem+'.png'))
    bpy.ops.render.render(write_still=True)
