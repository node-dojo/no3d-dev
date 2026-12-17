"""Shared Blender user keybindings. Preset and add-on defaults stay native."""
import ast
import difflib
import hashlib
import json
import os
import tempfile
import traceback
import shutil
from pathlib import Path

import bpy
from bl_keymap_utils import io

bl_info = {"name": "No3d Keymaps", "version": (0, 1, 0), "blender": (5, 2, 0),
           "category": "Interface"}
EVENT_DEFAULTS = dict(any=False, shift=0, ctrl=0, alt=0, oskey=0, hyper=0,
                      key_modifier='NONE', direction='ANY', repeat=False)
status = "Choose a shared profile and compare its bindings."


def encode(item, modal):
    props = io._kmi_attrs_or_none(0, item)
    attrs = ast.literal_eval("{" + props + "}") if props else {}
    # Preserve arrays, enum sets and nested RNA properties as native literals.
    return [item.propvalue if modal else item.idname,
            ast.literal_eval(io.kmi_args_as_data(item)), attrs.get("active", True),
            repr(attrs.get("properties", []))]


def current():
    configs = bpy.context.window_manager.keyconfigs
    configs.update()
    maps = {}
    for km in configs.user.keymaps:
        key = json.dumps([km.name, km.space_type, km.region_type, km.is_modal])
        maps[key] = [encode(i, km.is_modal) for i in km.keymap_items]
    return {"format": 1, "blender": list(bpy.app.version[:2]),
            "preset": configs.active.name, "maps": maps}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as out:
        try:
            json.dump(data, out, ensure_ascii=False, sort_keys=True)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            os.unlink(out.name)
            raise
    os.replace(out.name, path)


def digest(data):
    return hashlib.sha256(json.dumps({k: data[k] for k in ("format", "blender", "maps")}, sort_keys=True).encode()).hexdigest()


def changes(actual, wanted):
    for attr in ("format", "blender"):
        if actual[attr] != wanted[attr]:
            raise ValueError(f"Different {attr}: {actual[attr]} / {wanted[attr]}")
    return [k for k in sorted(actual["maps"].keys() | wanted["maps"].keys())
            if actual["maps"].get(k) != wanted["maps"].get(k)]


def apply(actual, wanted):
    configs = bpy.context.window_manager.keyconfigs
    plan = []
    for key in changes(actual, wanted):
        name, space, region, modal = json.loads(key)
        if key not in actual['maps'] or key not in wanted['maps']:
            raise ValueError(f"{name}: keymap availability differs. Check enabled add-ons.")
        old = actual['maps'][key]
        new = wanted['maps'][key]
        km = next(k for k in configs.user.keymaps if
                  (k.name,k.space_type,k.region_type,k.is_modal)==(name,space,region,modal))
        existing_ops = {row[0] for row in old}
        for op, _, _, _ in new:
            if not modal and op not in existing_ops:
                try:
                    namespace, ident = op.split('.')
                    getattr(getattr(bpy.ops, namespace), ident).get_rna_type()
                except (AttributeError, ValueError, KeyError, RuntimeError):
                    raise ValueError(f"{name}: unavailable operator {op}") from None
        plan.append((km, old, new))
    for km, old, new in plan:
        # Preserve Blender's identities for existing default/add-on entries.
        # This makes a changed shortcut override its original on restart.
        km.restore_to_default()
        configs.update()
        old = [encode(item, km.is_modal) for item in km.keymap_items]
        # Match operator + properties in dispatch order, including duplicates.
        identity = lambda row: (row[0], row[3])
        matcher = difflib.SequenceMatcher(None, list(map(identity, old)),
                                          list(map(identity, new)), autojunk=False)
        existing = list(km.keymap_items)
        keep = set()
        matched = set()
        for block in matcher.get_matching_blocks():
            for offset in range(block.size):
                i, j = block.a + offset, block.b + offset
                keep.add(i)
                matched.add(j)
                if old[i] == new[j]:
                    continue
                item = existing[i]
                event = new[j][1]
                item.type = event['type']
                item.value = event['value']
                item.any = False
                for attr, default in EVENT_DEFAULTS.items():
                    if attr != 'any':
                        setattr(item, attr, event.get(attr, default))
                if event.get('any'):
                    item.any = True
                item.active = new[j][2]
        for index, item in enumerate(existing):
            if index not in keep:
                km.keymap_items.remove(item)
        for index, (op, event, active, props) in enumerate(new):
            if index not in matched:
                io.keymap_init_from_data(km, [(op, event, dict(active=active,
                                          properties=ast.literal_eval(props)))], km.is_modal)
    configs.update()
    observed = current()
    differing = changes(observed, wanted)
    if differing:
        names = ", ".join(json.loads(key)[0] for key in differing)
        raise RuntimeError("Blender preserved a different binding order or value in " + names)



def local(name):
    return Path(bpy.utils.user_resource('CONFIG', path='no3d_keymaps', create=True)) / name


def operate(prefs, action):
    global status
    if not prefs.profile:
        raise ValueError("Choose the shared JSON profile first")
    path = Path(bpy.path.abspath(prefs.profile))
    actual = current()
    if action == 'PUBLISH':
        if not prefs.publisher:
            raise ValueError("Only the publisher may write this profile")
        if path.exists():
            previous = json.loads(path.read_text())
            if changes(previous, actual):
                write(path.parent / (path.stem + ".history") / (digest(previous) + ".json"), previous)
        write(path, actual)
        status = "Published " + digest(actual)[:12]
        return
    undo = local('undo.json')
    wanted = json.loads((undo if action == 'UNDO' else path).read_text())
    keys = changes(actual, wanted)
    if action == 'COMPARE':
        details = []
        for key in keys:
            old = [json.dumps(i, sort_keys=True) for i in actual["maps"].get(key, [])]
            new = [json.dumps(i, sort_keys=True) for i in wanted["maps"].get(key, [])]
            details.extend(difflib.unified_diff(old, new, "Local " + key, "Shared " + key,
                                                n=0, lineterm=""))
        local("comparison.txt").write_text("\n".join(details))
        status = ("Differences in " + ", ".join(json.loads(k)[0] for k in keys)
                  if keys else "In sync") + " · " + digest(wanted)[:12]
        return
    if keys:
        if action != 'UNDO':
            disk = Path(bpy.utils.user_resource('CONFIG')) / 'userpref.blend'
            if disk.is_file():
                shutil.copy2(disk, local("before-apply-userpref.blend"))
            write(undo, actual)
        try:
            apply(actual, wanted)
            if 'FINISHED' not in bpy.ops.wm.save_userpref():
                raise RuntimeError("Blender could not save preferences")
        except Exception:
            if changes(current(), actual):
                apply(current(), actual)
            raise
    if action == 'UNDO':
        local('accepted.json').unlink(missing_ok=True)
    else:
        write(local('accepted.json'), {"profile": str(path), "digest": digest(wanted)})
    status = ("Restored " if action == 'UNDO' else "In sync · ") + digest(wanted)[:12]


class WM_OT_no3d_keymaps(bpy.types.Operator):
    bl_idname = "wm.no3d_keymaps"
    bl_label = "Manage No3d Keymaps"
    action: bpy.props.EnumProperty(items=[(x,x.title(),"") for x in
                                          ('PUBLISH','COMPARE','APPLY','UNDO')])

    def invoke(self, context, event):
        if self.action in {'APPLY','UNDO','PUBLISH'}:
            return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        global status
        try:
            operate(context.preferences.addons[__package__].preferences, self.action)
        except Exception as exc:
            status = str(exc)
            traceback.print_exc()
            self.report({'ERROR'}, status)
            return {'CANCELLED'}
        self.report({'INFO'},status)
        return {'FINISHED'}


def startup():
    global status
    addon = bpy.context.preferences.addons.get(__package__)
    if addon and addon.preferences.auto and not addon.preferences.publisher:
        prefs = addon.preferences
        try:
            path = Path(bpy.path.abspath(prefs.profile))
            accepted = json.loads(local('accepted.json').read_text())
            if accepted['profile'] == str(path) and digest(current()) == accepted['digest']:
                if digest(json.loads(path.read_text())) != accepted['digest']:
                    operate(prefs,'APPLY')
            else:
                status = "Local bindings changed. Compare before applying."
        except Exception as exc:
            status = str(exc)


class No3dKeymapPreferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    profile: bpy.props.StringProperty(name="Shared profile", subtype='FILE_PATH',
        default=str(Path.home() / 'Library/Mobile Documents/com~apple~CloudDocs/No3d Dev/Keymaps' /
                    f'Studio-{bpy.app.version[0]}.{bpy.app.version[1]}.json'))
    publisher: bpy.props.BoolProperty(name="Publish from this Mac")
    auto: bpy.props.BoolProperty(name="Apply updates at startup when local bindings match")
    def draw(self, context):
        layout = self.layout
        for attr in ('profile','publisher','auto'):
            layout.prop(self, attr)
        row = layout.row()
        for action in ('COMPARE','PUBLISH' if self.publisher else 'APPLY','UNDO'):
            row.operator('wm.no3d_keymaps',text=action.title()).action=action
        layout.label(text=status)
        if local("comparison.txt").is_file():
            layout.operator("wm.path_open", text="Open binding comparison").filepath = str(local("comparison.txt"))


def register():
    bpy.utils.register_class(No3dKeymapPreferences)
    bpy.utils.register_class(WM_OT_no3d_keymaps)
    bpy.app.timers.register(startup, first_interval=3)


def unregister():
    if bpy.app.timers.is_registered(startup):
        bpy.app.timers.unregister(startup)
    bpy.utils.unregister_class(WM_OT_no3d_keymaps)
    bpy.utils.unregister_class(No3dKeymapPreferences)
