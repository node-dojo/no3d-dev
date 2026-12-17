# Asset Manager v3.5 Beta 4 member update

The installed beta exposes **Update Existing Member Product…**, **Review Update**, **Connect Publishing…**, and the existing reviewed **Publish This Product** confirmation in the asset workspace. An existing node-group or single-generator object delivery retains its public datablock name and modifier socket identifiers. Staging verifies the source revision, reopens the packaged delivery and compares thumbnail pixels. Signed-in review checks the target handle, SKU and current remote identity. A new review is required if the artifact or thumbnail changes.

## Bracket acceptance

The live unsaved Blender 5.3 scene on port 9876 supplied `Dojo Bracket - Gen [no3d]` (session UID 16699). It staged against the existing `dojo-support-bracket` listing. The member file advertises the `Dojo Bracket` object, with the 176-node hole-size generator under its established name `Geometry Nodes.004`. The Blender Essentials group was localized. The existing material’s missing JPEG, recovered from a packed copy with the same filename in Dojo Gluefinity Grid Obj, is packed into the delivery. The source passed the staged-package check in the live Asset Browser and the session remained unsaved.

The member file SHA-256 is `6376c96533136035cec600ce95ca0e7e038420b646e46c898646243948915f9d`. The tile is 256 × 256 and its raw pixels match the source. The 2048 × 2048 capture supplied the member PNG, SHA-256 `6bb4559883e063dcc2c6476736a57520f1218f5c2d9ea8f000d74a48b4a8e1a8`. The previous download, icon and product metadata are in the sibling `.no3d-member-backups/Dojo Support Bracket/f9252abf259443e486ca050784879d40/` backup.

Blender 5.3.0 and 5.2.1 reopened the delivery independently. At the member defaults both produced 2,648 vertices and 1,894 faces. Increasing hole size from 10 to 12.5 changed the evaluated coordinates identically in each. Blender 5.2.1 reports its normal newer-file warning. Blender 5.0 was not tested.

## Verification

- All-extension registration, WIP revisions, archive and history cadence regression checks passed.
- A disposable member library exercised the registered staging, review, sign-in launcher and publish operators. Repeated staging was idempotent and a thumbnail-only edit invalidated the reviewed plan.
- The actual SOLVET workflow, media sync, delivery update and manifest scripts ran end to end on an isolated bracket copy using loopback services. The fixture verified the exact upload bytes, replaced an equal-size older download, retained unrelated pricing and metadata, and returned the new thumbnail URL through the member manifest.
- A factory installation switch from v3 to beta 4 and back to v3 passed. The beta 4 installer SHA-256 is `e441ef65fc91aa7cf357418bff6a0ebb573e9d186d2cd7b38c6649602f9421b8`.
- The real read-only review stopped at Doppler sign-in on this Mac. The Blender panel retains the staged package and offers the sign-in action. Live publication remains a user action.

The configured SOLVET checkout supplies the companion changes in `scripts/product-workflow.js`, `scripts/sync-media-to-cloudinary.js`, and `scripts/sync-product.js`. The add-on installer contains the Blender side.
