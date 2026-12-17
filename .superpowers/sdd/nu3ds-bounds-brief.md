# Nu3ds dimension redraw performance

- [x] Keep object-local mesh bounds independent of the draw revision. Read positions in bulk and include translated instance references exactly once per unique reference.
- [x] Preserve the recursive measurement for other geometry and keep current transforms, selection, visibility and Edit Mode semantics.
- [x] Verify changes, lifecycle and parity in isolated Blender 5.3. Compare all corners and timings in the identified session without making the HUD visible.
- [x] Apply the measured changes to the newer local installation only, retaining its additional code and live state. No release.
