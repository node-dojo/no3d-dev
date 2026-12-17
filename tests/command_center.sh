#!/bin/bash
# Only isolated background Blender processes. Never writes the desktop profile.
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
export BLENDER_USER_RESOURCES="$(mktemp -d)"
export BLENDER_USER_CONFIG="$BLENDER_USER_RESOURCES/config"
export BLENDER_USER_EXTENSIONS="$BLENDER_USER_RESOURCES/extensions"
export BLENDER_USER_SCRIPTS="$BLENDER_USER_RESOURCES/scripts"
mkdir -p "$BLENDER_USER_CONFIG" "$BLENDER_USER_EXTENSIONS/user_default" "$BLENDER_USER_SCRIPTS"
cp -R "$repo/extensions/no3d_commands" "$BLENDER_USER_EXTENSIONS/user_default/"
for phase in author reopen; do
    export COMMAND_CENTER_PHASE="$phase"
    log="$BLENDER_USER_RESOURCES/$phase.log"
    if ! "${BLENDER:?Set BLENDER to the executable}" -b --python-exit-code 1 \
        --python "$repo/tests/command_center_blender.py" >"$log" 2>&1 ||
        ! grep -q COMMAND_CENTER_OK "$log"; then
        tail -40 "$log"
        exit 1
    fi
    grep COMMAND_CENTER_OK "$log"
done
