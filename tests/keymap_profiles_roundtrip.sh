#!/bin/bash
set -e
repo="$(cd "$(dirname "$0")/.." && pwd)"
lab="$(mktemp -d)"
export NO3D_KEYMAP_TEST="$lab"
for PHASE in publish apply verify restored; do
  export PHASE
  role=follower
  if [[ "$PHASE" == publish ]]; then role=publisher; fi
  export BLENDER_USER_RESOURCES="$lab/$role"
  export BLENDER_USER_CONFIG="$lab/$role/config"
  export BLENDER_USER_SCRIPTS="$lab/$role/scripts"
  export BLENDER_USER_EXTENSIONS="$lab/$role/extensions"
  mkdir -p "$BLENDER_USER_CONFIG" "$BLENDER_USER_SCRIPTS" "$BLENDER_USER_EXTENSIONS"
  flags=()
  if [[ "$PHASE" == apply || "$PHASE" == publish ]]; then flags+=(--factory-startup); fi
  "${BLENDER:?Set BLENDER to the executable}" "${flags[@]}" -p 0 0 400 300 --python "$repo/tests/keymap_profiles_blender.py" >"$lab/$PHASE.log" 2>&1
  if [[ ! -f "$lab/$PHASE.passed" ]]; then cat "$lab/$PHASE.log"; exit 1; fi
  echo "$PHASE passed ($lab)"
done
