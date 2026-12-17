# QuasiDraw 0.1.0 · 2026-12-16

Local extension in extensions/no3d_quasidraw. No public release. The 3D viewport uses a modal operator while D is held. Native annotation layer settings apply to the entire layer, including earlier marks. Cursor plane and surface ray projection are supported. Partial erasing creates separate native layers. Conversion preserves the active layer and copies its 3D strokes only. The View sidebar mirrors docs/prototypes/quasidraw/QuasiDraw.json.

Blender 5.3 registration suite REGISTER_OK, extension manifest validated, fresh launch and six running instances confirmed a single active D binding. Dedicated UI test NATIVE_OK with simulated events covering brush adjustment, draw, smooth, line, erasing, fade, active-layer conversion, undo, redo, mid-drag release and dismissal. To repeat the test use a dedicated, unsaved Blender instance with the installed extension disabled and --enable-event-simulate -P tests/quasidraw/verify.py. The test exits that process. No physical stylus or multi-window input test.

The Claudsidian adaptation lives in ~/Projects/claudsidian/canvas-ink. Its browser tests cover 29 groups, including SVG export with simulated file services. The shared reference, gesture JSON and archives live under Vault_001/Reference/Interactions/QuasiDraw.
