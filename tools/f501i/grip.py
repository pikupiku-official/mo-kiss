"""Photographic grip study. Millimetres. +Z faces the player, +Y points to the aerial."""
import hashlib
import json
import numpy as np
import bpy
from mathutils import Vector

# The topology (including the nail bed quads) belongs to this CC0 revision.
SOURCES = {
    'base.obj': '8e761e6624b8f54536409135d1636da63b32486a90d4897f84e121d144f6fb4c',
    'baseRig.mhskel': '99f179bce0aa850b45d4191a1d0d234c5851f881c057439470ded3bddf729a24',
    'weights.mhw': '0f3641d651ae3d00ad6b4ccee43142edb109d3bd909d27d9e4139ef1beed8625',
}

# Independent joint landmarks. Thumb through little finger, base to tip.
GRIP = [
    [(41,-55,-13), (44,-37,7), (31,-12,13.5), (11.5,-.6,1.5)],
    [(3,3,-28), (-20,6,-28), (-27,-1,-15), (-27,-2,2.2)],
    [(0,-16,-30), (-27,-17,-25), (-29.5,-21,-6), (-19,-24,7)],
    [(3,-36,-30), (-26,-36,-25), (-29.5,-40,-6), (-18.3,-44,6)],
    [(10,-52,-29), (-14,-54,-27), (-25,-59,-16), (-21,-61,4)],
]

def unit(v):
    return v / np.linalg.norm(v)

def frame(axis, side):
    u = unit(axis)
    w = unit(np.cross(side, u))
    return np.array([u, np.cross(u, w), w]).T

def source(folder):
    for name, checksum in SOURCES.items():
        if hashlib.sha256((folder/name).read_bytes()).hexdigest() != checksum:
            raise ValueError('MakeHuman data revision mismatch: ' + name)
    data = json.loads((folder/'baseRig.mhskel').read_bytes())
    weights = json.loads((folder/'weights.mhw').read_bytes())['weights']
    lines = (folder/'base.obj').read_text(encoding='utf8').split('g helper-tights')[0].splitlines()
    vertices = np.array([row.split()[1:] for row in lines if row.startswith('v ')], float)*100
    faces = np.array([[int(p.split('/')[0])-1 for p in row.split()[1:]]
                      for row in lines if row.startswith('f ')])
    joints = {b: np.array([vertices[data['joints'][bone[k]]].mean(0) for k in ('head','tail')])
              for b, bone in data['bones'].items() if b.endswith('.R')
              and b.startswith(('lowerarm','wrist','metacarpal','finger'))}
    origin = joints['wrist.R'][0]
    basis = frame(joints['finger3-1.R'][0]-origin, joints['finger2-1.R'][0]-joints['finger5-1.R'][0])
    vertices = (vertices-origin) @ basis
    joints = {b: (v-origin) @ basis for b,v in joints.items()}
    ids = np.unique([i for b in joints for i,_ in weights[b]])
    chosen = np.isin(faces,ids).all(1) & (vertices[faces,0].min(1)>-110)
    return vertices, faces, chosen, joints, weights

def thumb_hinge(chain):
    # One transverse hinge through the IP joint. Both nail and skin creases
    # follow this axis when the fingertip flexes toward the switch.
    _,mcp,ip,tip = chain
    return unit(np.cross(ip-mcp,tip-ip))

def pose(rest, bones, weights, landmarks, slim=False):
    # Use the original hand skinning weights. The matrix along each phalanx
    # changes length independently of pad thickness. Cup the palm at the wrist.
    wrist = np.array([59,-85,-13])
    palm = frame(np.array([-.78,.64,-.16]), [.64,.78,.05])
    arm = frame(np.array([-.78,.64,.10]), [.64,.78,0])
    trans = (rest-np.array([0,0,5])) @ palm.T + wrist
    forearm = (rest-np.array([0,0,5])) @ frame(-bones['lowerarm02.R'][0], [0,1,0]) @ np.diag([1,1,-1]) @ arm.T + wrist
    pos = np.zeros_like(rest)
    sums = np.zeros((len(rest),1))
    for name,(a,b) in bones.items():
        part = name.split('.')[0]
        if part == 'wrist':
            moved = trans
        elif part.startswith('lowerarm'):
            moved = forearm
        else:
            finger = part.startswith('finger')
            if finger:
                n, seg = (int(x)-1 for x in part[6:].split('-'))
                c,d = landmarks[n,seg:seg+2]
            else:
                n = int(part[-1])
                c = (a-[0,0,5]) @ palm.T + wrist
                d = landmarks[n,0]
            src, dst = [0,1,0], [.12,1,0]
            thickness = 1.12 if finger else 1.09
            if n == 0:
                # The thumb nail points radially in the unopposed rest hand.
                # Oppose the whole ray, including the thenar pad, before IP flexion.
                src = [-.1,1,-.24]
                dst = [[.72,.55,.5],[.69,.24,1],[.14,-.25,1]][seg]
                thickness = [1.29,1.16,1.14][seg]
            elif finger and seg == 2:
                dst = [[0,1,0],[.17,1,.07],[.10,1,.14],[.09,1,.04],[-.05,1,.15]][n]
            if slim and finger:
                thickness = [1.14,1.0,.99][seg] if n==0 else 1.0
                if n==0:
                    # Dorsal direction measured on the source nail. Project
                    # onto the new flexion plane rather than rolling each bone.
                    src=[-.243,.964,-.107]
                    hinge=thumb_hinge(landmarks[0])
                    dst=unit(np.cross(d-c,hinge))
                    if seg==0:
                        dst=unit(dst+[.8,.2,0])
            local = (rest-a) @ frame(b-a,src)
            if finger and seg==2:
                # Short clipped nails. Retain pad depth while rounding the tip.
                pad = (local[:,1] if n==0 else local[:,2])
                end = np.linalg.norm(b-a)
                local[:,0] += np.clip((local[:,0]/end-.57)/.4,0,1) * np.interp(pad,[-4,0,2.5],[1.85,1.1,-1.5])
                if n==1:
                    local[:,0]-=2.05*np.clip((local[:,0]-12)/9,0,1)*np.clip((pad+1)/3,0,1)
            local *= [np.linalg.norm(d-c)/np.linalg.norm(b-a), thickness, -thickness]
            moved = local @ frame(d-c,dst).T + c
        idx, w = np.array(weights[name]).T
        idx = idx.astype(int)
        pos[idx] += moved[idx]*w[:,None]
        sums[idx] += w[:,None]
    pos /= np.maximum(1.e-6,sums)
    # Let the index web clear the rear corner before fitting the contact surface.
    x,y,z=pos.copy().T
    pos[:,2]-=4.5*np.exp(-((x-18)/15)**2-((y+7)/15)**2-((z+16)/12)**2)
    return pos

def compress(p):
    # Signed distance from the rounded case. Bend the skin into a flattened
    # contact patch, retaining the original pad volume around its edges.
    d = p-[0,0,-9.45]
    q = np.abs(d)-[18.45,64.1,6.4]
    outside = np.maximum(q,0)
    r = np.linalg.norm(outside,axis=1)
    normal = outside/np.maximum(r[:,None],1.e-7)
    inside = r==0
    normal[inside] = np.eye(3)[q[inside].argmax(1)]
    dist = r + np.minimum(q.max(1),0) - 3
    correct = .40*np.logaddexp(0, (.07-dist)/.40)
    return p + correct[:,None]*normal*np.sign(d)

def polish(p, f, passes, strength):
    edges = np.unique(np.vstack([f[:,[k,(k+1)%4]] for k in range(4)]), axis=0)
    a,b = edges.T
    counts = np.maximum(np.bincount(a,minlength=len(p)),1)
    for _ in range(passes):
        avg = np.stack([np.bincount(a,weights=p[b,i],minlength=len(p))/counts for i in range(3)],1)
        p += (avg-p)*strength[:,None]
    return p

def skin_material(name, rgb, rough, nail=False):
    mat=bpy.data.materials.new(name)
    mat.use_nodes=True
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    sh = nodes.get('Principled BSDF')
    sh.inputs['Roughness'].default_value=rough
    sh.inputs['Subsurface Weight'].default_value=.12 if nail else .29
    sh.inputs['Subsurface Radius'].default_value=(1,.43,.26)
    sh.inputs['Subsurface Scale'].default_value=.58 if nail else 1.25
    sh.inputs['Specular IOR Level'].default_value=.34
    p = nodes.new('ShaderNodeTexCoord').outputs['Object']
    def noise(scale, detail):
        tex=nodes.new('ShaderNodeTexNoise')
        link(p,tex.inputs['Vector'])
        tex.inputs['Scale'].default_value=scale
        tex.inputs['Detail'].default_value=detail
        return tex.outputs['Fac']
    mid = noise(.48,4)
    fine = noise(3.1,2)
    col = nodes.new('ShaderNodeValToRGB')
    for elem,x,m in zip(col.color_ramp.elements,[.28,.72],[(.94,.89,.9),(1.06,1.09,1.1)]):
        elem.position=x
        elem.color=(*(np.array(rgb)*m),1)
    link(mid,col.inputs[0])
    shade=nodes.new('ShaderNodeMixRGB')
    shade.blend_type='MULTIPLY'
    shade.inputs[0].default_value=1
    attr=nodes.new('ShaderNodeVertexColor')
    attr.layer_name='Circulation'
    link(attr.outputs['Color'],shade.inputs[2])
    link(col.outputs[0],shade.inputs[1])
    if nail:
        free=nodes.new('ShaderNodeAttribute')
        free.attribute_name='Clipped edge'
        band=nodes.new('ShaderNodeValToRGB')
        band.color_ramp.elements[0].position=.28
        band.color_ramp.elements[1].position=.59
        edge=nodes.new('ShaderNodeMixRGB')
        edge.inputs[2].default_value=(.78,.54,.42,1)
        link(free.outputs['Fac'],band.inputs[0])
        link(band.outputs[0],edge.inputs[0])
        link(shade.outputs[0],edge.inputs[1])
        link(edge.outputs[0],sh.inputs['Base Color'])
    else:
        link(shade.outputs[0],sh.inputs['Base Color'])
    bump=nodes.new('ShaderNodeBump')
    bump.inputs['Distance'].default_value=.008 if nail else .028
    bump.inputs['Strength'].default_value=.55
    link(fine,bump.inputs['Height'])
    link(bump.outputs[0],sh.inputs['Normal'])
    return mat

def relief(ob,landmarks,slim):
    me=ob.data
    count=len(me.vertices)
    def array(data,key,size):
        values=np.empty(count*size,dtype=np.float32)
        data.foreach_get(key,values)
        return values.reshape(count,size)
    p=array(me.vertices,'co',3)
    normal=array(me.vertices,'normal',3)
    plate=array(me.attributes['Plate'].data,'value',1)[:,0]
    col=me.color_attributes['Circulation'].data
    shade=array(col,'color',4)
    def bell(v,width):
        return np.exp(-np.square(v/width))
    # Shallow trough immediately outside the nail followed by a cuticle.
    boundary=bell(plate-.71,.19)*(plate>0)
    height=.085*plate-.12*boundary+.074*bell(plate-.29,.14)
    shade[:,:3]*=1-.19*boundary[:,None]
    shade[:,1:3]*=1-.14*bell(plate-.35,.22)[:,None]
    x,y,z=p.T
    grain=.075*np.sin(1.5*x+.31*y)+.043*np.sin(2.6*y-.62*z)
    for i,chain in enumerate(np.array(landmarks,float)):
        a,b,c,d=chain
        forward=unit(unit(d-c)+unit(c-b))
        lateral=np.cross([0,0,1],forward) if i==0 else np.array([0,1,0])
        if i==0 and slim:
            lateral=thumb_hinge(chain)
        s,t,h=((p-c) @ frame(forward,lateral)).T
        mask=bell(t,8.6 if i==0 else 6.9)*bell(h,14)*(plate<.2)
        if i==0:
            mask*=np.clip((-h-2)/4,0,1)
        else:
            mask*=np.clip((1-h)/5,0,1)
        # The skin gathers in short interrupted arcs at the folded joint.
        crease=np.zeros(count)
        for off,depth,u,width in [(-3.8,.11,1,.28),(-2.2,.15,-1,.39),
                                   (-.86,.24,1,.31),(.35,.27,-1,.47),
                                   (1.54,.16,-1,.35),(3.07,.13,1,.30)]:
            curve=s-off+.029*(t+.62*off)**2 + .3*np.sin(.57*t+off)+grain
            line=bell(curve,width)*bell(t-u*1.7,5.4+.19*off)*mask
            height-=line*depth
            crease+=line
        height+=mask*(.67*bell(s,3.2)-.4*bell(s-5,1.7))
        shade[:,:3]*=1-.38*crease[:,None]
        shade[:,1:3]*=1-.21*(mask*bell(s,5))[:,None]
        if i==0:
            # Rosy pressure band, translucent half moon, longitudinal ridges.
            moon=bell(s-11+.09*t*t,2.25)*bell(t,4.5)*(plate>.8)
            shade[:,1:3]+=moon[:,None]*.28
            shade[:,1:3]-=.13*(bell(s-19,3.1)*bell(t,6.1)*(plate>.8))[:,None]
            height+=.018*np.sin(7*t+.17*s)*bell(s-17,6)*(plate>.8)
    # Thenar eminence and the radial skin folds at the base of the thumb.
    near=bell(x-34,16)*bell(y+53,25)*np.clip((z+12)/10,0,1)
    height+=near*2.35
    for i in range(6):
        line=y+42+2.32*i+(.6-.04*i)*(x-29)-.014*(x-32)**2+.34*np.sin(.5*x+i)+grain
        valley=bell(line,.36)*near*bell(x-30-i,6+2*np.sin(i))
        height-=valley*.34
        shade[:,:3]*=1-.21*valley[:,None]
    col.foreach_set('color',shade.ravel())
    ob.shape_key_add(name='Subdivided grip')
    detail=ob.shape_key_add(name='Skin folds, cuticles and compression')
    v=compress(p+height[:,None]*normal)
    detail.data.foreach_set('co',v.astype(np.float32).ravel())
    detail.value=1

def make_hand(folder, collection, landmarks=GRIP, slim=False):
    rest, faces, use, bones, weights = source(folder)
    points = pose(rest,bones,weights,np.array(landmarks,float),slim)
    # The free edge interpolates across the distal rim, independently of the
    # surface tessellation. Indices here refer to the pinned MakeHuman OBJ.
    mat = np.zeros(len(faces),int)
    mat[2405:2421]=1
    edge=np.zeros(len(rest),np.float32)
    edge[[2760,2680,2748]]=1
    edge[[2775,2767,2774]]=.32
    for i in range(4):
        mat[1731+186*i:1747+186*i]=1
        mat[2463+38*i:2467+38*i]=1
        mat[2615+38*i:2619+38*i]=1
        edge[np.array([1930,2058,2039])+192*i]=1
        edge[np.array([2077,2069,2076])+192*i]=.28
    ids, inv = np.unique(faces[use],return_inverse=True)
    f = inv.reshape(-1,4)
    p = points[ids]
    nails = np.isin(ids,faces[mat>0])
    u,t,w = rest[ids].T
    strength = np.where(nails,.065,np.where(u>77,.19,.33))
    p = polish(p, f, 3, strength)
    for _ in range(3):
        p = polish(compress(p), f, 2, strength)
    p=compress(p)
    mesh=bpy.data.meshes.new('Right hand · CC0 MakeHuman')
    mesh.from_pydata(p.tolist(),[],f.tolist())
    mesh.update()
    ob=bpy.data.objects.new('Right hand · contact',mesh)
    collection.objects.link(ob)
    for spec in [('Epidermis',(.67,.404,.265),.47),('Nail bed',(.66,.34,.292),.275,True)]:
        mesh.materials.append(skin_material(*spec))
    for face,mi in zip(mesh.polygons,mat[use]):
        face.use_smooth=True
        face.material_index=int(mi)
    color=mesh.color_attributes.new(name='Circulation',type='FLOAT_COLOR',domain='POINT')
    warmth=np.maximum(np.clip((u-74)/65,0,1),np.clip((t-35)/24,0,1))
    for i,shade in enumerate(color.data):
        a=warmth[i]
        shade.color=(1.0,1-.15*a,1-.08*a,1) if not nails[i] else (1,1,1,1)
    for name, pairs in weights.items():
        if name not in bones:
            continue
        group=ob.vertex_groups.new(name=name)
        lookup=dict(pairs)
        for i,idx in enumerate(ids):
            if idx in lookup:
                group.add([i],lookup[idx],'REPLACE')
    sub=ob.modifiers.new('Continuous palm and nail folds','SUBSURF')
    sub.levels=3
    # Interpolate a mask across the nail fold. Keep the control cage and add
    # the detail as a separate, editable shape key on the finished surface.
    cage=ob.copy()
    cage.data=mesh.copy()
    cage.name='Hand · low resolution cage'
    collection.objects.link(cage)
    cage.hide_render=True
    cage.hide_set(True)
    plate=mesh.attributes.new('Plate',type='FLOAT',domain='POINT')
    plate.data.foreach_set('value',nails.astype(np.float32))
    free=mesh.attributes.new('Clipped edge',type='FLOAT',domain='POINT')
    free.data.foreach_set('value',edge[ids])
    bpy.context.view_layer.objects.active=ob
    bpy.ops.object.modifier_apply(modifier=sub.name)
    relief(ob,landmarks,slim)
    return ob
