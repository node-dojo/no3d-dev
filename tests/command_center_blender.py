"""Run via command_center.sh, with disposable profiles and no UI windows."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import addon_utils
import bpy
from bl_keymap_utils import io

assert bpy.app.background
assert (
    Path(bpy.utils.user_resource("CONFIG")).resolve() == Path(os.environ["BLENDER_USER_CONFIG"]).resolve()
)
phase = os.environ["COMMAND_CENTER_PHASE"]
module = "bl_ext.user_default.no3d_commands"
c = bpy.context
kc = c.window_manager.keyconfigs
# Background Blender omits most of the GUI preset. Load the same shipped keymap data.
sys.path.insert(0, bpy.utils.system_resource("SCRIPTS", path="presets/keyconfig"))
from keymap_data import blender_default

io.keyconfig_init_from_data(kc.default, blender_default.generate_keymaps(blender_default.Params()))
# Repeated preset rows must stay editable without masquerading as conflicts.
for _ in range(2):
    kc.default.keymaps["Window"].keymap_items.new("wm.search_menu", "F16", "PRESS")
if phase == "author":
    cc = addon_utils.enable(module, default_set=True)
else:
    cc = sys.modules[module]
kc.update()
area = next(a for a in c.screen.areas if a.type == "VIEW_3D")
region = next(r for r in area.regions if r.type == "WINDOW")


class WM_OT_cc_test(bpy.types.Operator):
    bl_idname = "wm.cc_test"
    bl_label = "Center test command"
    value: bpy.props.IntProperty()

    def execute(self, context):
        results.append((context.area.type, self.value))
        return {"FINISHED"}


results = []


def check_header():
    calls = []

    class Trace:
        def __getattr__(self, name):
            def record(*args, **kwargs):
                if name == "operator":
                    calls.append((args[0], kwargs.get("icon"), self.__dict__.get("operator_context")))
                if name == "popover":
                    calls.append(kwargs.get("panel"))
                return Trace()

            return record

    callbacks, draw, original = cc.header._hook
    assert callbacks.count(draw) == 1 and original not in callbacks
    with c.temp_override(area=area, region=next(r for r in area.regions if r.type == "HEADER")):
        draw(SimpleNamespace(layout=Trace()), c)
    button = (cc.OPEN, "KEY_COMMAND", "INVOKE_REGION_WIN")
    assert calls.count(button) == 1 and calls[calls.index(button) + 1] == cc.header.ANCHOR
    return callbacks, draw, original


callbacks, draw, original = check_header()


def action(name, ref="", arg=0):
    assert bpy.ops.wm.no3d_command_action(action=name, ref=ref, arg=arg) == {"FINISHED"}
    assert not ui.message or ui.message.startswith("Changed native"), ui.message
    return cc._indexes[ui.name]


def binding():
    return next(
        i
        for i in kc.user.keymaps["Mesh"].keymap_items
        if i.idname == "mesh.bevel" and i.properties.affect == "EDGES" and not i.is_user_defined
    )


with c.temp_override(area=area, region=region):
    ui = cc.view(c)
    index = cc.refresh(c, ui)
    shelf = cc._shelf
    assert len(index.rows) > 3000
    launch = [k for k in kc.user.keymaps["Window"].keymap_items if k.idname == cc.OPEN]
    assert len(launch) == 1 and launch[0].type == "F6"
    assert len(index.search("F16", set(), "COPIES", True)) == 2
    only = index.search("F16", set(), "ALL", True)
    assert len(only) == 1 and only[0] not in index.conflicts
    dev = {label: refs for _, label, refs in index.sections["DEV"]}
    assert index.rows[dev["Command Center"][0]].op == cc.OPEN
    gestures = {label: refs for _, label, refs in index.sections["GESTURES"]}
    assert any("Hold D · left-drag to draw" in index.hints[ref] for ref in gestures["Draw and erase"])
    assert any("right-drag to erase" in index.hints[ref] for ref in gestures["Draw and erase"])
    assert len(set(index.search("hold d", set(), "ALL")) & set(gestures["Draw and erase"])) >= 2
    edge, vertex = index.by_op["mesh.bevel"][:2]
    assert edge.args != vertex.args
    if phase == "author":
        assert all(not v for v in shelf.recent.values())
        shelf.recent["bindings"] = [edge.ref, vertex.ref, edge.ref]
        shelf.recent["modified"] = [edge.ref]
        shelf.observe(cc.prefs(c), index)
        assert shelf.recent["bindings"] == [vertex.ref] and shelf.recent["modified"] == [edge.ref]
        assert {edge.ref, vertex.ref} <= set(index.search("bvl", set(), "ALL"))
        assert edge.ref in index.search("ctrl+b", set(), "ALL")
        assert vertex.ref in index.search("⌃⇧B", set(), "ALL")
        assert edge.ref not in index.search("shift ctrl b", set(), "ALL")
        assert edge.ref not in index.search("B", set(), "ALL", True)
        ui.page = 5
        action("SCOPE", "MESH")
        assert ui.scope == {"MESH"} and ui.page == 0
        mesh = set(index.search("", ui.scope, "ALL"))
        assert edge.ref in mesh
        action("SCOPE", "NODE")
        nodes = set(index.search("", {"NODE"}, "ALL"))
        assert nodes and mesh.isdisjoint(nodes)
        assert set(index.search("", ui.scope, "ALL")) == mesh | nodes
        action("SCOPE", "MESH")
        assert ui.scope == {"NODE"}
        action("SCOPE", "NODE")
        assert not ui.scope
        action("SCOPE", "OBJECT")
        action("SCOPE", "UV")
        assert ui.scope == {"OBJECT", "UV"}
        assert all(index.search("", {key}, "ALL") for key in ui.scope)
        action("SCOPE")
        assert not ui.scope
        assert vertex.ref not in index.conflicts
        assert binding().type == "B"
        # Exercise the recorder without generating any desktop input.
        record = cc.NO3D_CC_OT_record.modal
        event = SimpleNamespace(type="B", value="PRESS", ctrl=True, shift=True)
        assert record(SimpleNamespace(editing=False), c, event) == {"FINISHED"}
        assert ui.recorded and vertex.ref in index.search(ui.query, set(), "ALL", True)
        ui.query = "bvl"
        assert not ui.recorded
        action("EDIT", edge.ref)
        assert record(SimpleNamespace(editing=True), c, event) == {"FINISHED"}
        assert cc.shortcuts.draft(ui) == vertex.stroke
        assert binding().shift == 0
        action("CLOSE")
        action("FAV", edge.ref)
        action("PIN", edge.ref)
        ui.title = "Edges"
        action("SAVE")
        action("CLEAR")
        action("PIN", vertex.ref)
        ui.title = "Vertices"
        action("SAVE")
        action("UP", arg=1)
        action("FOLD", "1")
        assert "1" in shelf.closed
        ui.tab = "RECENT"
        action("UP", arg=2)
        action("UP", arg=1)
        action("EDIT", edge.ref)
        ui.key = "F18"
        action("CLOSE")
        assert binding().type == "B"
        action("EDIT", edge.ref)
        ui.enabled = False
        index = action("APPLY")
        assert not binding().active and edge.ref in index.search("", set(), "DISABLED")
        action("EDIT", edge.ref)
        action("RESTORE")
        assert binding().active
        action("ADD", edge.ref)
        ui.shift = "1"
        index = action("APPLY")
        assert vertex.ref in index.conflicts
        extra = next(r for r in index.by_op[edge.op] if r.custom)
        action("EDIT", extra.ref)
        index = action("REMOVE")
        assert vertex.ref not in index.conflicts
        bpy.utils.register_class(WM_OT_cc_test)
        index = action("REFRESH")
        new = index.by_op["wm.cc_test"][0]
        assert new.ref in shelf.recent["operators"]
        assert new.ref in index.search("wm.cc_test", set(), "FREE")
        action("PIN", new.ref)
        action("EDIT", new.ref)
        ui.target = "Window"
        ui.key = "F17"
        index = action("APPLY")
        custom = index.by_op[new.op][0]
        assert custom.custom and custom.ref in shelf.pins and custom.ref in shelf.recent["bindings"]
        action("EDIT", custom.ref)
        ui.key = "F15"
        index = action("APPLY")
        assert custom.ref in shelf.recent["modified"] and custom.ref not in shelf.recent["bindings"]
        custom = index.rows[custom.ref]
        _, item = custom.resolve(kc)
        item.properties.value = 42
        try:
            custom.resolve(kc)
        except ValueError:
            pass
        else:
            raise AssertionError("Stale shortcut resolved")
        index = action("REFRESH")
        custom = index.by_op[new.op][0]
        action("RUN", custom.ref)
        assert results == [("VIEW_3D", 42)], results
        action("EDIT", custom.ref)
        action("REMOVE")
        bpy.utils.unregister_class(WM_OT_cc_test)
        action("EDIT", edge.ref)
        ui.key = "F18"
        index = action("APPLY")
        assert edge.ref in shelf.recent["modified"]
        assert binding().type == "F18"
        assert bpy.ops.wm.save_userpref() == {"FINISHED"}
    else:
        assert binding().type == "F18", binding().type
        assert not shelf.pins
        assert shelf.favorites == [edge.ref]
        assert [s["name"] for s in shelf.saved] == ["Vertices", "Edges"]
        assert next(iter(shelf.recent)) == "modified"
        assert edge.ref in shelf.recent["modified"]
        ui.tab = "SAVED"
        action("GATHER", arg=0)
        assert shelf.pins == [vertex.ref]
        action("EDIT", edge.ref)
        action("RESTORE")
        assert binding().type == "B"
        addon_utils.disable(module, default_set=True)
        assert draw not in callbacks and callbacks.count(original) == 1
        kc.update()
        assert not hasattr(bpy.types.WindowManager, "no3d_command_views")
        assert not any(i.idname == cc.OPEN for i in kc.user.keymaps["Window"].keymap_items)
    print("COMMAND_CENTER_OK", bpy.app.version_string, phase)
