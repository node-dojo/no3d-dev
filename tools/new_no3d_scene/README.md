# New No3d Scene

This local Blender 5.3 startup tool adds **New No3d Scene** after **New** in the scene menu. It creates an empty millimeter scene and applies the Studio EEVEE and viewport settings. It copies an existing `DOJO WORLD` or appends that world from the local startup file. The scene still opens when the lighting is unavailable.

Only `no3d_scene.py` belongs in Blender’s user `scripts/startup` directory. The helpers and prototype stay here, outside the extension feed.

- `inspect_scene.py` reports the current scene and menu handler. `activate.py` registers the installed script for the session.
- Run `test_scene.py` in an isolated Blender 5.3 background process with the Studio startup world available. It creates temporary scenes and writes a small render to `/tmp/no3d-scene-check.png`.
- Open `New Scene.json` in Blender Menu Playground to review the design. To regenerate it with `preview.py`, run from this folder with Playwright installed and the offline HTML available at `../Menu Playground/Menu Playground.html`.
