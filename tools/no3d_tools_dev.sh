#!/usr/bin/env bash
# Local development only. The product stays outside the public build tree.
# Usage: tools/no3d_tools_dev.sh [status|enable|restore|test|build] [--series 5.3]
# Set NO3D_TOOLS_SOURCE for an alternate checkout and BLENDER for a custom binary.
# With no arguments, report the local source and the Blender installation.
set -euo pipefail
source_root="${NO3D_TOOLS_SOURCE:-$HOME/Projects/no3d-tools-addon}"
if [[ ! -f "$source_root/tools/development.py" ]]; then
    echo "No local No3D Tools development checkout at $source_root" >&2
    echo "Set NO3D_TOOLS_SOURCE to the separate development checkout." >&2
    exit 1
fi
exec python3 "$source_root/tools/development.py" "$@"
