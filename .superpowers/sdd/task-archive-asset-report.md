# Archive Asset in v3.5 Beta 2

The Asset Browser context menu and Asset Manager sidebar offer **Archive Asset** for a selected WIP package. The dialog shows the folder and destination. A single filesystem rename moves the whole package to a sibling named after the WIP library with ` Archive` appended. Existing archive entries are preserved on name collisions. A relative receipt in the original WIP library records where the folder went. The archive operation requires a verified WIP source and checks the registered library paths before the move.

Sync, offline replay and archiving coordinate their local filesystem writes. Automatic sync skips archived packages. Subsequent tracked node edits can be retained as local drafts. Moving the whole package back to WIP makes it discoverable again. Blender scenes that link to the former file path may require relinking.

## Verification

- In Blender 5.3, a separate Asset Browser window selected an external copy of the actual bracket package in a temporary registered WIP library. The registered operator moved it and refreshed the browser. The previous tile could no longer be selected. The independent Gizmos tile was still selectable. All four files from the copied package, including the Boolean revision ZIP, had identical checksums after the move.
- The automated regression covered hidden and nested companions, pre-versioning material exports, naming collisions, indexed destinations, symlinks, a simulated rename failure, unchanged and edited archived sources, queued offline replay, Sync All and returning a package in Finder. The existing versioning tests passed and all extensions registered and unregistered in fresh Blender processes.
- The beta 2 installer validated. The pre-beta v3 installer retained its original SHA-256. An isolated Blender profile installed v3, beta 2, and v3 again. The live instance reported `3.5.0-beta.2` with Archive Asset registered. The temporary library and window were removed, and the original brackets and Pill Hook remained in WIP.
