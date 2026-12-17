"""QuasiDraw. A temporary 3D View tool, never a persistent tool switch."""
import math
import bpy
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from . import ink

bl_info = {"name": "QuasiDraw", "author": "No3d Dev", "version": (0, 1, 0),
           "blender": (5, 3, 0), "category": "3D View"}

last_style = None
bindings = []
running = []
brushes = [[3, 100], [14, 100]]
LEFT, RIGHT = 'LEFTMOUSE', 'RIGHTMOUSE'


def convert_layer(op, ctx):
    layer = ink.active(ctx.scene)
    if not layer or layer.is_ruler or not any(
            s.display_mode == '3DSPACE' and len(s.points)
            for f in layer.frames for s in f.strokes):
        op.report({'WARNING'}, "No 3D annotation strokes on the active layer")
        return False
    if any(s.display_mode != '3DSPACE' for f in layer.frames for s in f.strokes):
        op.report({'WARNING'}, "Screen-space strokes remain in the original annotation")
    obj = ink.convert(ctx, layer)
    op.report({'INFO'}, "Created " + obj.name + " · source retained")
    return True


class QUASIDRAW_OT_convert(bpy.types.Operator):
    bl_idname = "quasidraw.convert"
    bl_label = "Convert Active Annotation Layer to Grease Pencil"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, ctx):
        return bool(ctx.area and ctx.area.type == 'VIEW_3D' and ctx.region_data)

    def execute(self, ctx):
        return {'FINISHED'} if convert_layer(self, ctx) else {'CANCELLED'}


def preview(op):
    if bpy.context.region != op.region:
        return
    radius, opacity = brushes[op.button == RIGHT]
    r = radius / 2
    x, y = op.pos
    ring = [(x+r*math.cos(i*math.tau/48), y+r*math.sin(i*math.tau/48)) for i in range(49)]
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    def paint(kind, points, color):
        batch = batch_for_shader(shader, kind, {"pos": points})
        shader.bind()
        shader.uniform_float("color", color)
        batch.draw(shader)
    blend, width = gpu.state.blend_get(), gpu.state.line_width_get()
    try:
        gpu.state.blend_set('ALPHA')
        for path in op.paths:
            if len(path) >= 2:
                gpu.state.line_width_set(brushes[0][0])
                paint('LINE_STRIP', path, (*op.color, brushes[0][1]/100))
        for _, _, _, points in op.hits:
            line = [p for p in points if p is not None]
            if len(line) > 1:
                gpu.state.line_width_set(2)
                paint('LINE_STRIP', line, (1, .2, .1, .8))
        color = (1, .2, .1) if op.button == RIGHT else op.color
        paint('TRI_FAN', ring, (*color, opacity/100))
        for weight, value in [(3, 0), (1, 1)]:
            gpu.state.line_width_set(weight)
            paint('LINE_STRIP', ring, (value, value, value, .85))
    finally:
        gpu.state.line_width_set(width)
        gpu.state.blend_set(blend)


class QUASIDRAW_OT_hold(bpy.types.Operator):
    bl_idname = "quasidraw.hold"
    bl_label = "QuasiDraw · Hold D"
    bl_options = {'UNDO', 'INTERNAL'}

    def invoke(self, ctx, event):
        if not ctx.region_data or ctx.region.type != 'WINDOW' or running or event.is_repeat:
            return {'PASS_THROUGH'}
        self.region, self.area = ctx.region, ctx.area
        self.window = ctx.window
        self.pos = Vector((event.mouse_region_x, event.mouse_region_y))
        global last_style
        layer = ink.active(ctx.scene)
        if layer and not layer.lock and not layer.annotation_hide and not layer.is_ruler:
            style = (ctx.scene.annotation.session_uid, layer.info, layer.thickness, layer.annotation_opacity)
            if style != last_style:
                brushes[0][:] = [max(1, layer.thickness), round(layer.annotation_opacity * 100)]
                last_style = style
            self.color = tuple(layer.color)
        else:
            self.color = (.18, .53, 1.)
        self.button = self.origin = None
        self.paths, self.hits = [], []
        self.f = self.s = self.pending = self.changed = self.resume = False
        self.handler = bpy.types.SpaceView3D.draw_handler_add(preview, (self,), 'WINDOW', 'POST_PIXEL')
        running.append(self)
        self.window.cursor_modal_set('CROSSHAIR')
        ctx.window_manager.modal_handler_add(self)
        self.status()
        return {'RUNNING_MODAL'}

    @property
    def brush(self):
        return brushes[self.button == RIGHT]

    def status(self):
        if self.pending:
            msg = "Convert active annotation layer to Grease Pencil?  Enter confirm · Esc cancel"
        else:
            mode = "Eraser" if self.button == RIGHT else "Smooth" if self.s else "Pen"
            msg = f"{mode} {self.brush[0]} px · {self.brush[1]}%    F size ↔ opacity ↕    S smooth    Alt line    C convert"
        self.area.header_text_set("QuasiDraw   " + msg)
        self.area.tag_redraw()

    def begin(self, ctx, event):
        self.button = event.type
        self.line = event.alt
        self.last = self.pos
        if self.button == RIGHT:
            self.targets = ink.targets(ctx)
        if self.f:
            self.origin = (self.pos, *self.brush)
        elif self.button == LEFT:
            self.paths.append([self.pos])
        else:
            self.sweep()

    def sweep(self):
        for i in range(len(self.targets)-1, -1, -1):
            layer, _, _, points = self.targets[i]
            radius = (self.brush[0] + layer.thickness) / 2
            if any(ink.touches(self.last, self.pos, a, b, radius)
                   for a, b in zip(points, points[1:] or points)
                   if a is not None and b is not None):
                self.hits.append(self.targets.pop(i))

    def move(self):
        if self.origin:
            start, size, opacity = self.origin
            dx, dy = self.pos - start
            limit = 256 if self.button == RIGHT else 10
            self.brush[:] = [max(1, min(limit, round(size + dx/4))),
                             max(1, min(100, round(opacity + dy/2)))]
        elif self.button == LEFT:
            if self.resume:
                self.paths.append([self.last])
                self.resume = False
            path = self.paths[-1]
            if self.line:
                path[1:] = [self.pos]
            else:
                path.append(path[-1].lerp(self.pos, .35) if self.s else self.pos)
        elif self.button == RIGHT:
            self.sweep()
        self.last = self.pos

    def commit(self, ctx):
        global last_style
        if self.paths:
            ink.draw(ctx, self.paths, *brushes[0])
            layer = ink.active(ctx.scene)
            last_style = (ctx.scene.annotation.session_uid, layer.info, layer.thickness, layer.annotation_opacity)
            self.changed = True
        if self.hits:
            ink.erase(ctx.scene, self.hits, brushes[1][1])
            self.changed = True
        self.paths, self.hits, self.targets = [], [], []
        self.button = self.origin = None
        self.resume = False

    def cancel(self, ctx):
        if self in running:
            running.remove(self)
            bpy.types.SpaceView3D.draw_handler_remove(self.handler, 'WINDOW')
            self.window.cursor_modal_restore()
            self.area.header_text_set(None)
            self.area.tag_redraw()

    def stop(self, ctx):
        self.cancel(ctx)
        return {'FINISHED'} if self.changed else {'CANCELLED'}

    def modal(self, ctx, event):
        try:
            return self.handle(ctx, event)
        except Exception:
            self.cancel(ctx)
            raise

    def handle(self, ctx, e):
        t, press = e.type, e.value == 'PRESS'
        if self not in running:
            return {'CANCELLED'}
        if t in {'ESC', 'WINDOW_DEACTIVATE'} or ctx.area != self.area or ctx.region != self.region:
            return self.stop(ctx)
        if self.pending:
            if not press or e.is_repeat:
                return {'RUNNING_MODAL'}
            if t in {'RET', 'NUMPAD_ENTER'}:
                self.changed |= convert_layer(self, ctx)
                return self.stop(ctx)
            return self.stop(ctx) | {'PASS_THROUGH'}
        if t == 'D' and e.value == 'RELEASE':
            self.commit(ctx)
            return self.stop(ctx)
        if e.is_repeat or t.startswith('TIMER'):
            return {'RUNNING_MODAL'}
        if t == 'C' and press and not (e.ctrl or e.oskey or e.alt or e.shift):
            self.commit(ctx)
            self.pending = True
        elif t == 'S':
            self.s = press
        elif t == 'F':
            self.f = press
            if self.button and press:
                self.origin = (self.pos, *self.brush)
            elif self.origin:
                self.origin = None
                self.resume = True
        elif t in {LEFT, RIGHT, 'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            pos = Vector((e.mouse_region_x, e.mouse_region_y))
            if self.button and pos != self.pos:
                self.pos = pos
                self.move()
            self.pos = pos
            if t in {LEFT, RIGHT}:
                if press and not self.button:
                    self.begin(ctx, e)
                elif e.value == 'RELEASE' and self.button == t:
                    self.commit(ctx)
        self.status()
        return {'RUNNING_MODAL'}


class QUASIDRAW_PT_tools(bpy.types.Panel):
    bl_label = "QuasiDraw"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'View'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, ctx):
        for text in ("D · Left draw / Right erase", "F · Size ↔   Opacity ↕", "S · Smooth   Alt · Line"):
            self.layout.label(text=text)
        self.layout.operator("quasidraw.convert", text="Convert active layer", icon='GREASEPENCIL')


classes = (QUASIDRAW_OT_convert, QUASIDRAW_OT_hold, QUASIDRAW_PT_tools)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    config = bpy.context.window_manager.keyconfigs.addon
    if config:
        km = config.keymaps.new(name='3D View', space_type='VIEW_3D')
        bindings.append((km, km.keymap_items.new('quasidraw.hold', 'D', 'PRESS', head=True)))


def unregister():
    for op in list(running):
        op.cancel(bpy.context)
    for km, item in bindings:
        km.keymap_items.remove(item)
    bindings.clear()
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
