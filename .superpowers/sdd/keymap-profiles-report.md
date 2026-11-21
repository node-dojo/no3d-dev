# Keymap profiles
Implemented No3d Keymaps as an independent Blender extension. Publish stores a revision of the active user key configuration. Compare reads current effective maps, including dispatch order, modal bindings, operator properties, disabled entries and registered add-on items. Apply uses native overrides and verifies the result before saving preferences. Undo restores the previous effective bindings. Automatic startup updates require an accepted revision and a matching local fingerprint.

Blender 5.2.1 native preset import retained the add-on's original F17 binding alongside its F18 override. The extension's two-profile GUI test preserved the add-on override without duplication, a changed binding, disabled and deleted bindings, and an added binding. Restart verification and post-undo restart verification passed on 5.2.1 and 5.3.0. The full repository registration check passed.

Profiles are per Blender major/minor. Source and follower can use differently named keymap presets. Operator availability and keymap identity differences can prevent applying a revision. Physical shortcut dispatch is outside the automated test.
