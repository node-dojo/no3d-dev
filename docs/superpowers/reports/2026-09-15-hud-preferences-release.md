# HUD Preferences and distribution — 2026-09-15

## Delivered
HUD 0.6.0 provides the full configuration editor in native Add-on Preferences. The explicit Editing viewport selector holds a stable target; sidebar and Preferences share the same settings object. Closing a target does not retarget another view. Appearance includes every font variable axis. All settings fields are covered; font_variations is represented by its axis controls.

Each section has Show in HUD sidebar. N-panel Contents gathers all switches. Global preferences are independent of saved HUD configurations. Default promoted sections: Measurements, Interaction, Attribute Authoring. Main sidebar always retains Show/Hide All, States, Peek and Open HUD Preferences. Viewport-only actions remain viewport-only; Preferences edits settings and manages bookmarks. Also corrected the authoring workspace's remaining old Nu3ds tab reference to HUD.

## Distribution
Published source commit e4c3606; tags no3d_nu3ds-v0.6.0 and no3d_asset_developer-v4.6.4. Feed commit 475d41766faa7445c2a0a1879b1ce1ba8dd1218a. GitHub Pages reports built. Live index contains HUD 0.6.0 and No3d Dev 4.6.4. Downloaded public archives match both the index SHA-256 and tested local archives byte-for-byte. All other feed entries unchanged; no Canvas/VSE or unrelated dirty work released.

An isolated main checkout carried HUD plus the minimal Power Panel change. The broad ship script rebuilds every extension and requires a clean main tree, so targeted build_all + native server-generate + normal fast-forward pushes were used instead. Original dirty working checkout/branch retained intact. Existing source registration harness passed in both development and release checkouts.

## Local installation
Added native No3d Dev feed with startup sync to the requested nu3d hud workbench PID9645 :9876. Installed and enabled bl_ext.No3dDev.no3d_nu3ds from the verified package, replacing the preview module entry. Native Preferences entry verified and opened. Preserved two working sessions, twelve bookmarks, one mesh attribute-group pointer, active Cube / Edit Mode, and blend path. Saved full-environment user preferences for persistent installation after backing up userpref.blend to userpref.before-hud-060.blend. Did not save the user's blend. Native repository sync FINISHED; final draw handlers 2, draw errors empty.

## Verification
HUD_PREFERENCES_OK: settings coverage, shared store, per-viewport isolation, explicit stable target, closed viewport handling, promotion independent of bookmark recall. Existing NU3DS_TEST_OK, ATTRIBUTES_V0_OK and MEASUREMENT_SOURCES_OK passed. Clean-profile extension install enabled real preferences; all nine sections rendered in a disposable GUI without errors. Appearance screenshot inspected. All-extension REGISTER_OK; package source parity; public archive parity.

## Limits and remote handoff
No remote machine connection/name was supplied, so direct installation on another computer has not been performed or verified. On each Blender 5.2+ machine, use https://node-dojo.github.io/no3d-dev/index.json and install NO3D Hud Overlays once; later releases use native updates. No3d Dev 4.6.4 supplies Power Panel slot 7. Feed sync updates package metadata, not automatic installation of new add-ons. Personal bookmarks use existing Export/Import; this release does not cloud-sync settings or custom fonts. Native shortcut Assign/Change/Remove menu acceptance remains an operator-review gate, as do prior feature-specific limitations.
