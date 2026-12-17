# Create Assets and transparent node thumbnails

Tested on Blender 5.3.0 on the Mac Studio, December 15, 2026. The local beta includes the following entry points.

- Right-click a selected group node → Create Assets, or search for Create Asset Pie. Both operate on the active selected group, with a single selected group as the fallback. No default key binding was added.
- Update Thumbnail draws a temporary, disconnected instance with the group's interface defaults, width and panel states. Create New Asset also marks the shared group. Add Suffix sets one trailing [wip] or [no3d] tag and preserves Blender's numeric ending.
- Draw Boundary Thumbnail Capture replaces the group's preview with a square drawn in the current Node Editor. Preview → Capture Node Thumbnail - Draw Boundary uses the local asset selected in that browser when the command starts. Draw in any Node Editor in the same window. The original sidebar and key bindings still save and copy a screenshot independently.

## Comparison

The screen key dropped sections of thin wires. Drawing directly to a transparent buffer kept the wires but changed a translucent timing badge on white. The new asset path reads the Node Editor before window overlays on black and white. Their difference measures background coverage, and the black pass provides premultiplied color. Both draws occur without swapping the visible window. The add-on restores the grid level and editor path overlay and removes both draw handlers.

A disposable copy of Spectrum - Weight Paint Colorramp supplied the same 804 × 804 crop for the original key and the new renderer. With the sidebar hidden, a 45-column span of each output wire retained coverage in 32 columns with the original key and all 45 with the new render. Composited on gray (89 of 255) against a third, independent draw, 5,003 original pixels and zero new pixels differed by more than eight in any channel. The largest new discrepancy was 1.57 of 255. These results describe this fixture.

## Verification

- Headless all-extension registration and unregistration passed. The Blender extension archive built and validated. Run tools/check_node_thumbnails.py with background Blender, factory startup and Python exit code 1 to check the matte, composition, suffixes, real preview replacement and full-size export.
- Simulated input in separate normal-profile Blender processes exercised capture, cancellation, a non-editor click, the sidebar alias, the Asset Browser and the selected group. The 256 px preview changed on the test asset and its high-resolution WIP and export files matched. A second capture from the standalone shortcut left the custom preview intact. The menu and pie both opened.
- The connected fixture was 332 wide with a changed Factor. Automatic capture rendered width 240, Factor 0.5, zero links and the configured 25% margin. A panel fixture rendered Details closed, Controls open and Height 7 with the inverse panel states and Height 3 on the working node. Both pinned and unpinned editors restored the graph, selection and view. A forced render failure also restored the graph and removed the temporary tree.
- Pre-existing names/labels unchanged. New native-node names Blender-generated. New native-node labels blank. No annotation was added. Test assets were temporary. The two already-open sessions received only the relevant operator and menu refresh. Their file state, keys and original previews were preserved. No preferences or working files were saved and no package was published.
