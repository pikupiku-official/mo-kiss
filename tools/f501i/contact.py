"""Distance and triangle overlap checks on the rendered surface, in mm."""
from mathutils.bvhtree import BVHTree
import bpy
import bmesh
import numpy as np

def parts(collection,deps):
    for obj in collection.objects:
        if obj.type!='MESH' or obj.hide_render:
            continue
        model=obj.evaluated_get(deps)
        points=[model.matrix_world @ v.co for v in model.data.vertices]
        if min(p.y for p in points)>20:
            continue
        box=np.array(points)
        a,b=box.min(0)-3,box.max(0)+3
        shapes=[p.vertices[:] for p in model.data.polygons]
        yield obj,a,b,BVHTree.FromPolygons(points,shapes)

def seat(ob,collection,key_x,key_y=-3.5,pressed=False):
    # Start with a broad, soft indentation on the gripping side. Resolve
    # against the actual casing, port covers and switch crowns at full detail.
    deps=bpy.context.evaluated_depsgraph_get()
    deps.update()
    skin=ob.data.shape_keys.key_blocks[-1]
    vertices=np.array([v.co[:] for v in skin.data])
    x,y,z=vertices.copy().T
    def gauss(x,w):
        return np.exp(-np.square(x/w))
    vertices[:,0]+=1.85*gauss(x+21,9)*gauss(z+4,11)
    if pressed:
        depth=1.55 if key_x>0 else (3.2 if key_y < -9 else 4.4)
        vertices[:,2]-=depth*gauss(x-key_x,9)*gauss(y-key_y,7)*gauss(z,8)
    else:
        vertices[:,2]-=2.0*gauss(x-key_x-3,9)*gauss(y+3,7)*gauss(z,8)
    # Use one skin over the seams, so no vertex can get caught between
    # adjacent layers of the case. The test below still uses each real mesh.
    hull=bmesh.new()
    for obj in collection.objects:
        if obj.name.startswith(('Back ·','Front surround','Face plate','Cover','Pivot','Charge connector',
                                'Polished perimeter','Panel seat','Case split','Battery release')):
            model=obj.evaluated_get(deps)
            for v in model.data.vertices:
                hull.verts.new(model.matrix_world @ v.co)
    bmesh.ops.convex_hull(hull,input=list(hull.verts))
    hull.normal_update()
    bvh=BVHTree.FromBMesh(hull)
    hull.free()
    for i in np.where((np.abs(x)<26)&(z>-23)&(z<4)&(y>-73))[0]:
        nearest,normal,_,dist=bvh.find_nearest(vertices[i])
        if np.dot(normal,vertices[i]-nearest)<0:
            dist=-dist
        if dist<1:
            vertices[i]+=np.array(normal)*(.17*np.logaddexp(0,(.09-dist)/.17))
    # A polygon spanning a rounded corner may still cut the housing even
    # when its vertices clear it. Project a separating plane per crossing.
    faces=np.array([poly.vertices[:] for poly in ob.data.polygons])
    triangles=np.vstack([faces[:,list(indices)] for indices in [(0,1,2),(0,2,3),(0,1,3),(1,2,3)]])
    for _ in range(5):
        touching=BVHTree.FromPolygons(vertices,triangles,all_triangles=True).overlap(bvh)
        if not touching:
            break
        for index in sorted(set(i%len(faces) for i,_ in touching)):
            ids=faces[index]
            center=vertices[ids].mean(0)
            near,n,_,_=bvh.find_nearest(center)
            depth=(vertices[ids]-near)@n
            vertices[ids]+=np.maximum(.14-depth,0)[:,None]*np.array(n)
    # Switch contact patch. A skin fold bridges the small gap between
    # the button crown and its seat.
    x,y,z=vertices.T
    dr=np.hypot(np.maximum(abs(x-key_x)-3.12,0),y+3.5)
    cap=1.185*np.clip(1.8-dr*.54,0,1)
    if not pressed:
        z[:]+=np.where((z>-.5)&(dr<4),.16*np.logaddexp(0,(cap-z)/.16),0)
    if pressed:
        # Fit the pad over the depressed switch and clear its raised neighbours.
        for cx,cy in [(0,-3.5),(0,-10.6),(0,3.83),(-10.65,-3.5),(10.65,-3.5),
                      (-12,3.83),(12,3.83),(0,-17.91),(12.14,-17.91)]:
            centre=cx==0 and cy==-3.5
            stroke=.45 if (cx,cy)==(key_x,key_y) else 0
            r=np.hypot(np.maximum(abs(x-cx)-(0 if centre else 3.12),0),y-cy)
            patch=(1.32 if centre else 1.21)-stroke
            limit=patch*np.clip(1+(2.7-r)*.65,0,1)
            z[:]+=np.where((z>-.5)&(r<4.3),.12*np.logaddexp(0,(limit-z)/.12),0)
        # The top key sits just under the raised lens and model badge.
        if key_y>0:
            z[:]+=np.where((z>-.5)&(y>5.45),.1*np.logaddexp(0,(.86-z)/.1),0)
    key=ob.shape_key_add(name='Grip · contact with case and switches')
    key.relative_key=skin
    key.data.foreach_set('co',vertices.astype(np.float32).ravel())
    key.value=1

def check(ob,collection,key_name):
    deps=bpy.context.evaluated_depsgraph_get()
    deps.update()
    hand=ob.evaluated_get(deps)
    fingers=['Palm','Thumb','Index','Middle','Ring','Little']
    group_ids={g.index:int(g.name[6]) if g.name.startswith('finger') else 0 for g in hand.vertex_groups}
    mesh=hand.data
    label=np.array([group_ids[max(v.groups,key=lambda g:g.weight).group] if v.groups else 0 for v in mesh.vertices])
    palm=BVHTree.FromObject(ob,deps)
    crossings=palm.overlap(palm)
    between=set()
    for i,j in crossings:
        ga,gb=label[mesh.polygons[i].vertices[0]],label[mesh.polygons[j].vertices[0]]
        if ga and gb and ga!=gb:
            between.add(tuple(sorted([fingers[ga],fingers[gb]])))
    print('Finger crossings',sorted(between),len(crossings))
    if crossings:
        print('Self intersection',mesh.polygons[crossings[0][0]].center[:],mesh.polygons[crossings[0][1]].center[:])
    verts=np.array([v.co[:] for v in mesh.vertices])
    out={}
    closest={name: (1000,'',None) for name in fingers}
    thumb_key=1000
    other_key=3.
    for obj,a,b,other in parts(collection,deps):
        hits=palm.overlap(other)
        if hits:
            groups=sorted(set(fingers[label[mesh.polygons[h[0]].vertices[0]]] for h in hits))
            out[obj.name]=(len(hits),groups)
        for i in np.where(((verts>=a)&(verts<=b)).all(1))[0]:
            name=fingers[label[i]]
            p,normal,_,dist=other.find_nearest(verts[i])
            if dist is None:
                continue
            if name=='Thumb' and obj.name==key_name:
                thumb_key=min(thumb_key,dist)
            if name in fingers[2:] and obj.name.startswith(('Switch ','Enter ','Bar ')):
                other_key=min(other_key,dist)
            if dist<closest[name][0]:
                closest[name]=(round(dist,5),obj.name,tuple(round(t,2) for t in p))
    return dict(overlap_pairs=out,closest_mm=closest,key=key_name,thumb_to_key_mm=round(thumb_key,5),
                finger_crossings=sorted(between),self_intersections=len(crossings),
                other_fingers_key_clearance_capped_at_3mm=round(other_key,4))
