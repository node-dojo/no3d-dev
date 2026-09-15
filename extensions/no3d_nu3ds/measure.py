"""Measurement snapshots; object-axis dimensions and world selection bounds."""
import math
import bpy
from mathutils import Vector, Matrix

SUPPORTED={'MESH','CURVE','SURFACE','FONT','META','CURVES'}
EDGES=[(i,i^(1<<a),a) for i in range(8) for a in range(3) if not i&(1<<a)]

def corners(low,high):
    return [Vector(tuple(high[a] if i&(1<<a) else low[a] for a in range(3))) for i in range(8)]

def extrema(points):
    return Vector(tuple(min(p[a] for p in points) for a in range(3))),Vector(tuple(max(p[a] for p in points) for a in range(3)))


def geometry_points(geometry, matrix=None, mesh_only=False, depth=0):
    """Bounds samples in owner space; recurse without realizing user geometry."""
    if depth>64:raise ValueError('Instance nesting exceeds measurement limit')
    matrix=matrix if matrix is not None else Matrix.Identity(4)
    result=[]
    mesh=geometry.mesh
    if mesh is not None:result.extend(matrix@v.co for v in mesh.vertices)
    if not mesh_only:
        curves=geometry.curves
        if curves is not None:
            result.extend(matrix@p.position for p in curves.points)
            # Include Bezier handles: conservative control hull, never under-bound.
            for name in ('handle_left','handle_right'):
                attr=curves.attributes.get(name)
                if attr:result.extend(matrix@v.vector for v in attr.data)
        cloud=geometry.pointcloud
        if cloud is not None:result.extend(matrix@p.co for p in cloud.points)
        cloud=geometry.instances_pointcloud()
        if cloud is not None:
            refs=geometry.instance_references()
            indices=cloud.attributes.get('.reference_index')
            transforms=cloud.attributes.get('instance_transform')
            if indices and transforms:
                for index,transform in zip(indices.data,transforms.data):
                    if 0<=index.value<len(refs):result.extend(geometry_points(refs[index.value],matrix@transform.value,False,depth+1))
    return result

def source_points(obj,dg,source):
    if source=='ORIGINAL':
        if obj.type=='MESH':return [v.co.copy() for v in obj.data.vertices]
        if obj.type=='CURVES':return [p.position.copy() for p in obj.data.points]
        if obj.type=='CURVE':
            return [p.co.copy() for spline in obj.data.splines for p in spline.bezier_points]+[Vector(p.co[:3]) for spline in obj.data.splines for p in spline.points]
        return [Vector(v) for v in obj.bound_box]
    return geometry_points(obj.evaluated_get(dg).evaluated_geometry(),mesh_only=source=='MESH')

def snapshot(context,settings,edit_mesh=False):
    editing=edit_mesh and context.mode=='EDIT_MESH'
    if context.mode!='OBJECT' and not editing:return None
    active=context.active_object
    objects=list(context.objects_in_mode if editing else context.selected_objects) if settings.target=='SELECTION' else ([active] if active else [])
    objects=[o for o in objects if o.type in SUPPORTED and o.visible_get(view_layer=context.view_layer,viewport=context.space_data)]
    if not objects:return None
    dg=context.evaluated_depsgraph_get();world=[];evaluated=[]
    for o in objects:
        if editing:
            if o.type!='MESH' or not o.data.is_editmode:continue
            import bmesh
            e=o;bb=[v.co.copy() for v in bmesh.from_edit_mesh(o.data).verts]
            if not bb:continue
        else:
            e=o.evaluated_get(dg);bb=source_points(o,dg,getattr(settings,'measurement_source','FINAL'))
            if not bb:continue
        if any(not math.isfinite(x) for v in bb for x in v):continue
        lo,hi=extrema(bb);matrix=e.matrix_world.copy();pts=[matrix@v for v in corners(lo,hi)]
        world.extend(pts);evaluated.append((o,lo,hi,matrix,pts))
    if not world:return None
    low,high=extrema(world);warning='Editable base mesh' if editing else ''
    if settings.target=='SELECTION':
        points=corners(low,high);dims=high-low;name=f'Selection · {len(evaluated)} objects / World';scale=None
    else:
        o,lo,hi,matrix,points=evaluated[0]
        dims=Vector(tuple((hi[a]-lo[a])*matrix.to_3x3().col[a].length for a in range(3)))
        columns=[matrix.to_3x3().col[a].normalized() for a in range(3)]
        if any(abs(columns[a].dot(columns[b]))>1e-4 for a,b in [(0,1),(1,2),(0,2)]):warning='Sheared axes: edge lengths'
        name=o.name+' · Object axes';scale=tuple(o.scale)
    return dict(points=points,dims=dims,name=name,scale=scale,low=low,high=high,warning=warning)

def meters_per_unit(scene):
    return scene.unit_settings.scale_length if scene.unit_settings.system!='NONE' else None

def format_length(value,scene,settings):
    scale=meters_per_unit(scene)
    if scale is None:return f'{value:.{settings.precision}f} BU'
    unit=settings.units
    if unit=='SCENE':
        unit={'MILLIMETERS':'MM','CENTIMETERS':'CM','METERS':'M','INCHES':'IN','FEET':'FT'}.get(scene.unit_settings.length_unit)
        if unit is None:unit='FT' if scene.unit_settings.system=='IMPERIAL' else ('MM' if scale<=.01 else 'M')
    factor,suffix={'MM':(1000,'mm'),'CM':(100,'cm'),'M':(1,'m'),'IN':(1/.0254,'in'),'FT':(1/.3048,'ft')}[unit]
    return f'{value*scale*factor:.{settings.precision}f} {suffix}'

def plate(snapshot,scene,settings):
    scale=meters_per_unit(scene)
    if scale is None:return None
    size=Vector(settings.bed_dimensions)*(.001/scale)
    if settings.bed_at_origin:
        bottom=Vector((-size.x/2,-size.y/2,0));top=bottom+size
        # No target is a neutral plate, not an out-of-bounds measurement.
        tolerance=max(size)*1e-6  # Scene-unit conversion must not reject boundary contact.
        fits=None if snapshot is None else all(snapshot['low'][a]>=bottom[a]-tolerance and snapshot['high'][a]<=top[a]+tolerance for a in range(3))
    else:
        if snapshot is None:return None
        lo,hi=snapshot['low'],snapshot['high'];center=(lo+hi)*.5
        bottom=Vector((center.x-size.x/2,center.y-size.y/2,lo.z));top=bottom+size
        fits=all(hi[a]-lo[a]<=size[a]+1e-6 for a in range(3))
    return dict(points=corners(bottom,top),fits=fits)


def dimension_values(data, scene, settings):
    return tuple(format_length(value, scene, settings) for value in data['dims'])


def edit_edges(context,settings,moving):
    """Native eligibility: selected edges, plus selected-vertex neighbors in transforms."""
    if context.mode!='EDIT_MESH':return []
    import bmesh
    result=[]
    for obj in context.objects_in_mode:
        if obj.type!='MESH' or not obj.visible_get(view_layer=context.view_layer,viewport=context.space_data):continue
        bm=bmesh.from_edit_mesh(obj.data);matrix=obj.matrix_world
        for edge in bm.edges:
            if edge.hide or not (edge.select or (moving and any(v.select for v in edge.verts))):continue
            a,b=(v.co.copy() for v in edge.verts);wa,wb=matrix@a,matrix@b
            length=(wb-wa).length if settings.edit_edge_space=='WORLD' else (b-a).length
            result.append((wa,wb,length))
    return result
