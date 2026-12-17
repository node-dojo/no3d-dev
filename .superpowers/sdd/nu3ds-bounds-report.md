# Nu3ds object dimensions, 2026-12-14

## Local change

The 0.6.0 checkout and the Mac's installed 0.6.5 extension shared the same measurement code. The local branches and worktrees inspected had the older runtime. I applied only the measurement and handler changes to each version. The newer attention, occlusion and other installed code remains in place. The local patch is uncommitted on the existing feature/keymap-profiles checkout. No version change or publication.

In measure.py, the mesh position attribute supplies float32 coordinates in bulk. Reading the native box alone missed instance height on the live object and hid an interior NaN in an isolated test. Translated instances share a single reduction per reference. Rotated, scaled, sheared, nested or mixed outputs keep the recursive calculation. Original geometry and Edit Mode still use their prior samples.

The bounded cache stores object-local extrema and integer identities. It follows the dependency graph, object, data and measurement source. Owner geometry, mesh data and shared Geometry Nodes modifier group updates discard affected entries. The regular draw revision still advances. Frame updates, undo, redo, loading and disable have explicit handler coverage. Each snapshot checks visibility and projects the local corners with the current world matrix.

## Verification

- All eight extensions passed tools/check_register.sh under Blender 5.3.0. The activity and origin plate tests passed against the checkout and staged 0.6.5.
- tests/nu3ds/test_bounds.py passed with the source in Blender 5.3.0 and 5.2.1, and with the deployed 0.6.5 in a separate Blender 5.3.0 process. It checks all corners, signed scale, movement, unrelated updates, same-count edits, shared node groups, mesh and final modes, original geometry, visibility, world selection, empty and invalid meshes, animation, exact fallbacks and cache lifecycle. Undo and redo checks exercised handler registration and invalidation directly.
- Only the isolated native fixture created nodes. Pre-existing names/labels unchanged, new native-node names Blender-generated, new native-node labels blank. No annotations were added. No user node tree was changed or saved.
- A separate process rehearsed the targeted update and simulated a failed verification. Rollback restored the original functions and handlers. The successful path retained the session, tracked changes through runtime.frame and passed unregister/register.
- At frame 135 in Blender PID 43570 the Cube had 629,633 direct vertices plus four translations sharing one 2,042-vertex mesh. With the HUD hidden the original snapshot took 285.04 ms. The staged snapshot took 1.17 ms uncached and 0.014 ms median cached. All eight corners, both world extrema and every other snapshot field matched exactly. The dimensions at this comparison were 50.000057 × 86.368408 × 19.499435 mm. These timings measure snapshot computation only.
- The installed functions were activated in place in PID 43570. Initial installed read took 1.13 ms, with a 0.014 ms cached median. Later, after the geometry changed during use, the cache refreshed and matched an independent uncached measurement. The HUD stayed hidden and the unsaved scene, active object, selection and session state were unchanged by activation. No save, preference write, restart or other running instance update.
- Installed files match the tested 0.6.5 staging copy. Original files and the forward patch are under /Users/joebowers/.codex/backups/nu3ds/5.3.0-20261214-220217. A future extension replacement can overwrite this local change.
