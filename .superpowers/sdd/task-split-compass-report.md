# Split Compass · 2026-12-15

Modeling 1.0.16 and Nu3ds 0.6.6 are installed locally on Mac Studio for Blender 5.2 and 5.3. The Studio 5.3 session on port 9876 was refreshed in place. Its document, unsaved state, active object, selection, mode, node names and labels, mesh attribute descriptors, attribute drafts, HUD working settings, handler count and keymaps matched the pre-update snapshot. No file save or public release.

## Implementation and review

- Adopted Blender's native pie, lists, controls and number dialogs after Joe's direction. The pie closes on an action. Keep open provides a scrollable native popup for repeated operations. The right-hand list filters to the active mesh and one domain. The active attribute and the mesh selection are independent. Blender retains the original Object Mode pie.
- The HUD displays all visible editable values, honoring overlays and X-ray. The readout uses the NO3D paper, ink and yellow palette with the existing HUD font. Opening the pie requests a 2.5-second preview. Inspect provides a pointer readout until click or Esc. Pin follows a compatible active attribute until unpinned or the editing context ends.
- Geometry is cached in the viewport with no per-element labels. Depth-aware inspection samples at most one depth pixel per pointer/view change. Empty edge measurements skip depth capture. Idle command and measurement tracking take the fast path. Timers persist through file loading and state resets separately.

## Checks

- Both Blender 5.2.1 and 5.3.0 returned REGISTER_OK for all extensions and passed 13 Blender test scripts each. These covered the new cross-extension test, existing attributes, conversions, undo, node wiring, Object Mode, pies, activity, commands, preferences, measurement sources and origin plate. Checked installed files byte-for-byte against both extension archives.
- In normal-preference disposable Blender windows, the native shortcut opened the Edit Mode pie. The installed 5.3 interaction test added Outer rim, going from 7 to 115 faces, keeping Vent slots active. Undo restored 7. In the native popup, Option returned 115 to 7 and Shift across two masks selected 173. Inspected a Float at 0.7115385 and checked point, edge, face and X-ray views. Exiting Edit Mode removed the pinned overlay. Fresh launches on both versions verified timed dismissal after loading a file.
- On a 32,761-point grid, the final installed 5.3 run spent 12.1 ms extracting data once, reused it for 30 redraws, rebuilt after a write to 0.375 and made zero extractions across 12 disabled redraws. Median cached world draw callback time was 0.028 ms. This measures CPU submission for that callback only. It excludes the legend, GPU execution and the rest of Blender. No comparison with older builds or production assemblies was measured.
- The normal profile also logged unrelated third-party extension startup and shutdown errors. The tested HUD and Modeling paths completed without reported draw errors.

## Remaining review

Joe's interaction approval is outstanding, particularly for color legibility on dense or overlapping geometry and repeated selection on production objects. The display reads the base Edit Mode mesh. Weight Paint for point factors is the next feature only after both approvals. No painting bridge is included.
