# Asset Manager v3.5 Beta

The Blender extension and both Asset Manager panels identify the local build as No3d Asset Manager v3.5 Beta. The manifest version is `3.5.0-beta.1`. The extension keeps its existing package ID and Blender preferences. The original v3 runtime has a separate rollback installer. Its internal package version was `4.6.16`.

## Node revisions

The authoring node group carries its asset identity and last known library revision. Edits to the root or a nested group can create a checkpoint. Mark, idle, normal save, Sync All and Sync This Asset Now use the same node sync path. A competing copy can be assigned to an existing asset or kept as a named variant. Offline checkpoints and unresolved copies are retained locally. With no configured destination, the default is `~/NO3D/Asset Autosave`.

Each asset folder has one library-facing blend file. Earlier exports and their revision receipts are retained in verified ZIPs under `Versions/`. Restore publishes an earlier version as a new revision. Replaced files are checksummed, and a journal allows an interrupted installation to be reconciled.

## Workstation test on 2026-12-08

- In the specified unsaved Blender 5.3 scene, the authoring group `Dojo Bracket - Gen [no3d].001` publishes the canonical non-gizmo asset as r2. A fresh Blender process found the hole-punch dependency and zero gizmos. Its r1 archive is the original Boolean export with SHA-256 beginning `747b6361ca77`. The earlier unsuffixed working group remains in the scene as a reference.
- Gizmos has an independent identity. Its current r3 has two gizmos. Its former internal node-group name is available to linked scenes as an unlisted alias. r3 records that compatibility change and retains r2. The original Gizmos blend had a different internal name from its folder. Its r1 receipt was corrected against the actual datablock, and its unchanged blend payload was verified against the pre-test checksum. A restore of this real r1 in a disposable copy produced r4 with the original Boolean graph and both gizmos.
- The existing physical package paths were retained. Fresh Blender processes found one marked node asset in each current file. Invoking the registered manual sync operator in the live scene returned r2 for the unchanged non-gizmo asset. The scene remained untitled and the original auto-sync flags stayed enabled.
- The isolated regression covered nested edits, no-change sync, variant identity, renaming, stale-copy drafts, local fallback, replay of two consecutive offline revisions, restore, idle sync in an untitled file, save-post and Sync All. The repository registration gate returned `REGISTER_OK`.
- Blender validated the stable and beta installers. A separate local Blender profile installed and registered v3, then v3.5 Beta, then v3 again. The 53 files in the v3 installer match the captured pre-beta runtime at `6178f13`. All 58 installed beta files match the beta package.
- Both installers and a standalone copy of the two verified asset folders are in `~/Documents/NO3D/Asset Manager Builds/`. Installed versioning is local to Blender 5.3 on this Mac.
