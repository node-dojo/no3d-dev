"""Build the discovery tabs from public RNA metadata and the user's live keymap."""

from collections import defaultdict

import bpy

PACKAGES = {
    "no3d_cad_wip": "Modeling",
    "no3d_asset_developer": "Asset Developer",
    "no3d_nu3ds": "HUD Overlays",
    "no3d_camera_utilities": "Camera Utilities",
    "no3d_vse": "Video Sequence Editor",
    "no3d_commands": "Command Center",
    "no3d_keymaps": "Keymaps",
    "no3d_tools": "NO3D Tools",
    "no3d_index": "Index",
    "agent_bridge": "Agent Bridge",
    "send_nodes": "Send Nodes",
}
# These modules register shortcuts on Blender operators, which do not report
# the registering extension. Match only observed assignments in the add-on map.
NATIVE = {
    ("Object Mode", "view3d.view_selected", "F"): "no3d_asset_developer",
    ("Sequencer", "sequencer.delete", "DEL"): "no3d_vse",
    ("Sequencer", "sequencer.delete", "BACK_SPACE"): "no3d_vse",
}
HOLDS = {
    "wm.nu3ds_peek": "Object Mode · release to hide dimensions",
    "view3d.nu3ds_temporary_hide": "Release to restore the HUD",
    "no3d_vse.preview_axis_hold": "Move to scrub · Shift for precision · release to stop",
}
ANNOTATION = {
    "DRAW": "draw",
    "DRAW_STRAIGHT": "draw a straight line",
    "DRAW_POLY": "draw a polyline",
    "ERASER": "erase",
}
MOUSE = {"LEFTMOUSE": "left", "RIGHTMOUSE": "right", "MIDDLEMOUSE": "middle"}
GESTURE_ORDER = [
    "Draw and erase",
    "Hold and release",
    "Hold a key + click or press",
    "Double-click",
    "Drag",
    "On release",
]
TABS = ("GESTURES", "DEV")


def owner(op, props):
    if op in {"wm.call_menu", "wm.call_menu_pie", "wm.call_panel"}:
        cls = getattr(bpy.types, props.get("name", ""), None)
    else:
        category, _, name = op.partition(".")
        cls = bpy.types.Operator.bl_rna_get_subclass_py(category.upper() + "_OT_" + name)
    module = getattr(cls, "__module__", "") or ""
    parts = module.split(".")
    package = parts[2] if len(parts) > 2 and parts[0] == "bl_ext" else parts[0]
    if package in PACKAGES or package.startswith("no3d_"):
        return package
    if op.startswith(("no3d.", "no3d_")) or ".no3d_" in op or "nu3ds_" in op:
        return "Other NO3D"
    return ""


def native_bindings(configs):
    installed = {a.module.split(".")[-1] for a in bpy.context.preferences.addons}
    addon = configs.addon
    if not addon:
        return set()
    return {
        (km.name, i.idname, i.type)
        for km in addon.keymaps
        for i in km.keymap_items
        if NATIVE.get((km.name, i.idname, i.type)) in installed
        and not i.any
        and not any((i.ctrl, i.alt, i.shift, i.oskey, i.hyper))
        and i.value == "PRESS"
    }


def gesture(r, key_names):
    s = r.stroke
    if not s or r.modal or r.missing or not r.active:
        return None
    if s.extra != "NONE":
        held = key_names.get(s.extra) or s.extra
        mods = [name for name, v in zip(("Ctrl", "Alt", "Shift", "Cmd", "Hyper"), s.mods) if v == 1]
        hold = "Hold " + " + ".join([*mods, held])
        if r.op == "gpencil.annotate" and s.key in MOUSE:
            action = "click" if r.mode == "DRAW_POLY" else "drag"
            return (
                "Draw and erase",
                f"{hold} · {MOUSE[s.key]}-{action} to {ANNOTATION.get(r.mode, 'annotate')}",
            )
        action = {"DOUBLE_CLICK": "double-click", "CLICK_DRAG": "drag", "RELEASE": "release"}.get(
            s.value, "click" if s.key in MOUSE else "press"
        )
        return "Hold a key + click or press", f"{hold} · {action} {key_names.get(s.key) or s.key}"
    if r.op in HOLDS and s.value == "PRESS":
        return "Hold and release", f"Hold {r.shortcut} · {HOLDS[r.op]}"
    group = {"DOUBLE_CLICK": "Double-click", "CLICK_DRAG": "Drag", "RELEASE": "On release"}.get(s.value)
    if group:
        direction = "" if s.direction == "ANY" else " · " + s.direction.lower().replace("_", " ")
        return group, group + " · " + s.label() + direction
    return None


def build(rows, configs, key_names):
    native = native_bindings(configs)
    group = {tab: defaultdict(list) for tab in TABS}
    hints = {}
    for r in rows:
        if not r.stroke or r.modal:
            continue
        entry = gesture(r, key_names)
        if entry:
            category, hints[r.ref] = entry
            group["GESTURES"][category].append(r.ref)
        package = r.package
        combo = (r.scope, r.op, r.stroke.key)
        if not package and combo in native and r.stroke.value == "PRESS" and not any(r.stroke.mods):
            package = NATIVE[combo]
        if package:
            label = PACKAGES.get(package, package.removeprefix("no3d_").replace("_", " ").title())
            group["DEV"][label].append(r.ref)
    sections = {}
    for tab, groups in group.items():
        order = (
            GESTURE_ORDER
            if tab == "GESTURES"
            else sorted(groups, key=lambda name: (name not in {"Modeling", "Asset Developer"}, name))
        )
        sections[tab] = [(tab + ":" + label, label, groups[label]) for label in order if label in groups]
    return sections, hints
