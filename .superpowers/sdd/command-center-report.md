# NO3D Command Center 0.1.0

Implemented in extensions/no3d_commands on feature/command-center. Independent of the shared keymap profile extension. Local Blender 5.3 user_default installation is byte-identical to the package sources. The extension is available to enable. No changes to the user's saved preferences, no feed publish and no reload into open projects.

## Use

Enable NO3D Command Center in Preferences > Add-ons. Open with F6, Edit > NO3D Command Center or F3. The launcher can be changed in Preferences > Keymap. Names inspect, play buttons invoke and shortcut buttons open an editor. Record listens for the next combination. Apply writes a native user keymap change. Disable an inherited item with Enabled, remove a user-created assignment or restore a modified default. If Auto-Save Preferences is off, save preferences to persist edits and bookmarks.

The pin lasts for the session. The heart creates a persistent favorite. Save a set of pins from Current pins. In Saved, use Edit and the pencil on the desired group, then add or remove search results. Saved and Recents have independent disclosure controls and section order. Lists are paginated to keep the popup usable. Recents records additions and changes seen between opens, refreshes and edits, up to 40 per section. First open sets a baseline.

## Verification and limits

- Both Blender 5.2.1 LTS and 5.3.0 passed tests/command_center.sh with disposable profiles. Covers user_default enable, default preset import, fuzzy and reverse lookup, recorder event handling with data-only events, configured operator execution, overlapping and additional bindings, external change detection, restore, remove, disable, restart persistence and cleanup.
- Full tools/check_register.sh on 5.3.0 printed REGISTER_OK. Ruff passed. Blender validated the local ZIP on both versions. SHA-256 d36fee9aae2d3e463a92554afdd2750f25d54f2bc5645b66924785a6addc4eea.
- A separate background probe constructed native layouts in an unshown menu. Its intentionally unfinished menu caused allocation warnings at process exit. No menu is allocated this way in the extension. The ordinary integration tests use no UI windows.
- Early popup feasibility probes launched test windows with copied preferences. Those interrupted desktop focus, so testing switched to background processes only. The final popup's physical focus, sizing, event capture and invocation from a live workspace still need interactive review.
- Scope ranking and overlap warnings are heuristic. Actual dispatch depends on Blender's active tool, region, mode, polling and event handlers. Modal actions are reference-only. Equivalent bindings use occurrence order to distinguish repeated instances, so externally reordering or deleting identical variants can change which occurrence a bookmark follows.
