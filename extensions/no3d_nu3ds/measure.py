"""Measurement snapshots; object-axis dimensions and world selection bounds."""
import math
import bpy
import numpy as np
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

# Only filled while the runtime's invalidation handlers are installed. Values
# contain detached vectors and integer IDs, never evaluated RNA or geometry.
_MAX_BOUNDS = 512
_bounds_cache = None


def enable_bounds_cache(enabled):
    global _bounds_cache
    _bounds_cache = {} if enabled else None


def invalidate_bounds(depsgraph=None):
    if not _bounds_cache:
        return
    if depsgraph is None:
        _bounds_cache.clear()
        return
    changed = set()
    try:
        for update in depsgraph.updates:
            # Blender propagates modifier input changes to the evaluated owner.
            # A pure object transform only changes how we project its local box.
            item = update.id.original
            if update.is_updated_geometry or isinstance(item, (bpy.types.Mesh, bpy.types.GeometryNodeTree)):
                changed.add(item.session_uid)
    except (AttributeError, ReferenceError, RuntimeError):
        _bounds_cache.clear()
        return
    if changed:
        for key, (_, dependencies) in list(_bounds_cache.items()):
            if not changed.isdisjoint(dependencies):
                del _bounds_cache[key]


def _point_bounds(points):
    if not points or any(not math.isfinite(x) for v in points for x in v):
        return None
    return extrema(points)


def _mesh_bounds(mesh):
    """Reduce each float32 axis in bulk. A native box can hide interior NaNs."""
    if mesh is None or not mesh.vertices:
        return None
    coords = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    position = mesh.attributes.get('position')
    if position is not None and position.domain == 'POINT' and position.data_type == 'FLOAT_VECTOR':
        position.data.foreach_get('vector', coords)
    else:
        mesh.vertices.foreach_get('co', coords)
    return tuple(Vector(tuple(float(reduce(coords[i::3])) for i in range(3)))
                 for reduce in (np.min, np.max))


def _other_components(geometry):
    return any(getattr(geometry, name, None) is not None
               for name in ('curves', 'pointcloud', 'volume', 'grease_pencil'))


def _mesh_output_bounds(geometry, mesh_only):
    """Return NotImplemented when a mesh box cannot reproduce geometry_points."""
    if mesh_only:
        return _mesh_bounds(geometry.mesh)
    if _other_components(geometry):
        return NotImplemented
    cloud = geometry.instances_pointcloud()
    if cloud is None:
        return _mesh_bounds(geometry.mesh)

    indices = cloud.attributes.get('.reference_index')
    transforms = cloud.attributes.get('instance_transform')
    if not indices or not transforms or len(indices.data) != len(transforms.data):
        return NotImplemented
    refs = geometry.instance_references()
    shared = {}
    endpoints = []
    for index, transform in zip(indices.data, transforms.data):
        i = index.value
        matrix = transform.value
        # mathutils matrix equality has a tolerance. Even a tiny rotation can
        # change the extrema of a large mesh, so require an exact translation.
        if (not 0 <= i < len(refs) or
                tuple(matrix[0][:3]) != (1, 0, 0) or
                tuple(matrix[1][:3]) != (0, 1, 0) or
                tuple(matrix[2][:3]) != (0, 0, 1) or
                tuple(matrix[3]) != (0, 0, 0, 1)):
            return NotImplemented
        if i not in shared:
            ref = refs[i]
            if _other_components(ref) or ref.instances_pointcloud() is not None:
                return NotImplemented
            shared[i] = _mesh_bounds(ref.mesh)
        if shared[i] is not None:
            endpoints.extend(matrix @ point for point in shared[i])
    direct = _mesh_bounds(geometry.mesh)
    if direct is not None:
        endpoints.extend(direct)
    return _point_bounds(endpoints)


def _object_bounds(obj, evaluated, dg, source):
    if obj.type != 'MESH' or source not in {'FINAL', 'MESH'}:
        return _point_bounds(source_points(obj, dg, source))

    key = (dg.as_pointer(), obj.session_uid, obj.data.session_uid, source)
    if _bounds_cache is not None and key in _bounds_cache:
        return _bounds_cache[key][0]

    geometry = evaluated.evaluated_geometry()
    bounds = _mesh_output_bounds(geometry, source == 'MESH')
    if bounds is NotImplemented:
        return _point_bounds(geometry_points(geometry))
    if bounds is None or any(not math.isfinite(x) for point in bounds for x in point):
        return None
    if _bounds_cache is not None:
        dependencies = {obj.session_uid, obj.data.session_uid}
        dependencies.update(m.node_group.session_uid for m in obj.modifiers
                            if m.type == 'NODES' and m.node_group is not None)
        if len(_bounds_cache) >= _MAX_BOUNDS:
            del _bounds_cache[next(iter(_bounds_cache))]
        _bounds_cache[key] = (bounds, dependencies)
    return bounds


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
            e=o
            bounds=_point_bounds([v.co.copy() for v in bmesh.from_edit_mesh(o.data).verts])
        else:
            e=o.evaluated_get(dg)
            bounds=_object_bounds(o,e,dg,getattr(settings,'measurement_source','FINAL'))
        if bounds is None:continue
        lo,hi=bounds;matrix=e.matrix_world.copy();pts=[matrix@v for v in corners(lo,hi)]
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
