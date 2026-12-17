"""NO3D Command Center. Entry points and Blender lifecycle."""

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, CollectionProperty, IntProperty, StringProperty

from . import catalog, header, interface, shortcuts
from .collections import SECTIONS, Shelf, toggle

bl_info = {
    "name": "NO3D Command Center",
    "version": (0, 2, 0),
    "blender": (5, 2, 0),
    "category": "Interface",
    "location": "3D View header, F6, Edit menu or F3 > NO3D Command Center",
}

_shelf = None
_indexes = {}
_keymaps = []
OPEN = "wm.no3d_command_center"


class NO3D_CC_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    library: StringProperty(options={"HIDDEN"})
    inventory: StringProperty(options={"HIDDEN"})

    def draw(self, context):
        layout = self.layout
        layout.label(text="Search NO3D Command Center in Preferences > Keymap to change the launcher.")
        layout.label(text="Pins last this session. Favorites and collections use Blender preferences.")
        layout.label(
            text="Recents compares snapshots taken on open or refresh. The first snapshot sets a baseline."
        )
        layout.operator(OPEN, icon="VIEWZOOM")


def prefs(context):
    return context.preferences.addons[__package__].preferences


def view(context):
    views = context.window_manager.no3d_command_views
    key = str(context.window.as_pointer())
    if key not in views:
        views.add().name = key
    return views[key]


def refresh(context, ui):
    global _shelf
    p = prefs(context)
    if _shelf is None:
        _shelf = Shelf(p)
    idx = catalog.Index(context.window_manager.keyconfigs, context.area.type, context.mode)
    live = {str(w.as_pointer()) for w in context.window_manager.windows}
    for key in _indexes.keys() - live:
        del _indexes[key]
    _indexes[ui.name] = idx
    _shelf.observe(p, idx)
    ui.maps.clear()
    for name in sorted(idx.maps):
        ui.maps.add().name = name
    for name in ["PINS", "FAV", *SECTIONS, *map(str, range(len(_shelf.saved)))]:
        if name not in ui.pages:
            ui.pages.add().name = name
    for sections in idx.sections.values():
        for i, (key, _, _) in enumerate(sections):
            if key not in ui.pages:
                ui.pages.add().name = key
                if i > 0:
                    _shelf.closed.add(key)
    ui.edit = ""
    ui.message = ""
    return idx


class NO3D_CC_OT_center(bpy.types.Operator):
    """Find commands, inspect shortcuts and edit collections"""

    bl_idname = OPEN
    bl_label = "NO3D Command Center"

    def invoke(self, context, event):
        ui = view(context)
        refresh(context, ui)
        ui.query = ""
        ui.listening = False
        ui.scope = set()
        ui.kind = "ALL"
        ui.editing = False
        width = min(1040, max(450, int(context.window.width / context.preferences.system.ui_scale) - 45))
        return context.window_manager.invoke_popup(self, width=width)

    def check(self, context):
        return True

    def execute(self, context):
        return {"FINISHED"}

    def draw(self, context):
        ui = context.window_manager.no3d_command_views.get(str(context.window.as_pointer()))
        if ui and ui.name in _indexes:
            interface.draw(self.layout, _indexes[ui.name], _shelf, ui)


def run_command(context, r):
    args = {}
    if r.stroke:
        _, item = r.resolve(context.window_manager.keyconfigs)
        args = catalog.properties(item.properties)
    category, name = r.op.split(".", 1)
    operator = getattr(getattr(bpy.ops, category), name)
    if not operator.poll("INVOKE_REGION_WIN"):
        raise ValueError(r.title + " is unavailable in this context")
    return operator("INVOKE_REGION_WIN", **args)


def apply_edit(context, ui, index, action):
    previous = index.rows[ui.edit]
    requested = shortcuts.draft(ui)
    shortcuts.change(context, index, ui, action)
    updated = refresh(context, ui)
    if action == "APPLY":
        candidates = [
            r
            for r in updated.by_op[previous.op]
            if r.scope == ui.target
            and r.stroke == requested
            and r.active == ui.enabled
            and (not previous.stroke or r.args == previous.args)
        ]
        if not candidates:
            ui.message = "Blender did not retain this combination. Inspect the updated keymap."
            return
        if ui.adding and all(r.ref in index.rows for r in candidates):
            ui.message = "Blender kept the existing matching assignment."
            return
        if not previous.stroke:
            _shelf.remap(previous.ref, candidates[0].ref)
    elif action == "REMOVE":
        remaining = updated.by_op[previous.op]
        if len(remaining) == 1 and not remaining[0].stroke:
            _shelf.remap(previous.ref, remaining[0].ref)
    ui.message = "Changed native keymap · " + previous.title
    if not context.preferences.use_preferences_save:
        ui.message += " · Save Preferences to keep"


def collect(ui, action, ref, n):
    s = _shelf
    if action == "PIN":
        toggle(s.pins, ref)
        ui.pages["PINS"].page = 0
    elif action == "FAV":
        toggle(s.favorites, ref)
        ui.pages["FAV"].page = 0
    elif action == "SAVE":
        s.create(ui.title)
        ui.title = ""
        ui.tab = "SAVED"
        ui.groups = s.target // interface.GROUPS
        key = str(s.target)
        if key not in ui.pages:
            ui.pages.add().name = key
        ui.pages[key].page = 0
    elif action == "MEMBER":
        toggle(s.saved[n]["refs"], ref)
        s.closed.discard(str(n))
        ui.pages[str(n)].page = 0
    elif action == "TARGET":
        s.target = n
        s.closed.discard(str(n))
    elif action == "CLEAR":
        s.pins.clear()
    elif action == "DELETE":
        s.delete(n)
    elif action == "GATHER":
        if ui.tab == "RECENT":
            refs = [r for ls in s.recent.values() for r in ls]
        elif ui.tab == "FAV":
            refs = s.favorites
        else:
            refs = s.saved[n]["refs"]
        s.pins = list(dict.fromkeys(refs + s.pins))
        ui.pages["PINS"].page = 0
        ui.tab = "PINS"
    elif action in {"UP", "DOWN"}:
        step = 1 if action == "DOWN" else -1
        s.reorder(ui.tab, n, step)
        if ui.tab == "SAVED":
            ui.groups = (n + step) // interface.GROUPS
    elif action == "FOLD":
        s.closed.symmetric_difference_update({ref})


class NO3D_CC_OT_action(bpy.types.Operator):
    bl_idname = "wm.no3d_command_action"
    bl_label = "Command Center"
    bl_options = {"INTERNAL"}  # noqa: RUF012
    action: StringProperty()
    ref: StringProperty()
    arg: IntProperty()
    tip: StringProperty()

    @classmethod
    def description(cls, context, properties):
        return properties.tip or cls.bl_label

    def invoke(self, context, event):
        if self.action == "DELETE":
            return context.window_manager.invoke_confirm(
                self,
                event,
                title="Delete " + _shelf.saved[self.arg]["name"] + "?",
                confirm_text="Delete collection",
            )
        return self.execute(context)

    def execute(self, context):
        ui = view(context)
        index = _indexes[ui.name]
        action = self.action
        ui.message = ""
        try:
            if action == "SCOPE":
                ui.scope = ui.scope ^ {self.ref} if self.ref else set()
                return {"FINISHED"}
            if action == "INSPECT":
                r = index.rows[self.ref]
                ui.message = f"{r.op} · {r.scope} · {r.shortcut or 'Unassigned'}"
                return {"FINISHED"}
            if action == "RUN":
                r = index.rows[self.ref]
                if "CANCELLED" in run_command(context, r):
                    ui.message = "Cancelled · " + r.title
                return {"FINISHED"}
            if action == "REFRESH":
                refresh(context, ui)
                return {"FINISHED"}
            if action in {"EDIT", "ADD"}:
                shortcuts.prepare(ui, index, index.rows[self.ref], action == "ADD")
            elif action == "CLOSE":
                ui.edit = ""
            elif action == "LOOKUP":
                ui.query = shortcuts.draft(ui).label()
                ui.recorded = True
                ui.kind = "ALL"
                ui.scope = set()
            elif action == "MOD":
                setattr(ui, self.ref, "0" if getattr(ui, self.ref) == "1" else "1")
            elif action in {"APPLY", "REMOVE", "RESTORE"}:
                apply_edit(context, ui, index, action)
                index = _indexes[ui.name]
            else:
                collect(ui, action, self.ref, self.arg)
            _shelf.save(prefs(context), index)
        except (
            KeyError,
            ValueError,
            RuntimeError,
            IndexError,
            AttributeError,
            TypeError,
            ReferenceError,
        ) as exc:
            ui.message = str(exc)
            self.report({"WARNING"}, str(exc))
        return {"FINISHED"}


class NO3D_CC_OT_record(bpy.types.Operator):
    """Press the desired combination. Escape cancels recording"""

    bl_idname = "wm.no3d_command_record"
    bl_label = "Record shortcut"
    bl_options = {"INTERNAL"}  # noqa: RUF012
    editing: BoolProperty()

    def invoke(self, context, event):
        ui = view(context)
        ui.listening = True
        ui.message = "Press a shortcut · Esc cancels"
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type in {
            "LEFT_CTRL",
            "RIGHT_CTRL",
            "LEFT_SHIFT",
            "RIGHT_SHIFT",
            "LEFT_ALT",
            "RIGHT_ALT",
            "OSKEY",
            "HYPER",
        }:
            return {"RUNNING_MODAL"}
        if event.type not in {"ESC", "WINDOW_DEACTIVATE"} and (
            event.value != "PRESS" or event.type not in catalog.KEY_NAMES
        ):
            return {"RUNNING_MODAL"}
        ui = view(context)
        ui.listening = False
        ui.message = ""
        if event.type in {"ESC", "WINDOW_DEACTIVATE"}:
            return {"CANCELLED"}
        mods = tuple(int(getattr(event, m, False)) for m in catalog.MODS)
        if self.editing:
            ui.key = event.type
            for mod, value in zip(catalog.MODS, mods):
                setattr(ui, mod, str(value))
        else:
            ui.query = catalog.Stroke(event.type, mods).label()
            ui.recorded = True
            ui.kind = "ALL"
        if context.area:
            context.area.tag_redraw()
        return {"FINISHED"}


def menu(self, context):
    self.layout.separator()
    row = self.layout.row()
    row.operator_context = "INVOKE_DEFAULT"
    row.operator(OPEN, icon="VIEWZOOM")


classes = (
    NO3D_CC_Preferences,
    interface.NO3D_CC_PG_Entry,
    interface.NO3D_CC_PG_View,
    NO3D_CC_OT_action,
    NO3D_CC_OT_record,
    NO3D_CC_OT_center,
)


@persistent
def clear_views(_):
    _indexes.clear()


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.no3d_command_views = CollectionProperty(
        type=interface.NO3D_CC_PG_View, options={"SKIP_SAVE"}
    )
    header.register(OPEN)
    bpy.types.TOPBAR_MT_edit.append(menu)
    bpy.app.handlers.load_post.append(clear_views)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="Window", space_type="EMPTY")
        _keymaps.append((km, km.keymap_items.new(OPEN, "F6", "PRESS")))


def unregister():
    global _shelf
    for km, item in _keymaps:
        try:
            km.keymap_items.remove(item)
        except (ReferenceError, RuntimeError):
            pass
    _keymaps.clear()
    bpy.app.handlers.load_post.remove(clear_views)
    header.unregister()
    bpy.types.TOPBAR_MT_edit.remove(menu)
    del bpy.types.WindowManager.no3d_command_views
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    clear_views(None)
    _shelf = None
