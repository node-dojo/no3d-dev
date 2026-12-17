# MacBook-Keymap cleanup

The active Blender 5.3 preset contained 7,642 rows in 290 maps. The November 5.2 copy already had the same 3,279 exact repeats. Blender exports the merged user keymaps, including add-on defaults. On the next load the add-ons register those defaults again. In isolated Blender 5.3, four native export and import cycles produced 1, 2, 3 and 4 copies of a single add-on shortcut. This reproduces the mechanism. The historical sequence of exports is unknown.

The installed preset keeps 4,151 rows. Removed 3,279 exact repeats and 212 additional captured defaults verified against the configured and loaded add-on layers. Matching included map identity, event data, enabled state, repeat and typed nested operator properties. Six Sequencer rows with different loaded behavior were retained. The stored version and native importer are unchanged. The backup is in the local workstation-alignment keymap backup directory under command-center-20261216-1931.

The Study Captures bridge confirmed all 4,306 distinct effective bindings in the same priority order, with no duplicate rows. Two pins, all three recent entries, F6, both user-defined assignments and the Tab override survived. The two enabled Save & Reload extensions register the same operator and shortcut. Removed the redundant NO3D keymap item for this session, leaving the binding attached to the active operator provider. It can recur after restart while both extensions remain enabled. No forced preferences save, scene save or changes in other running instances.

The isolated Blender 5.3 importer loaded all 290 maps and 4,151 entries. Factory startup reported only property warnings already present with the old file. The helper and round-trip regression passed in Blender 5.2.1 and 5.3.0. Recleaning the installed preset reproduced identical bytes. A fresh standard full export from the live instance included 223 add-on defaults. The clean export excluded them all, preserving the combined preset and effective bindings with the same add-ons.

## Future exports

Use the helper in the intended Blender instance with a fresh destination. It leaves Blender's built-in exporter unchanged. Keep the same add-ons enabled when using the export. For a preset on disk, the standalone Python command in the module docstring removes only exact repeats.

```python
import bpy
import runpy
from pathlib import Path

tools = runpy.run_path(str(repo_root / "tools" / "keymap_preset.py"))
tools["export_clean"](bpy.context.window_manager, Path.home() / "MacBook-Keymap-clean.py")
```

Set `repo_root` to the checkout's Path before running.
