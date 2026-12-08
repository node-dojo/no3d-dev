# Asset Manager v3.5 Beta 3

The non-gizmo bracket manifest recorded r3 through r37 in roughly eight and a half minutes. Sampled consecutive exports included node movement, wiring changes and edits to nested dependencies. Beta 2 could create an archive after a two-second pause.

Automatic updates now share a working revision per asset for a fixed, persisted interval. The default is 30 minutes and can be changed in Auto-Sync Settings. The latest blend file is still written and reopened for verification. Idle edits sync after 30 seconds and continuous editing flushes at two minutes. Scene saves and Sync All flush current work through the same history policy. Save Version Now protects an exact version immediately. Pressing it again on identical content adds no ZIP. Existing beta heads, explicit updates and restored versions stay protected. An internal write counter lets offline recovery acknowledge multiple writes to one logical revision.

## Verification

- Replayed 34 distinct Blender edits in a disposable WIP package with a pre-beta-3 head. The working file reopened with value 34. One ZIP retained the original head. Tested the 30-minute boundary, timer reset, an unchanged asset after the interval, the manual operator, a shorter configured interval, and two periods offline with multiple changes to the same local revision.
- Existing versioning, archive and registration checks passed. The beta installer validated, and an isolated Blender profile installed v3, beta 3, and v3 in sequence.
- Verified the live Blender 5.3 instance reported beta 3 with the 30-minute setting, 30-second idle interval and 120-second maximum. Retained in-memory pending edits, observed fingerprints, auto-sync settings and the untitled scene during reload.
- Deployment did not prune or reorganize existing revisions. At verification, the non-gizmo package contained valid ZIPs for r1, r2 and r30–r36. The manifest also references r3–r29, whose ZIPs were absent from that folder. The Boolean r1 payload and current r37 passed their checksums. All six Gizmos archives and the current r7 passed.
