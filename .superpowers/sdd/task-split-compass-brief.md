# Split Compass and temporary HUD

Implement an Edit Mode compass in No3d Modeling on the existing attribute shortcut. Keep Object Mode, node bindings and the existing user label. Right chooses a row or combines its members, left writes values, north changes mesh selection and south creates attributes or controls preview. Keep the sidebar vocabulary consistent. Preserve Blender undo and support one explicit mesh selection domain at a time.

Use a public operator to ask Nu3ds for a viewport-local, temporary value overlay with optional pin and peek. Keep selection legible, avoid per-element text and avoid repeated mesh scans or persistent scene data. Do not introduce a dependency on enabled HUDs for editing.

Check the installed baselines first. Test both extensions in isolation, exercise real Blender interaction and cache behavior, back up and install locally, then verify the intended process. Record the outcome and queue native point-factor Weight Paint after review and approval.
