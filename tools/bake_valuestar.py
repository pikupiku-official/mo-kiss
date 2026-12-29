"""Blender 5.0.1 -b --factory-startup -P tools/bake_valuestar.py [-- pc_fd crt ...]
Millimetres. Origin at the middle of the computer's front edge on the desk.
See docs/おもいで君の撮影.md for the reference views and inferred dimensions.
"""
import os
import sys
from math import cos, pi, radians, sin
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import bake_settings as bx

OUT = ROOT / 'outputs/valuestar'
OUT.mkdir(parents=True, exist_ok=True)
scene = bx.scene
scene.unit_settings.scale_length = .001
scene.cycles.samples = int(os.getenv('V166_SAMPLES', '64'))
scene.world.color = (.025, .024, .03)
scene.view_settings.exposure = .42
scene.render.image_settings.color_mode = 'RGB'
scene.render.use_persistent_data = True

# Reuse the studio materials and lights, with a clear worktop for the computer.
for col in list(scene.collection.children):
    bpy.data.collections.remove(col)
stand = bx.collection('Desk')
bx.group = stand
finish = bx.finish
abs_shell = finish('Warm grey ABS', (.64,.552,.397), .42)
key = finish('PBT key tops', (.72,.64,.455), .49)
shade = finish('Putty', (.395,.36,.28), .47)
dark = finish('Inside the slot', (.009,.008,.006), .64)
graphite = finish('Drive carriage', (.078,.069,.054), .53)
ink = finish('Screen printing', (.095,.088,.078), .52)
silver = finish('Foil', (.66,.69,.73), .29,.62)
blue = finish('Smoked blue badge', (.066,.079,.146), .27,.21)
live = finish('Green LED', (.23,.89,.055), .23,0,0,2.6)
amber = finish('Amber light pipe', (.98,.31,.015), .21,0,0,4)
blank = finish('Unlit light pipe', (.068,.047,.038), .27)
lens = finish('Anti-glare coating', (.013,.018,.019), .285,.12)
phosphor = lens.node_tree.nodes.get('Principled BSDF')
phosphor.inputs['Emission Color'].default_value = (.61,.84,1,1)
emission = phosphor.inputs['Emission Strength']
for mat in (abs_shell,key,shade):
    tree = mat.node_tree
    tex = tree.nodes.new('ShaderNodeTexNoise')
    tex.inputs['Scale'].default_value = 3.2
    tree.links.new(tree.nodes.new('ShaderNodeNewGeometry').outputs['Position'], tex.inputs[0])
    bump = tree.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = .27
    bump.inputs['Distance'].default_value = .075
    tree.links.new(tex.outputs[0], bump.inputs['Height'])
    tree.links.new(bump.outputs[0], tree.nodes.get('Principled BSDF').inputs['Normal'])


def box(x,y,z,w,d,h,mat=abs_shell,r=0,n=4):
    return bx.solid(x,-y,z,w,d,h,mat,r,n=n)


def circle(x,y,z,d,depth,mat,edge=0,front=True):
    obj = box(x,y,z,d,d,depth,mat,edge,n=48)
    if front:
        obj.rotation_euler.x = pi/2
    return obj


def print_at(x,y,z,label,size,mat=ink,font=bx.bold,front=True,stretch=1):
    obj = bx.mark(x,-y,z,label,size,mat,font)
    if front:
        obj.rotation_euler.x = pi/2
    obj.scale.x = stretch
    return obj


def cable(points,rad=2,mat=shade):
    curve = bpy.data.curves.new('Lead','CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = rad
    curve.bevel_resolution = 3
    spline = curve.splines.new('BEZIER')
    spline.bezier_points.add(len(points)-1)
    for p,xyz in zip(spline.bezier_points,points):
        p.co = xyz
        p.handle_left_type = p.handle_right_type = 'AUTO'
    return bx.place(curve,'Lead',0,0,0,mat)


def mesh(name,verts,faces,mat,edge=0):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts,[],faces)
    data.update()
    part = bx.place(data,name,0,0,0,mat)
    if edge:
        mod = part.modifiers.new('Mould fillet','BEVEL')
        mod.width,mod.segments,mod.harden_normals = edge,3,True
    return part


def extrusion(name,xz,near,far,mat,edge=0):
    n = len(xz)
    return mesh(name,[(x,y,z) for y in (near,far) for x,z in xz],
                [tuple(range(n)),tuple(reversed(range(n,2*n)))] +
                [(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)],mat,edge)


def carve(part,cutter):
    mod = part.modifiers.new('Recess','BOOLEAN')
    mod.operation = 'DIFFERENCE'
    mod.object = cutter
    part.modifiers.move(len(part.modifiers)-1,0)
    cutter.hide_render = True
    cutter.hide_set(True)


def rounded(w,h,r,x,z):
    return [(x+sx*(w/2-r)+r*cos(a*pi/16),z+sz*(h/2-r)+r*sin(a*pi/16))
            for i,(sx,sz) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1)))
            for a in range(i*8,i*8+9)]


def shell(name,rings,mat,close=False):
    n = len(rings[0])
    faces = []
    for j in range(len(rings)-1):
        for i in range(n):
            a,b = j*n+i,j*n+(i+1)%n
            faces.append((a,b,b+n,a+n))
    if close:
        faces.extend([tuple(reversed(range(n))),tuple(range(len(rings)*n-n,len(rings)*n))])
    shape = mesh(name,[point for ring in rings for point in ring],faces,mat)
    for face in shape.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    return shape


def ring(w,h,r,y,z):
    return [(x,y,t) for x,t in rounded(w,h,r,0,z)]


box(0,65,-19,1750,1090,38,bx.wood,5)
box(0,550,450,2500,24,1100,finish('Wallpaper',(.195,.158,.103),.85,0,1))
box(0,526,28,2500,20,56,bx.wood,3)
bx.group = bx.collection('PC-9821V166 S5 D2')
for x in (-158,158):
    for y in (36,351):
        circle(x,y,3,24,6,graphite,1,False)
box(0,205,79,379,370,142,abs_shell,3)
box(0,17,82,373,17,125,graphite,1)
for side in (-1,1):
    for k in range(36):
        box(side*189.55,182+4*k,111,.3,2,53,ink)
# Sculpted left fascia, a sweeping lower lip running under the badge.
wave = [(-190+214*i/36,34+34*(1-(1-i/36)**2.5)) for i in range(37)]
extrusion('Lower fascia',[(-190,33),(24,33)]+list(reversed(wave)),3.2,22,abs_shell,.8)
fascia = extrusion('Swept cover',wave+[(24,150),(-190,150)],0,22,abs_shell,1.1)
def crown(half_width, bottom, top, rise):
    return [(-1.5-half_width,bottom),(-1.5+half_width,bottom)] + [
        (-1.5+half_width*i/16,top+rise*(1-(i/16)**2)) for i in range(16,-17,-1)]


carve(fascia,extrusion('Badge pocket',crown(21.4,107.5,147.2,2.5),-6,8,dark))
extrusion('Shadow under the badge',crown(21.35,107.55,147.1,2.5),6.5,8,graphite)
extrusion('Curved badge',crown(20.5,111.9,145.2,2.5),-2.9,6.7,blue,.62)
ridge = finish('Badge top catchlight', (.155,.19,.29),.27,.38)
mesh('Crowned lip',[(x,y,z+dz) for y,dz in ((-2.97,-.38),(-1.42,.3))
                    for x,z in crown(20.2,0,145.2,2.5)[2:]],
     [(i,i+1,i+34,i+33) for i in range(32)],ridge)
slab = bpy.data.fonts.load('C:/Windows/Fonts/ROCKEB.TTF')
badge = print_at(-1.5,-3,135,'VALUESTAR',6.8,silver,slab)
bpy.context.view_layer.update()
badge.scale.x = 36.4/badge.dimensions.x
badge.scale.y = 4.45/badge.dimensions.y
print_at(-1.5,-3,129.3,'PC-9821 V166',4.6,silver,bpy.data.fonts.load('C:/Windows/Fonts/georgiab.ttf'))
# 1992 corporate mark. Sample the tapered diagonal, returned E and oval C
# independently of installed fonts. Coordinates measured on the 302 x 82 master.
def nec(x,y,z,width,front=True,material=ink):
    n = [(1,3.46),(25,3.46),(30,4.5),(35,7),(40,11.45),(82.44,58.42),
         (82.44,3.46),(96.83,3.46),(96.83,78.45),(71.6,78.45),(65,77.5),
         (61,75.5),(57.6,72.3),(15.32,25.27),(15.32,78.45),(1,78.45)]
    e = [(109.55,3.46),(198,3.46),(198,14.13),(140.8,14.13),(140.8,33.22),
         (193,33.22),(193,43.65),(140.8,43.65),(141,56.8),(142,62),(144,65),
         (148,66.7),(153.5,67.3),(199.2,67.3),(199.2,78.5),(163,79.2),(133,78.8),
         (124,77.6),(117,74.8),(112.6,70.2),(110.4,64.6),(109.55,59)]
    c = [(300,2.87),(300,13.57),(287,11.7),(275,11.1),(263,11.6),(253,13.6),
         (247,16.8),(243.1,21),(239.7,26.4),(237.6,33.2),(237.1,40),(237.9,49),
         (240.6,56.3),(245.7,62.5),(252.2,66.2),(261.2,68.6),(273,69.4),
         (285,68.8),(301,66.7),(301,79),(284,80.6),(267,81),(249,80.1),
         (235,78),(226.2,75.2),(219.4,72.3),(212.7,67),(208.4,60.8),(205.7,53.5),
         (204.3,41),(205.3,30.7),(207.8,22.6),(212,15.6),(218,10.6),(226,6.7),
         (239,3.5),(251,1.8),(267,1),(283,1.4)]
    for path in (n,e,c):
        outline = [((u-151)*width/300,(41-v)*width/300) for u,v in reversed(path)]
        part = extrusion('NEC',outline,-.035,.035,material)
        part.location = (x,y,z)
        if not front:
            part.rotation_euler.x = -pi/2


nec(-1.5,-.12,90,18.5)
box(-172,-.2,129,18,.5,24,silver,.2)
circle(-172,-.54,131,15,.35,blue)
circle(-172,-.8,131,13,.3,silver)
for s,z,size in [('intel',133,4.8),('inside',129,3.7),('pentium',121,3.9)]:
    print_at(-172,-1.1,z,s,size,blue)
for z,m in ((74,blank),(60,live)):
    circle(-173,0,z,3.6,.8,shade,.3)
    circle(-173,-.5,z,2.5,.7,m,.25)
    print_at(-165,-.15,z,'O' if z==60 else 'D',4.5,shade)
# The FDD is behind a single moulded panel with two intersecting finger wells.
plate = extrusion('Floppy face',[(24.6,69),(190,74),(190,150),(24.6,150)],0,22,abs_shell,.8)
slot = [(49,131),(57,129),(150,129),(159,132),(159,138),
        (148,139.5),(125,140.2),(84,140.2),(59,139.5),(49,138)]
carve(plate,extrusion('Mouth',slot,-2,15,dark))
carve(plate,extrusion('Thumb clearance',[(64,121),(75,119),(92,118.5),(120,119),
        (143,122),(143,134),(64,134)],-2,5.2,dark))
box(104,13.6,134.8,111,4,11,dark)
door = extrusion('Spring flap',[(54,133),(74,133),(86,131.7),(122,131.7),
        (134,133),(154,133),(154,141),(54,141)],6.3,7.8,abs_shell,.45)
circle(75,5.18,125.4,3.7,.7,graphite,.2)
bulb = circle(75,4.8,125.4,2.75,.55,blank,.21)
bulb.material_slots[0].link = 'OBJECT'
bulb.material_slots[0].material = blank
box(133,4.95,126.7,18,.8,8.4,dark,.3)
eject = box(133,3.2,126.6,15.7,6,6.2,key,.65)
box(105,10,32,163,22,5,abs_shell,.8)
box(183,11,52,14,22,46,abs_shell,1)
box(100,6,52,150,6,40,shade,.65)
box(100,2.8,52,136,1,38,graphite,.4)
box(100,1.8,60,134,2.2,20,abs_shell,.6)
box(100,2,41.5,134,2,14.5,abs_shell,.5)
print_at(155,.6,60,'COMPACT',2.3,shade)
print_at(155,.6,56,'disc',5.8,shade,stretch=1.6)
circle(43,.75,41,3.8,2,dark,.28)
box(59,1,40,11,1,3,graphite)
for x in range(55,64):
    box(x,.45,40,.4,.6,2,ink)
box(74,.8,41,2.5,1,2.2,blank)
circle(140,.8,46,1.6,1,dark)
box(154,.9,41,18,1,6,ink)
box(154,.1,41,16,2,4.5,key,.6)
box(0,14,17,370,22,25,shade,1)
for i in range(8):
    for x,w in [(-153,65),(-97,6),(35,230),(178,13)]:
        box(x,2,6+3.15*i,w,5,1.65,abs_shell,.55)
for x in [-110,-83,164]:
    circle(x,2,18,22,4,abs_shell,1.6)
    circle(x,-.15,18,17,1,shade,.4)
circle(-110,-.8,19,7,1,graphite)
circle(-110,-1.3,19,4.6,1,dark)
box(-83,-.75,18,14,.65,4,dark)
circle(-83,0,18,12,2.3,abs_shell,.45,False)
circle(164,-1,18,15,4,key,1.3)
print_at(178,-.65,12,'O',4,ink)

bx.group = bx.collection('15 inch CRT and swivel')
for z,d,h,m in [(153,262,6,shade),(159,264,10,abs_shell),(164,211,6,graphite),
                (171,218,12,abs_shell),(182,184,24,abs_shell)]:
    circle(0,160,z,d,h,m,3,False)
shell('Tapered CRT cabinet',[ring(w,h,r,y,z) for w,h,r,y,z in [
    (360,317,17,35,369),(365,322,18,42,369),(364,319,19,67,369),
    (353,312,23,85,370),(279,246,35,234,377),(270,236,30,255,377),
    (267,230,19,378,377),(256,220,17,390,377)]],abs_shell,True)
for k in range(34):
    box(0,263+3.35*k,492.5-k*.022,211,1.6,1.6,ink,.32)
    for side in (-1,1):
        box(side*(135.25-k*.043),263+3.35*k,381,1.4,1.6,157,ink,.22)
# Continuously rounded return into the non-glare surface.
shell('Bezel',[ring(w,h,r,y,z) for w,h,r,y,z in [
    (363,325,14,47,371),(372,336,13,40,371),(372,336,12,-20,371),
    (371,335,12,-26,371),(368,332,11,-29,371),(362,326,9,-30,371),
    (314,239,11,-30,390),(309,234,10,-29,390),(299,225,11,-21,390),
    (297,223,11,-17,390)]],abs_shell)
shell('Glass gasket',[ring(297,223,11,-17,390),ring(292,218,9,-16,390)],graphite)
shell('Faceplate',[ring(298,224,11,-15.8,390),ring(259,193,10,-17,390),
                   ring(150,110,12,-18.5,390),ring(1,1,.2,-19,390)],lens,True)
nec(0,-30.1,263,18.5)
box(0,-30.1,244,365,.52,1.4,shade,.21)
box(0,-30.4,242.9,364,.8,1,key,.25)
for i in range(41):
    x = -101+i*5.1
    box(x,-30.4,222,2,.65,24,shade,.28)
    box(x+1,-30.8,222,.8,.73,23,abs_shell,.32)
for i,label in enumerate(('SELECT','−','+','RESET')):
    x = -50+31*i
    box(x,-31.1,221,26,2.6,14,shade,.6)
    box(x,-32.7,221,23,3.1,11,abs_shell,1.3)
    print_at(x,-34.4,221,label,3.9)
box(133,-30.6,222,23,1.5,22,graphite,.7)
power = box(133,-32.55,222,21,5.4,20,abs_shell,1.2)
circle(113,-30.45,222,4,1.5,ink,.25)
pilot = circle(113,-31,222,3,1.2,live,.35)
pilot.material_slots[0].link = 'OBJECT'
pilot.material_slots[0].material = live
circle(133,-35.45,222,8,.6,shade)
circle(133,-35.85,222,6.5,.35,abs_shell)
box(133,-36.15,225,1.2,.5,5,ink)

# Outboard speakers. Slats stand proud of the dark cloth and circular cone.
for side in (-1,1):
    bx.group = bx.collection('Powered speaker' if side==1 else 'Left speaker')
    x = side*253
    box(x,89,108,94,145,216,abs_shell,7)
    box(x,16,116,90,9,196,shade,3)
    circle(x,11,139,76,5,graphite,2)
    circle(x,8,139,35,4,ink,1)
    for i in range(25):
        box(x,7,63+6*i,87,9,3.55,abs_shell,1.2)
    nec(x,11.4,41,13)
    if side==1:
        for dx in (-20,8):
            circle(x+dx,10,23,14,12,shade,1)
            box(x+dx,3.6,27,1,1,4,ink)
        circle(x+29,11,23,3,2,live)
    cable([(x,145,12),(x+side*26,196,3),(x+side*40,339,3),(x*.47,426,5)])
# See docs/おもいで君の撮影.md for the package list, photographs and scale.
def rod(name, start, end, diameter, material, bevel=0):
    a, b = Vector(start), Vector(end)
    obj = circle(*((a+b)/2),diameter,(b-a).length,material,bevel,False)
    obj.name = name
    obj.rotation_euler = (b-a).to_track_quat('Z','Y').to_euler()
    return obj


def profile(name, sections, mat):
    """Horizontal rounded cross-sections (x, y, z, width, depth, radius)."""
    return shell(name,[[(a,b,z) for a,b in rounded(w,d,r,x,y)]
                       for x,y,z,w,d,r in sections],mat,True)


# The catalogue shows a straight detachable microphone, pivoting in a
# separate cradle at the back of a low, broad stand. The cable exits the tail.
bx.group = bx.collection('VALUESTAR microphone, holder and stand')
profile('Weighted foot',[(368,-32,0,116,82,38),(368,-32,3,121,86,41),
                         (368,-32,8,118,84,40),(370,-29,14,94,68,33),
                         (376,-25,21,66,54,26),(382,-15,26,31,28,13)],abs_shell)
pivot = Vector((390,-17,36))
tip = Vector((232,-91,263))
axis = (tip-pivot).normalized()
for side in (-1,1):
    x = pivot.x+side*9
    extrusion('Holder cheek',[(x-2,19),(x+2,19),(x+2,37),(x-2,37)],-27,-7,shade,1)
rod('Tilt pin',(376,-17,36),(404,-17,36),11,shade,.9)
rod('Tilt pivot screw',(376,-17,36),(378,-17,36),7,silver,.6)
rod('Adjustable clip',pivot-axis*6,pivot+axis*32,15,abs_shell,1.2)
rod('Clip liner',pivot+axis*31,pivot+axis*34,12,graphite,.4)
rod('Stem',pivot-axis*19,tip-axis*33,8.8,key,.4)
rod('Boot',pivot-axis*25,pivot-axis*16,7,shade,.8)
rod('Capsule neck',tip-axis*34,tip-axis*22,12,shade,.6)
rod('Capsule',tip-axis*25,tip,17,abs_shell,1.4)
rod('End grille',tip-axis*.15,tip+axis*1.1,13,graphite,.5)
for i in range(5):
    p = tip-axis*(4+i*2.7)
    rod('Acoustic slot',p,p+axis*1.25,17.15,ink,.08)
cable([tuple(pivot-axis*25),(417,1,12),(412,35,2.2),(406,53,1.5),
       (386,112,1.5),(350,196,1.5),(212,402,1.5),(166,423,5)],1.35)

# The late NEC 98 layout is unlike a contemporary JIS keyboard. The stepped
# case, recessed key groups and LED legends are scaled from the CMP-6D0Y7.
bx.group = bx.collection('98 keyboard - CMP-6D0Y7 reference')
jp = bpy.data.fonts.load('C:/Windows/Fonts/msgothic.ttc')
ivory = finish('Light grey alphanumerics',(.80,.755,.592),.52)
modifier = finish('Dark grey functions',(.43,.40,.33),.5)
legend = finish('Charcoal pad print',(.041,.035,.026),.62)
for x in (-186,186):
    for y in (-255,-113):
        circle(x,y,1.6,11,3.2,graphite,.5,False)
profile('Keyboard tray',[(0,-184,2,428,173,6),(0,-184,4,435,180,5),
                          (0,-184,9,438,182,4)],shade)
# Slope rises toward the back. Countersink the two banks below the top skin.
def deck(y):
    return 12.5+(y+275.5)*.062

tray = box(0,-184,15,439,183,12,abs_shell,1.9)
tray.data = tray.data.copy()
for v in tray.data.vertices:
    if v.co.z>0:
        v.co.z = deck(v.co.y-184)-15
    else:
        v.co.z = -5.6
for x,y,w,d in [(-184.5,-137,48,21.5),(-96.5,-137,123,21.5),
                (29.5,-137,123,21.5),(154,-137,120,21.5),
                (-40.25,-197,341.5,80),(-30.75,-246,322.5,22),(174.5,-207,80,100)]:
    carve(tray,box(x,y,24,w,d,29,dark,1))
    box(x,y,10.3,w-.8,d-.8,1.6,dark,.5)
for x in (-187,92):
    box(x,-113,deck(-113),.8,21,.45,ink).rotation_euler.x=radians(3.55)
nec(201,-106,deck(-106)+.25,16.8,False)
for x,symbol in [(-204,'A'),(-193,'あ')]:
    z = deck(-101)
    box(x+3.9,-101,z+.6,1.55,6.7,.7,dark,.3)
    box(x,-101,z+.4,5.3,4.7,.45,ink,.2)
    box(x,-101,z+.72,4.7,4.1,.35,key,.15)
    print_at(x,-101,z+1,symbol,4.2,legend,jp,False)
    cable([(x-1.4,-99,z+.54),(x,-97.3,z+.63),(x+1.4,-99,z+.54)],.32,ink)

def cap(x,y,label,w=18.1,h=18.1,colour=modifier,sub='',shift=''):
    # Sculpt each skirt independently. The tops of the home row sit lower.
    z = deck(y)+8.35+abs(y+207)*.022
    top = w-4.4
    profile('Key '+label,[(x,y,z-10,w,h,1.35),(x,y,z-7.8,w-.3,h-.3,1.4),
                          (x,y+1,z-.55,top+.65,h-3.5,1.5),
                          (x,y+1,z,top,h-4.1,1.4)],colour)
    if sub:
        print_at(x-3.2,y+2,z+.06,label,5.5,legend,jp,False)
        print_at(x+3.2,y-2.3,z+.06,sub,4.6,legend,jp,False)
        if shift:
            print_at(x-3.2,y+5.9,z+.06,shift,3.45,legend,jp,False)
    elif label=='Win':
        # Four skewed panes with a trailing dotted edge, no placeholder glyph.
        for i in range(4):
            box(x+(i%2-.5)*3.1,y+(i//2-.5)*3.1+.9,z+.1,2.65,2.65,.12,legend).rotation_euler.z=-.13
        for i in range(4):
            box(x-4.5,y-1+i*1.5,z+.08,.8,.8,.1,legend)
    elif label:
        size=4 if len(label)>=5 else 4.8 if len(label)>1 else 6
        print_at(x,y+1,z+.1,label,size,legend,jp,False)
    if label in ('F','J','5') and (sub or x>130):
        box(x,y-4.6,z+.28,4,.7,.5,colour,.18)


for start, pitch, labels in [
        (-208,23,('STOP','COPY')),(-157,24.2,['f･'+str(k) for k in range(1,6)]),
        (-31,24.2,['f･'+str(k) for k in range(6,11)]),
        (95,23.6,['vf･'+str(k) for k in range(1,6)])]:
    for i,label in enumerate(labels):
        cap(start+pitch*(i+.5),-137,label,pitch-1.7,18)
pitch = 19.1
rows = [
    ([('ESC',1.25)],'1234567890-^¥','ぬふあうえおやゆよわほへー','!"#$%&\'() =~|',[('BS',1.25)]),
    ([('TAB',2)],'QWERTYUIOP@[','たていすかんなにらせ゛゜','',[]),
    ([('CTRL',1),('CAPS',1)],'ASDFGHJKL;:]','ちとしはきくまのりれけむ','',[]),
    ([('SHIFT',2.5)],'ZXCVBNM,./_','つさそひこみもねるめろ','',[('SHIFT',2)])]
for j,(left,letters,kana,upper,right) in enumerate(rows):
    x,y = -209,-207+(2-j)*pitch
    for label,scale in left:
        cap(x+scale*pitch/2,y,label,scale*pitch-1)
        x+=scale*pitch
    for i,s in enumerate(letters):
        cap(x+pitch/2,y,s,colour=ivory,sub=kana[i],shift=upper[i] if upper else '')
        x+=pitch
    for label,scale in right:
        cap(x+scale*pitch/2,y,label,scale*pitch-1)
        x+=scale*pitch
cap(-209+14.75*pitch,-207+.5*pitch,'↵\nEnter',pitch*1.5-1,pitch*2-1)
x=-209+pitch
for label,scale in [('かな',1),('Win',1),('GRPH',1),('NFER',1.5),('',6.5),
                    ('XFER',1.5),('Win',1),('▤',1)]:
    cap(x+scale*pitch/2,-207-2*pitch,label,scale*pitch-1,colour=modifier if label else ivory)
    x+=scale*pitch
for i,pair in enumerate([('INS','DEL'),('ROLL\nUP','ROLL\nDOWN'),('↑',),('←','→'),('↓',)]):
    for j,label in enumerate(pair):
        cap(109+(j-(len(pair)-1)/2)*pitch,-207+(2-i)*pitch,label,2*pitch/len(pair)-1)
for i,row in enumerate([('HOME\nCLR','HELP','−','/'),('7','8','9','＊'),('4','5','6','＋'),
                        ('1','2','3','＝'),('0',',','.','↵')]):
    for j,label in enumerate(row):
        cap(145.7+j*pitch,-207+(2-i)*pitch,label,colour=modifier if i==0 or j==3 else ivory)

# Coiled relief segment follows the left side, clear of the FDD shelf.
cable([(-163,-93,12),(-173,-69,4),(-197,-30,4),(-198,17,5)],2.35)
coil = [(-198+5*cos(t*pi/8),17+t*5.1/16,7+5*sin(t*pi/8)) for t in range(16*26+1)]
cable(coil,2.2)
cable([coil[-1],(-198,183,4),(-199,358,3),(-143,438,8)],2.35)


# Late NEC two-button ball mouse. Front is +Y. The dark interior is exposed
# in the seams between the two finger wells, back cover and bottom pan.
bx.group = bx.collection('NEC bus mouse - mini DIN 9')
mouse_x,mouse_y=280,-194
def mouse_rim(z,w,d):
    # The cord end has much tighter corners than the heel.
    return [(x,y,z) for x,y in (rounded(w,d,9,mouse_x,mouse_y)[:18]
                                + rounded(w,d,24,mouse_x,mouse_y)[18:])]
shell('Mouse pan',[mouse_rim(1,53,99),mouse_rim(5,61,105),mouse_rim(14,63,108)],abs_shell,True)
shell('Parting line',[mouse_rim(13,62,107),mouse_rim(15,62,107)],graphite,True)
def mouse_panel(name, stations, lo, hi, mat, buttons=False):
    verts,faces=[],[]
    n=32
    for row,(dy,half,edge,height) in enumerate(stations):
        for i in range(n+1):
            u=lo+(hi-lo)*i/n
            x=mouse_x+u*half
            # Keep the palm and both buttons on the same curved parting line.
            y=mouse_y+dy-(1-u*u)*3.6*max(0,1-abs(dy-6.5)/18)
            z = edge+(height-edge)*(max(0,1-u*u)**.6)
            if buttons:
                z-=2.9*max(0,1-((dy-31)/24)**2)*max(0,1-((abs(u)-.49)/.42)**2)**2
            verts.append((x,y,z))
        if row:
            for i in range(n):
                a=(row-1)*(n+1)+i
                faces.append((a,a+1,a+n+2,a+n+1))
    # Return all sides to the case seam.
    last=(len(stations)-1)*(n+1)
    loop=[*range(n),*range(n,last+n,n+1),*range(last+n,last,-1),*range(last,0,-n-1)]
    start=len(verts)
    for i,k in enumerate(loop):
        verts.append((*verts[k][:2],14.7))
        j=(i+1)%len(loop)
        faces.append((k,start+i,start+j,loop[j]))
    obj=mesh(name,verts,faces,mat,.48)
    for f in obj.data.polygons:
        f.use_smooth=True
mouse_panel('Palm shell',[(-54,6,15,16),(-52,17,16,22),(-46,25,18,29),
            (-36,30,19,35),(-26,31.5,19,37.5),(-14,32,19,38),(-4,32,18,37),
            (6,31.5,17,35.3)],-1,1,abs_shell)
# Curved switch edge and centre separator, both recessed below the button faces.
for side in (-1,1):
    mouse_panel('Left switch' if side<0 else 'Right switch',
                [(7,31.4,17,34.9),(17,31.5,16.9,33),(28,31,16.8,30),
                 (39,30.3,16.4,26.6),(47,29,16.3,24),(52,26.5,16,22),
                 (54,23,15.6,21)],min(side,.019*side),max(side,.019*side),abs_shell,True)
box(mouse_x,mouse_y+26,18,2,46,7,graphite,1)
nec(mouse_x,mouse_y-7,37.65,14,False,blue)
for i,d in enumerate((8,7,6,5)):
    rod('Strain relief',(280,-141+3*i,13),(280,-138+3*i,13),d,shade,.35)
cable([(280,-129,13),(272,-98,4),(227,-72,2),(201,-24,2),(198,83,2),
       (198,319,2),(119,413,11)],1.7)

# E000, line 71. White Braun AB 1, 64 x 64 x 31 mm. The time is a fixed
# still-life reference to the homework scene, independent of the Windows clock.
bx.group = bx.collection('Braun AB 1 - 1987')
clock_mat=finish('Satin white polystyrene',(.82,.785,.66),.35)
dial=finish('Clock dial',(.89,.869,.763),.62)
ochre=finish('Yellow seconds hand',(.98,.62,.012),.37)
box(0,3,32,64,25,64,clock_mat,1.9)
box(0,-9.5,32,63,1,63,shade,.4)
rim=box(0,-12.6,32,64,5.7,64,clock_mat,1.8)
carve(rim,circle(0,-13,32,58,10,dark))
circle(0,-10.4,32,58.5,.9,dial,.2)
shell('Crystal bezel',[ring(60.6,60.6,30.3,-15.3,32),ring(60,60,30,-15.9,32),
                        ring(58,58,29,-15.9,32),ring(54,54,27,-10.9,32)],clock_mat)
for i in range(60):
    t=i*pi/30
    mark=box(22.7*sin(t),-11.03,32+22.7*cos(t),.42 if i%5==0 else .23,
             .18,2.55 if i%5==0 else 1.42,legend)
    mark.rotation_euler.y=t
    if i%5==0:
        print_at(18.5*sin(t),-11.16,32+18.5*cos(t),str(i//5 or 12),6.4,legend,bx.narrow)
print_at(0,-11.2,42.1,'BRAUN',2.5,legend,bx.narrow)
print_at(0,-11.2,40.4,'quartz',1.3,legend,bx.narrow)
for hour,length,width,y,col in [(11.75,17.5,1.45,-12,legend),(9,23,1.25,-12.6,legend),
                                (3.35,22,.55,-13.3,ochre)]:
    t=pi*hour/6
    hand=box((length/2-1.8)*sin(t),y,32+(length/2-1.8)*cos(t),width,.42,length+3.6,col,.16)
    hand.rotation_euler.y=t
circle(0,-13.8,32,5.8,1.1,ochre,.3)
glass_cover=finish('Acrylic reflection',(.74,.86,.92),.16)
bsdf=glass_cover.node_tree.nodes.get('Principled BSDF')
bsdf.inputs['Alpha'].default_value=.08
bsdf.inputs['IOR'].default_value=1.49
circle(0,-15.3,32,58,.42,glass_cover,.1)
box(22,1,64.15,2.1,14,.4,shade,.14)

def position_group(name,xyz,yaw):
    pivot = bpy.data.objects.new(name,None)
    stand.objects.link(pivot)
    for obj in bx.group.objects:
        obj.parent = pivot
    pivot.location=xyz
    pivot.rotation_euler.z=radians(yaw)
    return pivot

desk_clock=position_group('Desk clock',(-437,164,0),16)

# E000, line 139. The black two-colour 1994 revised Genius, in its slipcase.
# Build the boards, page block, spine and printed case separately.
bx.group = bx.collection('Genius English-Japanese dictionary - 1994')
cloth=finish('Cloth binding',(.045,.035,.037),.62)
jacket=finish('Laminated black slipcase',(.014,.015,.024),.34)
paper=finish('Dictionary paper',(.74,.625,.417),.78)
gold=finish('Foil title',(.97,.781,.363),.42,.12)
lilac=finish('Lilac ink',(.44,.433,.692),.45)
orange=finish('Ochre ink',(.96,.381,.023),.45)
cream=finish('Ivory ink',(.89,.77,.518),.46)
box(0,0,21.5,124,186,36.5,paper,1.3)
for z in (2.6,40.5):
    box(-.5,0,z,129,190,1.6,cloth,.67)
box(-62.8,0,21.5,6,190,38,cloth,2.8)
for z in (1,42.25):
    box(0,0,z,132,193,1.7,jacket,.56)
for y in (-95.8,95.8):
    box(0,y,21.5,132,1.5,41,jacket,.4)
box(65.25,0,21.5,1.5,192,41,jacket,.5)
for i,mat in enumerate((orange,lilac,cream)):
    # Three oblique bands wrap over the lower edge of the case.
    points=[(-65.7,-12+i*15),(-65.7,3+i*15),(-10.5+i*10,-96),(-20.5+i*10,-96)]
    mesh('Case stripe',[(x,y,43.16) for x,y in points],[(3,2,1,0)],mat)
    box(-15.5+i*10,-96.61,21.5,10,.1,42,mat)
heavy = bpy.data.fonts.load('C:/Windows/Fonts/YuGothB.ttc')
print_at(-40,88,43.18,'GENIUS',11,ivory,bx.narrow,False)
for x,y,w,h,r in [(32,12,30,11,.3),(36,-6,37,12,5.9)]:
    outline = rounded(w,h,r,0,0)
    field = mesh('Edition panel',[(a,b,0) for a,b in outline],[tuple(range(len(outline)))],ivory)
    field.location=(x,y,43.17)
    field.rotation_euler.z=radians(13)
for x,y,t,size,mat in [(-2,63,'ジーニアス',34,gold),(-1,36,'英和辞典',38,gold),
                       (-15,13,'小西友七',15,ivory),(17,21,'編集主幹',6.2,ivory),
                       (32,12,'改訂版',13,legend),(36,-6,'２色刷',14,gold)]:
    title=print_at(x,y,43.22,t,size,mat,heavy,False)
    title.rotation_euler.z=radians(13)
print_at(-41,-85,43.18,'TAISHUKAN',5,ivory,bx.narrow,False)
dictionary=position_group('Dictionary',(-359,-68,0),10)


# A hand-lettered label. Coordinates below are pen strokes, in mm.
bx.group = floppy = bx.collection('MF2HD')
box(0,0,0,90,94,3.3,bx.plastic,1.4)
box(0,30,1.68,55,32,.45,silver,.16)
box(14,30,1.96,12,25,.32,bx.plastic)
box(0,-15,1.73,71,50,.4,key,.18)
for y in (-3,-13,-23,-33):
    box(0,y,1.96,66,.19,.03,shade)
box(0,8,1.98,70,2,.06,blue)
for x in (-39,39):
    box(x,-38,1.74,5,5,.3,dark)
    box(x,-38,1.94,3.5,3.6,.2,shade)
for i,strokes in enumerate([
    [[(0,8),(4,8.5),(8,10)],[(5,13),(4,1),(0,3),(5,6),(12,6),(13,2),(9,1)],[(10,12),(14,10)]],
    [[(1,10),(8,9)],[(0,6),(7,5.5)],[(5,13),(3,3),(6,0),(12,2),(11,7)]],
    [[(0,11),(1,4),(3,1),(6,5)],[(9,10),(12,7),(13,3)]],
    [[(0,10),(13,12),(8,9),(5,4),(7,1),(12,0)],[(10,8),(12,6)],[(13,9),(15,7)]]]):
    for stroke in strokes:
        cable([(x-31+i*16,y-15+i*.35,2.1) for x,y in stroke],.39,blue)
fd = bpy.data.objects.new('Insert',None)
stand.objects.link(fd)
for obj in floppy.objects:
    obj.parent = fd

bx.group = bx.collection('Photography')
camera = bx.place(bpy.data.cameras.new('Compact camera'),'Camera',0,0,0)
scene.camera = camera
camera.data.clip_end = 6000
camera.data.sensor_width = 36
bx.fixed_pixel_camera(camera)
for xyz,power_w,size,colour in [
        ((-530,45,784),640000,380,(1,.83,.63)),
        ((570,-94,548),152000,355,(.68,.86,1)),
        ((-267,-615,555),1140000,76,(.93,.96,1))]:
    data = bpy.data.lights.new('Flash' if size<90 else 'Room','AREA')
    data.energy,data.size,data.color = power_w,size,colour
    data.shape = 'DISK'
    light = bx.place(data,data.name,0,0,0)
    light.location = xyz
    light.rotation_euler = (Vector((0,0,184))-light.location).to_track_quat('-Z','Y').to_euler()
    if size < 90:
        flash = data

# Supplement the indirect emission with a matching rectangular source.
# Keep it inside the lip, so the inner return catches the light.
spill = bpy.data.lights.new('Phosphor spill','AREA')
spill.shape = 'RECTANGLE'
spill.size,spill.size_y = 287,215
spill.color = (.48,.74,1)
tube = bx.place(spill,'Faceplate light',0,0,0)
tube.location = (0,-19.5,390)
tube.rotation_euler.x = radians(-90)
# Broad, cool return from the key tops in the close-up of the drive.
bounce = bpy.data.lights.new('Keyboard bounce','AREA')
bounce.shape = 'RECTANGLE'
bounce.size,bounce.size_y = 395,155
bounce.color = (.42,.68,1)
reflected = bx.place(bounce,'Reflected CRT light',0,0,0)
reflected.location = (0,-268,36)
reflected.rotation_euler = (Vector((0,0,155))-reflected.location).to_track_quat('-Z','Y').to_euler()

def shot(y,z,aim,width):
    return ((0,y,z),(0,0,aim),width)


wide = shot(-920,495,210,952)
drive = ((33,-346,191),(75,0,110),224)
views = {'pc':wide,'pc_fd':wide,
         'approach1':shot(-904,455,242,864),
         'approach2':shot(-886,411,285,731),
         'approach3':shot(-865,380,325,580),
         'approach4':shot(-843,361,347,463),
         'crt_off':((0,-829,354),(0,-19,354),402),
         'crt':((0,-829,354),(0,-19,354),402),
         'drive':drive,'drive_lit':drive,'access':drive,
         'insert1':drive,'insert2':drive,'insert3':drive}
if '--details' in sys.argv:
    views = {
        'keys_fd':((0,-353,686),(0,-184,15),470),
        'mouse_fd':((391,-305,256),(280,-193,15),196),
        'mic_fd':((610,-486,263),(351,-68,148),433),
        'study_fd':((-305,-380,435),(-357,-41,38),413),
        'dial_fd':((-374,-94,83),(-437,164,32),135),
    }
scene.frame_end = len(views)
for frame,(name,(eye,aim,width)) in enumerate(views.items(),1):
    scene.timeline_markers.new(name,frame=frame)
    camera.location = eye
    vec = Vector(aim)-camera.location
    camera.rotation_euler = vec.to_track_quat('-Z','Y').to_euler()
    # The BX-800 camera defines horizontal span at 1200 units from the lens.
    camera.data.cycles_custom["span"] = width * 1200 / vec.length
    camera.data.keyframe_insert('cycles_custom["span"]',frame=frame)
    camera.data.lens = 36*vec.length/width
    camera.keyframe_insert('location',frame=frame)
    camera.keyframe_insert('rotation_euler',frame=frame)
    camera.data.keyframe_insert('lens',frame=frame)
    fd.location = (-271,-221,1.7) if name.endswith('_fd') else (104,55-int(
        {'insert1':49,'insert2':32,'insert3':17}.get(name,0)),134.7)
    fd.rotation_euler.z = radians(-3) if name.endswith('_fd') else 0
    fd.keyframe_insert('location',frame=frame)
    fd.keyframe_insert('rotation_euler',frame=frame)
    eject.location.y = 3 if name.endswith('_fd') or name.startswith('insert') else -.25
    eject.keyframe_insert('location',frame=frame)
    door.hide_render = name.startswith('insert')
    door.keyframe_insert('hide_render',frame=frame)
    # Photograph a lit field as well as the dark tube at the same exposure.
    # Cycles traces the light from the actual glass into the bezel and the desk.
    lit_tube = name in ('crt','drive_lit','access')
    emission.default_value = 1.01 if lit_tube else 0
    emission.keyframe_insert('default_value',frame=frame)
    spill.energy = 260000 if lit_tube else 0
    spill.keyframe_insert('energy',frame=frame)
    bounce.energy = 49000 if lit_tube else 0
    bounce.keyframe_insert('energy',frame=frame)
    flash.energy = 650000 if lit_tube else 1140000
    flash.keyframe_insert('energy',frame=frame)
    for lamp,material,lit in [(bulb,amber,name=='access'),(pilot,live,name=='crt')]:
        lamp.material_slots[0].material = material if lit else blank
        lamp.hide_render = not lit
        lamp.keyframe_insert('hide_render',frame=frame)
bulb.material_slots[0].material = amber
pilot.material_slots[0].material = live
scene.frame_set(1)
bpy.context.preferences.filepaths.save_version = 0
if '--details' not in sys.argv:
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/'PC-9821V166-S5D2.blend'))
requested = sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
for frame,name in enumerate(views,1):
    if requested and '--details' not in requested and name not in requested:
        continue
    scene.frame_set(frame)
    for part in (power,fd,bulb,desk_clock,dictionary):
        point = world_to_camera_view(scene,camera,part.location)
        print(name,part.name,round(point.x*640),round((1-point.y)*480),flush=True)
    scene.render.filepath = str(OUT / (name+'.png'))
    bpy.ops.render.render(write_still=True)

