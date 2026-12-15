# Attribute Authoring types · Modeling 1.0.15

The southwest Edit Mode pie entry creates a Boolean on the selected point, edge or face domain. The west Mask gesture remains available. Both use the same operator as New Boolean. An empty selection creates an all-False Boolean.

Select an authored row and choose Boolean or Float under Type in the panel or palette. The control follows the active attribute through row changes and undo. Conversions cover all elements. Positive values map to True, all other numeric values to False. False and True map to 0 and 1. Undo recovers the original numeric values. Conversion preserves the name, domain and collection output identifier. The original layer stays until Blender accepts the new type. Tests reproduced and covered cross-domain temporary name collisions and reserved names such as sharp_edge.

## Verification

- Blender 5.2.1 and 5.3.0 passed the full registration check and tests for pies, attribute types, floats, undo, Object Mode and evaluated Boolean fields. The MacBook development checkout also passed.
- The older workshop HUD owns conflicting mesh operator IDs. The standalone test uses Modeling alone in that checkout. Integration was also exercised with the installed 0.6.5 HUD on both versions. The legacy toggle-only API cannot accept an explicit enable request, so creation leaves that toggle alone.
- A disposable 5.3 session with copied normal preferences rendered the pie and sidebar. Native Boolean shortcut assignment, invocation, reload, change, removal and reassignment availability passed for Mesh and Object Mode. No test bindings were saved.
- Both Macs have matching runtime files. Refreshing only the two affected modules preserved selection, mesh attribute descriptors, node names and labels, operator drafts and file state. No public distribution or changes to customer builds.
