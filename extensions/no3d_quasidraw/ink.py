"""Annotation data and non-destructive conversion for Blender 5.3."""
import bpy
from bpy_extras import view3d_utils as view
from mathutils import Vector
from mathutils.geometry import intersect_line_line_2d


def active(scene):
    a = scene.annotation
    if a and 0 <= a.layers.active_index < len(a.layers):
        return a.layers[a.layers.active_index]


def layer_for_draw(scene, size, alpha):
    if not scene.annotation:
        scene.annotation = bpy.data.annotations.new("Annotations")
    layer = active(scene)
    if not layer or layer.annotation_hide or layer.lock or layer.is_ruler:
        layer = scene.annotation.layers.new("QuasiDraw", set_active=True)
        layer.color = (0.18, 0.53, 1.0)
    layer.thickness = size
    layer.annotation_opacity = alpha / 100
    return layer


def frame_at(layer, number):
    if layer.lock_frame and layer.active_frame:
        return layer.active_frame
    return max((f for f in layer.frames if f.frame_number <= number),
               key=lambda f: f.frame_number, default=None)


def add_stroke(frame, points):
    stroke = frame.strokes.new()
    stroke.display_mode = '3DSPACE'
    stroke.points.add(count=len(points))
    stroke.points.foreach_set("co", [v for p in points for v in p])
    return stroke


def project(ctx, p):
    r, v = ctx.region, ctx.region_data
    if ctx.tool_settings.annotation_stroke_placement_view3d == 'SURFACE':
        ray = view.region_2d_to_vector_3d(r, v, p)
        origin = view.region_2d_to_origin_3d(r, v, p)
        hit, location, *_ = ctx.scene.ray_cast(ctx.evaluated_depsgraph_get(), origin, ray)
        if hit:
            return location
    return view.region_2d_to_location_3d(r, v, p, ctx.scene.cursor.location)


def draw(ctx, paths, size, alpha):
    scene = ctx.scene
    layer = layer_for_draw(scene, size, alpha)
    frame = frame_at(layer, scene.frame_current)
    if not frame:
        frame = layer.frames.new(scene.frame_current, active=True)
    for path in paths:
        add_stroke(frame, [project(ctx, p) for p in path])
    scene.annotation.update_tag()


def distance(p, a, b):
    ab = b - a
    t = max(0, min(1, (p-a).dot(ab) / (ab.length_squared or 1)))
    return (p - (a + t * ab)).length


def touches(a, b, p, q, radius):
    return (intersect_line_line_2d(a, b, p, q) is not None or
            min(distance(a, p, q), distance(b, p, q),
                distance(p, a, b), distance(q, a, b)) <= radius)


def targets(ctx):
    """Cache screen projections once for each erase gesture."""
    layer = active(ctx.scene)
    if not layer or layer.lock or layer.annotation_hide or layer.is_ruler:
        return []
    result = []
    # Faded strokes live in native layers because annotation alpha is per layer.
    for l in ctx.scene.annotation.layers:
        if l != layer and not l.info.startswith(layer.info + " · QD "):
            continue
        if l.lock or l.annotation_hide or l.is_ruler:
            continue
        frame = frame_at(l, ctx.scene.frame_current)
        if not frame:
            continue
        for s in frame.strokes:
            if s.display_mode == '3DSPACE':
                pts = [view.location_3d_to_region_2d(ctx.region, ctx.region_data, p.co)
                       for p in s.points]
                result.append((l, frame, s, pts))
    return result


def erase(scene, hits, strength):
    fades = {}
    for layer, frame, stroke, _ in hits:
        if strength < 100:
            key = (layer.info, frame.frame_number)
            if key not in fades:
                fade = scene.annotation.layers.new(active(scene).info + " · QD fade", set_active=False)
                fade.color = layer.color
                fade.thickness = layer.thickness
                fade.show_in_front = layer.show_in_front
                fade.annotation_opacity = layer.annotation_opacity * (1 - strength / 100)
                fades[key] = fade.frames.new(frame.frame_number, active=True)
                following = [f.frame_number for f in layer.frames if f.frame_number > frame.frame_number]
                if following:
                    fade.frames.new(min(following))
            add_stroke(fades[key], [p.co.copy() for p in stroke.points])
        frame.strokes.remove(stroke)
    scene.annotation.update_tag()


def convert(ctx, layer):
    """Preserve world space. Match apparent line width at the conversion view."""
    gp = bpy.data.grease_pencils.new(layer.info)
    mat = bpy.data.materials.new(layer.info + " Ink")
    try:
        bpy.data.materials.create_gpencil_data(mat)
        mat.grease_pencil.color = (*layer.color, 1)
        mat.grease_pencil.show_fill = False
        gp.materials.append(mat)
        dest = gp.layers.new(layer.info, set_active=True)
        dest.opacity = layer.annotation_opacity
        r, v = ctx.region, ctx.region_data
        half = max(1, layer.thickness) / 2
        for frame in layer.frames:
            drawing = dest.frames.new(frame.frame_number).drawing
            strokes = [s for s in frame.strokes if s.points and s.display_mode == '3DSPACE']
            if not strokes:
                continue
            drawing.add_strokes([len(s.points) for s in strokes])
            for source, out in zip(strokes, drawing.strokes):
                for p, q in zip(source.points, out.points):
                    q.position = p.co
                    q.opacity = 1
                    a = view.region_2d_to_location_3d(r, v, (0, 0), p.co)
                    b = view.region_2d_to_location_3d(r, v, (half, 0), p.co)
                    q.radius = max(1e-6, (b-a).length)
            drawing.tag_positions_changed()
        obj = bpy.data.objects.new(layer.info, gp)
        obj.show_in_front = layer.show_in_front
        ctx.collection.objects.link(obj)
        return obj
    except Exception:
        bpy.data.grease_pencils.remove(gp, do_unlink=True)
        bpy.data.materials.remove(mat)
        raise
