# Capture Selected Nodes

Asset Manager 3.5.2 beta 6 was tested on Blender 5.3.0 on the Mac Studio on December 15, 2026.

Select one or more nodes in the Node Editor, right-click and choose **Capture Selected Nodes**. The command is independent of Create Assets. It saves a timestamped transparent PNG to the Node Screenshot folder and requests a clipboard copy. An empty folder setting uses the current blend file's directory or Downloads for unsaved files.

## Implementation

Update Thumbnail supplies a new default instance to the shared renderer. Capture Selected Nodes supplies a temporary copy of the current edit tree, retaining the selected nodes and the connecting reroutes. Embedded shader trees use a copy of their owner. Both paths frame the temporary graph, render black and white passes, recover transparency and apply the configured square margin and resolution cap. Compositor backdrops are hidden during both passes and restored afterward. Only the asset workflow assigns a preview.

## Verification

- A simulated right-click on an ordinary Color Ramp followed by Home and Return ran the command. Its 1500 × 1500 RGBA image matched the direct operator output pixel for pixel. Group Input, Color Ramp, Group Output and all three connecting wires were present. The unselected second ramp was excluded. The horizontal margins were 375 px each.
- Separate interactive tests covered an empty selection, a single node, ordinary connected nodes, nested groups, a mixed selection connected through two unselected reroutes, a lone reroute, frames with and without titles, material and world shaders, and a compositor with the backdrop enabled. An injected draw error restored the original graph and removed the temporary data. A fresh group still produced the expected 1156 × 1156 automatic capture. Tests intercepted the clipboard request and verified the PNG path to preserve the system clipboard.
- Source graph identities, positions, active node, selection, links, editor view, previews and names and labels were preserved. Blender generated all new native node names. Native labels stayed blank. The only annotation was the test frame title Inputs.
- Background Blender passed tools/check_node_thumbnails.py, including graph isolation and cleanup on failure. All seven extensions passed tools/check_register.sh. The extension archive validated and matched the locally installed sources.
- Both live sessions received the changed operators and a single context menu callback. The existing key bindings, capture settings, file state, inspected graphs and previews were unchanged. No working blend files were saved. Normal-profile test launches logged the existing WIP folder startup callback saving preferences. The WIP folder still matched its backup in both sessions. No package was published.
