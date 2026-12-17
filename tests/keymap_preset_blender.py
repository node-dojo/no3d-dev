"""Run with blender -b --factory-startup --python-exit-code 1 --python <this file>."""

import ast
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
from bl_keymap_utils import io

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from keymap_preset import clean, export_clean


def test_preserve_variants():
    event = {"type": "A", "value": "PRESS"}
    item = ("wm.call_menu", event, {"properties": [("name", "Menu_É")]})
    variants = [
        item,
        ("wm.call_menu", event, {"properties": [("name", "Menu_B")]}),
        ("wm.call_menu", event, {"active": False}),
        ("wm.call_menu", dict(event, repeat=True), item[2]),
        ("wm.call_menu", dict(event, shift=True), item[2]),
        ("wm.call_menu", dict(event, value="RELEASE"), item[2]),
        ("wm.call_menu", dict(event, key_modifier="D"), item[2]),
        ("wm.search_menu", event, None),
    ]
    data = [
        ("Window", {}, {"items": variants + [item]}),
        ("Mesh", {}, {"items": [item]}),
    ]
    source = f"keyconfig_data = {data!r}\nraise RuntimeError()\n".encode()
    output, count = clean(source)
    assert count == 1
    assert clean(output) == (output, 0)
    assert output.endswith(b"raise RuntimeError()\n")
    expected = [("Window", {}, {"items": variants}), data[1]]
    assert ast.literal_eval(ast.parse(output).body[0].value) == expected


def test_round_trips():
    wm = bpy.context.window_manager
    kc = wm.keyconfigs
    addon = kc.addon.keymaps.new(name="Window")
    addon.keymap_items.new("wm.search_menu", "F18", "PRESS")
    kc.update()
    kc.user.keymaps["Window"].keymap_items.new("wm.search_menu", "F16", "PRESS")
    kc.update()
    with TemporaryDirectory() as folder:
        for step, all_maps in enumerate((False, False, True, True)):
            path = Path(folder) / f"test-{step}.py"
            assert export_clean(wm, path, all_keymaps=all_maps) >= 1
            source = path.read_bytes()
            assert clean(source) == (source, 0)
            data = ast.literal_eval(ast.parse(source).body[1].value)
            rows = next(g["items"] for k, _, g in data if k == "Window")
            events = [event["type"] for op, event, _ in rows if op == "wm.search_menu"]
            assert "F18" not in events and events.count("F16") == 1
            kc.active = io.keyconfig_import_from_data(
                path.stem, data, keyconfig_version=None
            )
            kc.update()
            keys = [
                i.type
                for i in kc.user.keymaps["Window"].keymap_items
                if i.idname == "wm.search_menu"
            ]
            assert keys.count("F18") == keys.count("F16") == 1


test_preserve_variants()
test_round_trips()
print("KEYMAP_PRESET_OK")
