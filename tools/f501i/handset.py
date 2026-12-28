"""F501i HYPER. All coordinates in mm. The small keys are separate moving parts."""
from math import sin, cos, pi, sqrt, radians
from pathlib import Path
import bpy
from mathutils import Vector

def finish(name, color, rough=.35, metal=0, grain=0, coat=0):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    mat.diffuse_color=(*color,1)
    nodes, link=mat.node_tree.nodes,mat.node_tree.links.new
    sh=nodes.get('Principled BSDF')
    sh.inputs['Base Color'].default_value=(*color,1)
    sh.inputs['Roughness'].default_value=rough
    sh.inputs['Metallic'].default_value=metal
    sh.inputs['Coat Weight'].default_value=coat
    sh.inputs['Coat Roughness'].default_value=.16
    if grain:
        noise=nodes.new('ShaderNodeTexNoise')
        link(nodes.new('ShaderNodeTexCoord').outputs['Object'],noise.inputs[0])
        noise.inputs['Scale'].default_value=3.7
        noise.inputs['Detail'].default_value=3.
        bump=nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value=.4
        bump.inputs['Distance'].default_value=grain
        link(noise.outputs[0],bump.inputs['Height'])
        link(bump.outputs[0],sh.inputs['Normal'])
    return mat

def build(name,points,faces,mat,center=(0,0,0),smooth=True):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(points,[],faces)
    mesh.update()
    obj=bpy.data.objects.new(name,mesh)
    parts.objects.link(obj)
    obj.location=center
    mesh.materials.append(mat)
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth=len(poly.vertices)==4
    return obj

def outline(width,height,r,steps=6,spans=1):
    # Counterclockwise quadrant arcs with extra samples across a bowed edge.
    w,h=width*.5,height*.5
    r=min(r,w-.0001,h-.0001)
    pts=[]
    for k,(a,b) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
        for i in range(steps+1):
            v=pi*.5*(k+i/steps)
            pts.append(((w-r)*a+r*cos(v),(h-r)*b+r*sin(v)))
        for i in range(1,spans):
            t=1-2*i/spans
            pts.append(((w-r)*a*t,h*b) if k%2==0 else (w*a,(h-r)*b*t))
    return pts

def loft(name,rings,mat,center=(0,0,0),cap=True):
    count=len(rings[0])
    pts=sum(rings,[])
    faces=[]
    for row in range(len(rings)-1):
        for i in range(count):
            k=row*count+i
            j=row*count+(i+1)%count
            faces.append((k,j,j+count,k+count))
    if cap:
        faces.extend([tuple(reversed(range(count))),tuple(range(len(pts)-count,len(pts)))])
    return build(name,pts,faces,mat,center)

def part(name,x,y,z,w,h,r,mat,depth=.1,bevel=.04,dome=0):
    # z refers to the front surface, before the crown.
    b=min(bevel,depth*.78,r*.9)
    profile=[(0,-depth),(0,-b)]
    profile.extend((b*(1-cos(j*pi/8)),b*(sin(j*pi/8)-1)) for j in range(1,5))
    rings=[[(a,c,d) for a,c in outline(w-2*t,h-2*t,r-t)] for t,d in profile]
    if dome:
        rings.extend([[(a*s,c*s,dome*(1-s*s)) for a,c,_ in rings[5]] for s in (.84,.6,.36,.1)])
    return loft(name,rings,mat,(x,y,z))

def disc(name,x,y,z,r,mat,depth=.1,b=.035):
    return part(name,x,y,z,2*r,2*r,r,mat,depth,b)

def lathe(name,x,y,z,profile,mat):
    rings=[[(r*cos(i*pi/24),h,-r*sin(i*pi/24)) for i in range(48)] for h,r in profile]
    return loft(name,rings,mat,(x,y,z))

def wire(name,pts,r,mat,closed=False):
    curve=bpy.data.curves.new(name,'CURVE')
    curve.dimensions='3D'
    curve.bevel_depth=r
    curve.bevel_resolution=3
    line=curve.splines.new('POLY')
    line.points.add(len(pts)-1)
    for p,v in zip(line.points,pts):
        p.co=(*v,1)
    line.use_cyclic_u=closed
    obj=bpy.data.objects.new(name,curve)
    parts.objects.link(obj)
    curve.materials.append(mat)
    return obj

def print_ink(body,x,y,z,w,h,material,font='sans',slant=0):
    # Measure glyphs in the font's actual bounding box, including kana.
    data=bpy.data.curves.new('Pad print '+body,'FONT')
    data.body=body
    data.font=fonts[font]
    data.align_x='CENTER'
    data.align_y='CENTER'
    data.resolution_u=4
    data.shear=slant
    obj=bpy.data.objects.new('Ink · '+body,data)
    parts.objects.link(obj)
    data.materials.append(material)
    pending.append((obj,x,y,z,w,h))
    return obj

def register():
    bpy.context.view_layer.update()
    for obj,x,y,z,w,h in pending:
        bounds=[Vector(v) for v in obj.bound_box]
        mid=(bounds[0]+bounds[6])/2
        dx,dy,_=obj.dimensions
        if min(dx,dy)<.0001:
            raise RuntimeError('Missing glyph: '+obj.data.body)
        obj.scale=(w/dx,h/dy,1)
        obj.location=(x-mid.x*w/dx,y-mid.y*h/dy,z)
    bpy.context.view_layer.update()

def shell(name,profile,mat):
    # Cross sections from both elevations. Elliptical crown, much shallower chin.
    rings=[]
    for z,inset in profile:
        ring=[]
        for x,y in outline(43-2*inset,135-2*inset,4.3-.65*inset,10,22):
            y-= (x/21.5)**2*(2.35*max(0,y/67.5)**5-.92*max(0,-y/67.5)**5)
            x*=1-.009*(y/67.5)**2
            ring.append((x,y,z))
        rings.append(ring)
    return loft(name,rings,mat)

def model(collection,pressed=None):
    global parts,fonts,pending
    parts=collection
    pending=[]
    fonts={k:bpy.data.fonts.load(str(Path('C:/Windows/Fonts')/f)) for k,f in
           [('sans','arialbd.ttf'),('kana','meiryob.ttc'),('bold','ariblk.ttf')]}
    silver=finish('Satin champagne · moulded ABS',(.47,.424,.347),.32,.62,.026)
    satin=finish('Frosted champagne',(.52,.456,.387),.4,.38,.034)
    alloy=finish('Vacuum metallised rim',(.61,.596,.57),.205,.84,.008)
    black=finish('Black gasket',(.0025,.0024,.003),.5)
    dark=finish('Smoked trim',(.028,.025,.035),.32,.42)
    charcoal=finish('Indigo graphite fascia',(.029,.027,.037),.37,.29,.018,.09)
    plexi=finish('Smoked acrylic',(.006,.005,.011),.245,.24,.006,.38)
    button=finish('Keycaps · anthracite',(.026,.024,.033),.255,.42,.012,.32)
    bar=finish('Chrome key ledges',(.115,.11,.124),.19,.71)
    reflector=finish('Passive LCD · reflector',(.39,.503,.291),.35,.11,.006,.12)
    # Soft top penumbra from the depth between the mask and passive panel.
    nodes,link=reflector.node_tree.nodes,reflector.node_tree.links.new
    local=nodes.new('ShaderNodeSeparateXYZ')
    link(nodes.new('ShaderNodeTexCoord').outputs['Generated'],local.inputs[0])
    ramp=nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements.remove(ramp.color_ramp.elements[1])
    for pos,rgb in [(0,(.30,.41,.257)),(.31,(.38,.493,.305)),(.77,(.348,.457,.27)),
                    (.937,(.292,.38,.207)),(1,(.076,.108,.038))]:
        stop=ramp.color_ramp.elements.new(pos) if pos else ramp.color_ramp.elements[0]
        stop.color=(*rgb,1)
    link(local.outputs['Y'],ramp.inputs[0])
    link(ramp.outputs[0],nodes.get('Principled BSDF').inputs['Base Color'])
    glass=finish('LCD internal mask',(.069,.083,.047),.5)
    ivory=finish('Pad printing',(.87,.845,.795),.43,.12)
    yellow=finish('Secondary functions',(.98,.467,.088),.45,.12)
    high=finish('Chrome silk screen',(.56,.529,.51),.31,.56)
    white=finish('Milky indicator',(.69,.76,.76),.3,.1,0,.3)
    rubber=finish('Whip · warm grey elastomer',(.49,.449,.385),.55,.04,.022)
    # Positive z points through the face. Split the two halves at the seam.
    shell('Back · battery side',[(-19,4.2),(-18.94,3.45),(-18.68,2.5),(-18.1,1.55),
          (-17.2,.84),(-16,.36),(-14,.14),(-8.1,.08),(-7.9,.17)],satin)
    shell('Case split',[(-8.1,.32),(-7.48,.32)],dark)
    shell('Front surround',[(-7.68,.13),(-7.51,0),(-5.4,0),(-3.6,.19),(-2.3,.49),
          (-1.45,.85),(-.9,1.25),(-.68,1.59),(-.56,1.98)],silver)
    shell('Polished perimeter',[(-.7,1.74),(-.52,1.8),(-.3,1.94),(-.27,2.21)],alloy)
    shell('Panel seat',[(-.4,2.06),(-.18,2.19),(-.16,2.31)],black)
    shell('Face plate',[(-.22,2.26),(-.05,2.35),(0,2.47)],charcoal)
    # Soft shallow dish surrounding the earpiece.
    rings=[]
    for s in (1,.989,.977,.965,.95,.93,.90,.87,.84,.77,.68,.56,.42,.3,.12):
        ring=[]
        for x,y in outline(37.93,58.5,2.25,10,36):
            xx,yy=x*s,y*s+35.78
            yy-=(xx/21.5)**2*2.35*max(0,yy/67.5)**5
            dist=sqrt(xx*xx+(yy-65)**2)
            z=.105+.5*min(1,(dist/20.8)**2)
            ring.append((xx,yy,z))
        rings.append(ring)
    loft('Lens · receiver sculpt',rings,plexi,cap=False)
    part('Lens backing',0,35,.07,37.82,56.5,2.3,plexi)
    part('Call indicator',0,63.45,.68,2.18,3.2,1.06,white,.74,.22,.09)
    part('Receiver chamfer',0,55.95,.49,11.85,2.13,1.06,dark,.34,.16)
    part('Receiver port',0,55.92,.52,10.97,1.46,.7,black)
    for x in (-4.75,4.75):
        disc('Sound bore',x,55.94,.54,.63,black)
    wire('Receiver lip',[(-4.8,55.26,.55),(4.8,55.26,.55)],.064,high)
    print_ink('NTT',-14.16,45.37,.66,2.39,.69,ivory)
    print_ink('DoCoMo',-10.88,44.12,.66,8.48,1.49,ivory)
    for x,y,w,h in [(-10.7,43.28,1.24,.79),(-9.19,44.9,2.95,.99)]:
        wire('Brand arc',[(x+cos(i*pi/25)*w,y+sin(i*pi/25)*h,.66)
                          for i in (range(25,51) if y<44 else range(26))],.066,high)
    # The active rectangle is inset from the polished and shadowed mask.
    part('LCD aperture',0,27.07,.64,30.53,29.7,1.43,black,.17)
    part('LCD bevel',0,27.07,.70,29.62,28.95,1.18,glass,.11)
    part('LCD reflector',0,27,.75,29.18,28.32,.91,reflector,.09)
    wire('Top shadow',[(-14,40.87,.765),(14,40.87,.765)],.27,glass)
    corners=[(-14.38,40.56,.76),(14.38,40.56,.76),(14.38,13.05,.76),(-14.38,13.05,.76)]
    part('Model plaque',0,9.11,.67,11.4,3.7,1.83,dark)
    print_ink('F501i',0,9.23,.72,7.86,1.92,ivory)
    # All directions are discrete switches. The circle in the centre is the i key.
    wire('Navigation outline',[(x,y-3.5,.07) for x,y in outline(13.25,13.07,2.32)],.109,high,True)
    def rocker(label,x,y,w,h,isbar=False):
        part(label+' · recess',x,y,.099,w+.68,h+.62,(h+.5)*.48,black,.22,.08)
        part(label+' · fillet',x,y,.31,w+.24,h+.24,h*.49,dark,.23,.1)
        return part(label,x,y,.89,w,h,h*.49,bar if isbar else button,.69,.38,.19)
    for txt,x,y in [('メニュー',-12,3.83),('変 換',0,3.83),('電 源',12,3.83),
                    ('◀',-10.65,-3.5),('▶',10.65,-3.5),('□',0,-10.6)]:
        switch=rocker('Switch '+txt,x,y,9.1,3.35 if y>0 else 3.04)
        if pressed==(x,y):
            switch.location.z-=.45
        if x==12:
            wire('Speaker',[(9.02,y+.34,1.12),(9.86,y+.34,1.12),(10.59,y+.85,1.12),
                 (10.59,y-.85,1.12),(9.86,y-.34,1.12),(9.02,y-.34,1.12)],.12,ivory,True)
            wire('Sound',[(11.02,y+.5,1.12),(11.2,y,1.12),(11.02,y-.5,1.12)],.105,ivory)
            print_ink('切',13.54,y,1.12,2.1,1.7,yellow,'kana')
        elif x==0:
            print_ink('▲' if y>0 else '▼',x-2.02,y,1.12,2.11,1.43,ivory,'kana')
            if y>0:
                print_ink(txt,x+1.18,y,1.12,3.96,1.5,ivory,'kana')
            else:
                for offset in (-.21,.21):
                    wire('Pages',[(1.34+offset+u,y+offset+v,1.12)
                                  for u,v in outline(1.56,1.28,.08)],.084,ivory,True)
        else:
            print_ink(txt,x,y,1.12,6.72 if y>0 else 2.24,1.48,ivory,'kana')
    disc('Enter seat',0,-3.5,.13,3.22,black,.24)
    disc('Enter · chrome',0,-3.5,.78,2.91,alloy,.69,.3)
    disc('Enter · i-mode',0,-3.5,1.2,2.24,button,.63,.26)
    print_ink('i',0,-3.5,1.24,1.14,2.76,yellow,'bold')
    for x in (-12.15,10.38):
        wire('Handset',[(x+cos(radians(i))*2.02,-15.9+sin(radians(i))*1.31,.08)
              for i in range(18,163,4)],.23,ivory)
        for dx in (-1.68,1.68):
            part('Handset symbol',x+dx,-15.47,.11,1.05,.52,.17,ivory)
    print_ink('クリア 中止',0,-14.98,.09,9.01,1.6,ivory,'kana')
    print_ink('PWR',14.99,-15.2,.09,3.78,1.37,yellow)
    keys=[('1','あ',''),('2','か','ABC'),('3','さ','DEF'),('4','た','GHI'),('5','な','JKL'),
          ('6','は','MNO'),('7','ま','PRS'),('8','や','TUV'),('9','ら','WXY'),
          ('＊','↔',''),('0','わをん',''),('#','゛゜','')]
    for row in range(6):
        for col,x in enumerate((-12.14,0,12.14)):
            y=-17.91-7.51*row
            ident=('Talk','Clear','End')[col] if not row else keys[(row-1)*3+col][0] if row<5 else ('Mode','Case','Memory')[col]
            rocker('Bar '+ident,x,y,8.52,1.97,True)
            if row in (1,2,3,4):
                number,kana,alpha=keys[(row-1)*3+col]
                print_ink(number,x-2.19,y+3.31,.08,2.48 if number!='1' else 1.44,2.35,ivory,
                          'kana' if number=='＊' else 'bold',.18)
                print_ink(kana,x+1.83,y+3.92,.09,4.45 if number=='0' else 1.84,1.28,ivory,'kana')
                if alpha:
                    print_ink(alpha,x+1.62,y+2.62,.09,4.34,.97,ivory,'bold',.15)
                if number=='5':
                    disc('Tactile locator',x,y,1.29,.41,button,.37,.16)
            elif row==5:
                print_ink(['文字','小文字','メモリ'][col],x-2.04,y+3.59,.09,4.51,1.54,ivory,'kana')
                print_ink(['マナー','⇔','録／再'][col],x+2.38,y+3.59,.09,3.93,1.45,yellow,'kana')
    disc('Mic · chamfer',0,-61.92,.125,1.23,dark,.2,.08)
    disc('Mic · bore',0,-61.92,.16,.92,black)
    # The stowed mast leans out of the back shell. Separate boot and light pipe.
    lathe('Aerial socket',15.9,0,-16.45,[(29,.4),(31,1.8),(35,3.25),(46,4.42),
          (57,4.86),(67.8,4.86),(68.4,4.66),(68.65,4.21)],silver)
    lathe('Aerial foot',15.9,0,-16.45,[(68.62,4.02),(69,3.75),(72,3.74)],rubber)
    lathe('Aerial light pipe',15.9,0,-16.45,[(71.82,3.75),(72.67,3.75)],white)
    lathe('Aerial tip',15.9,0,-16.45,[(72.65,3.79),(75,3.73),(82.8,3.09),
          (83.48,2.83),(83.76,2.48),(83.92,1.67),(83.98,.55)],rubber)
    for x in (-21.32,21.32):
        slot=part('Strap port',x,21,-13.45,2.62,5.31,.5,black,.6)
        slot.rotation_euler.y=pi/2 if x>0 else -pi/2
    for name,y,z,w,h,r in [('Cover',8.9,-11.45,4,13,1.97),('Pivot',3.2,-13.4,8.38,8.38,4.17)]:
        cover=part(name,-22.28,y,z,w,h,r,satin,1.85,.55)
        cover.rotation_euler.y=-pi/2
    # Rear vent, battery latch and bottom charging shoe.
    for x in (-3,0,3):
        for y in (25,28,31):
            disc('Buzzer',x,y,-19.04,.59,black).rotation_euler.y=pi
    part('Battery release',0,2,-19.48,9.9,7.8,2.1,silver,.67,.21).rotation_euler.y=pi
    wire('Battery seam',[(-18,-1.4,-19),(18,-1.4,-19)],.064,dark)
    for x,w,z,mat in [(0,27,-9.8,black),(0,19.3,-9.8,satin),(-11.9,1.38,-9.8,yellow),
                      (10.87,1.38,-9.8,yellow),(12.72,1.38,-9.8,yellow)]:
        part('Charge connector',x,-67.58 if mat==black else -67.7,z,w,5 if x else 7,.49,mat,1.1,.2).rotation_euler.x=pi/2
    register()
    if pressed is not None:
        x,y=pressed
        for obj in parts.objects:
            dx,dy=abs(obj.location.x-x),abs(obj.location.y-y)
            if obj.type=='FONT' and dx<4.5 and dy<1.8 and obj.location.z>1:
                obj.location.z-=.45
            if obj.name.startswith('Pages') and y==-10.6:
                obj.location.z-=.45
            if pressed==(0,-3.5) and obj.name.startswith(('Enter · chrome','Enter · i-mode')):
                obj.location.z-=.45
    return corners
