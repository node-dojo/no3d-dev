# Node render preferences

Asset Manager 3.5.3 beta 7, tested on Blender 5.3.0 on the Mac Studio, December 15, 2026.

The add-on preferences section **Node Render Captures** and the Node Screenshot sidebar share Margin and Resolution. Defaults of 3% per side and 512 px match the reference squares. The PNG is always the selected size. Blender's internal preview can be smaller. Camera resolution and the 3D Viewport guide keep their own previous values.

Update Thumbnail, Create New Asset and Capture Selected Nodes fit the longer axis to the margin. Manual square captures use the same inset as a guide and retain the drawn bounds. Square sidebar captures also use the two-pass renderer. Freeform captures and visible-area screenshots retain their original dimensions. Sampling uses premultiplied color and area coverage to preserve wire opacity at smaller sizes. The preferences panel caches its displayed version at import because the extension loader removes bl_info.

## Checks

- A normal-profile test window drew the complete add-on preferences. On a fresh launch the installed extension produced the same results as the in-session refresh. The WIP seed timer and preference autosave were disabled in the test process. Clipboard requests were intercepted.
- Spectrum rendered with 15 px at left and right. Instance on Points had 16 px above and below. A connected three-node selection had 15 px on each side. All three outputs were transparent 512 px squares. At 12.5% and 768 px the same selection had 96 px on each side.
- A manual standalone capture produced a 512 px square. A temporary asset received an automatic preview and then a replacement from a 640 px boundary capture. Its full-size automatic PNG matched the temporary export copy.
- Background Blender passed tools/check_node_thumbnails.py and all seven extensions passed tools/check_register.sh. The validated extension archive matched the installed sources.
- Both live sessions reported 3% and 512 px. All 57 prior scalar preference values, the existing Node Editor shortcuts, inspected previews, graph state and file save state matched before and after. Pre-existing names/labels unchanged. New native-node names Blender-generated. New native-node labels blank. No annotation was added. No user files or preferences were saved and no package was published.
