# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded Blender operations used by the Agent Bridge CLI.

The code in this module runs outside Blender. Application-side snippets are
small capability implementations with structured results; raw Python remains
available separately as an expert escape hatch.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable

from .resolver import Resolver


class CapabilityError(Exception):
    """A live capability could not execute or verify its result."""

    def __init__(self, message: str, *, code: str = "operation_failed", exit_code: int = 1):
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code


SendCode = Callable[[str, bool], dict[str, object]]


def _default_send_code(code: str, strict_json: bool) -> dict[str, object]:
    from . import bridge_server
    from blmcp.tools_helpers import connection

    bridge_server.install_patch()
    return connection.send_code(code, strict_json=strict_json)


def _unwrap(response: dict[str, object]) -> object:
    if response.get("status") != "ok":
        raise CapabilityError(str(response.get("message", "Blender operation failed")))
    return response.get("result")


class BlenderCapabilities:
    """Execute typed capabilities against a resolver-selected Blender."""

    def __init__(self, resolver: Resolver, send_code: SendCode | None = None):
        self.resolver = resolver
        self.send_code = send_code or _default_send_code

    def target(self, name: str, pid: int | None = None) -> dict:
        return self.resolver.set_target(name, pid=pid)

    def _execute(self, name: str, pid: int | None, code: str, *, strict_json: bool = True):
        self.target(name, pid=pid)
        return _unwrap(self.send_code(code, strict_json))

    def run_python(self, name: str, script_path: str, pid: int | None = None) -> dict:
        path = Path(script_path).expanduser().resolve()
        if not path.is_file():
            raise CapabilityError(
                f"Python script not found: {path}", code="invalid_input", exit_code=64
            )
        source = path.read_text(encoding="utf-8")
        digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
        code = (
            "_ab_ns = {'__name__': '__agent_bridge_cli__', '__file__': " + repr(str(path)) + "}\n"
            "exec(compile(" + repr(source) + ", " + repr(str(path)) + ", 'exec'), _ab_ns, _ab_ns)\n"
            "result = {'script_result': _ab_ns.get('result')}\n"
        )
        value = self._execute(name, pid, code, strict_json=False)
        script_result = value.get("script_result") if isinstance(value, dict) else value
        return {"script_path": str(path), "script_sha256": digest, "script_result": script_result}

    def inspect_addon(self, name: str, addon_id: str, pid: int | None = None) -> dict:
        code = _addon_inspect_code(addon_id)
        value = self._execute(name, pid, code)
        if not isinstance(value, dict):
            raise CapabilityError("Blender returned a non-object add-on inspection result")
        return value

    def reload_addon(self, name: str, addon_id: str, pid: int | None = None) -> dict:
        lowered = addon_id.lower()
        if "agent_bridge" in lowered or "blender_mcp" in lowered:
            raise CapabilityError(
                "Refusing to hot-reload the active Agent Bridge transport. "
                "Reinstall or restart it under external supervision instead.",
                code="transport_reload_refused",
                exit_code=64,
            )
        value = self._execute(name, pid, _addon_reload_code(addon_id))
        if not isinstance(value, dict):
            raise CapabilityError("Blender returned a non-object add-on reload result")
        if not value.get("verified"):
            raise CapabilityError(
                str(value.get("error") or "Add-on reload verification failed"),
                code="verification_failed",
                exit_code=2,
            )
        return value

    def inspect_nodes(self, name: str, tree_name: str, pid: int | None = None) -> dict:
        value = self._execute(name, pid, _node_inspect_code(tree_name))
        if not isinstance(value, dict):
            raise CapabilityError("Blender returned a non-object node inspection result")
        if value.get("error"):
            raise CapabilityError(
                str(value["error"]), code="target_not_found", exit_code=69
            )
        return value


def _addon_inspect_code(addon_id: str) -> str:
    return f"""import bpy, importlib, sys
_ab_id = {addon_id!r}
_ab_enabled = _ab_id in bpy.context.preferences.addons
_ab_mod = sys.modules.get(_ab_id)
if _ab_mod is None:
    try:
        _ab_mod = importlib.import_module(_ab_id)
    except Exception:
        _ab_mod = None
_ab_info = getattr(_ab_mod, 'bl_info', {{}}) if _ab_mod else {{}}
result = {{
    'addon_id': _ab_id,
    'enabled': _ab_enabled,
    'loaded': _ab_mod is not None,
    'module_file': str(getattr(_ab_mod, '__file__', '') or '') if _ab_mod else '',
    'package': str(getattr(_ab_mod, '__package__', '') or '') if _ab_mod else '',
    'version': list(_ab_info.get('version', ())) if isinstance(_ab_info, dict) else [],
    'loaded_submodules': sorted(n for n in sys.modules if n == _ab_id or n.startswith(_ab_id + '.')),
}}
"""


def _addon_reload_code(addon_id: str) -> str:
    return f"""import bpy, importlib, sys, traceback
_ab_id = {addon_id!r}
_ab_before = {{
    'enabled': _ab_id in bpy.context.preferences.addons,
    'module_file': str(getattr(sys.modules.get(_ab_id), '__file__', '') or ''),
    'loaded_submodules': sorted(n for n in sys.modules if n == _ab_id or n.startswith(_ab_id + '.')),
}}
_ab_removed = []
_ab_error = ''
try:
    if _ab_before['enabled']:
        bpy.ops.preferences.addon_disable(module=_ab_id)
    for _ab_name in sorted(
        (n for n in list(sys.modules) if n == _ab_id or n.startswith(_ab_id + '.')),
        key=lambda n: (n.count('.'), len(n)),
        reverse=True,
    ):
        del sys.modules[_ab_name]
        _ab_removed.append(_ab_name)
    importlib.invalidate_caches()
    bpy.ops.preferences.addon_enable(module=_ab_id)
except Exception:
    _ab_error = traceback.format_exc()
    try:
        if _ab_id not in bpy.context.preferences.addons:
            bpy.ops.preferences.addon_enable(module=_ab_id)
    except Exception:
        _ab_error += '\\nRecovery enable failed:\\n' + traceback.format_exc()
_ab_mod = sys.modules.get(_ab_id)
_ab_after = {{
    'enabled': _ab_id in bpy.context.preferences.addons,
    'loaded': _ab_mod is not None,
    'module_file': str(getattr(_ab_mod, '__file__', '') or '') if _ab_mod else '',
    'loaded_submodules': sorted(n for n in sys.modules if n == _ab_id or n.startswith(_ab_id + '.')),
}}
result = {{
    'addon_id': _ab_id,
    'before': _ab_before,
    'after': _ab_after,
    'removed_modules': _ab_removed,
    'preferences_saved': False,
    'verified': bool(_ab_after['enabled'] and _ab_after['loaded'] and not _ab_error),
    'error': _ab_error,
}}
"""


def _node_inspect_code(tree_name: str) -> str:
    return f"""import bpy
_ab_name = {tree_name!r}
_ab_tree = bpy.data.node_groups.get(_ab_name)
if _ab_tree is None:
    result = {{'error': "No node group named " + repr(_ab_name)}}
else:
    def _ab_socket(socket):
        value = {{
            'name': str(socket.name),
            'identifier': str(getattr(socket, 'identifier', '') or ''),
            'socket_type': str(getattr(socket, 'bl_socket_idname', '') or ''),
            'enabled': bool(getattr(socket, 'enabled', True)),
            'hide': bool(getattr(socket, 'hide', False)),
            'is_linked': bool(getattr(socket, 'is_linked', False)),
        }}
        if hasattr(socket, 'default_value'):
            raw = socket.default_value
            if isinstance(raw, (str, int, float, bool)) or raw is None:
                value['default_value'] = raw
            else:
                try:
                    value['default_value'] = list(raw)
                except TypeError:
                    value['default_value'] = repr(raw)
        return value
    _ab_nodes = []
    for node in _ab_tree.nodes:
        item = {{
            'name': str(node.name),
            'label': str(node.label),
            'bl_idname': str(node.bl_idname),
            'type': str(node.type),
            'location': [float(node.location[0]), float(node.location[1])],
            'dimensions': [float(node.dimensions[0]), float(node.dimensions[1])],
            'parent': str(node.parent.name) if node.parent else None,
            'selected': bool(node.select),
            'inputs': [_ab_socket(s) for s in node.inputs],
            'outputs': [_ab_socket(s) for s in node.outputs],
        }}
        if hasattr(node, 'operation'):
            item['operation'] = str(node.operation)
        if hasattr(node, 'node_tree') and node.node_tree:
            item['node_tree'] = str(node.node_tree.name)
        _ab_nodes.append(item)
    _ab_links = [{{
        'from_node': str(link.from_node.name),
        'from_socket': str(link.from_socket.identifier or link.from_socket.name),
        'to_node': str(link.to_node.name),
        'to_socket': str(link.to_socket.identifier or link.to_socket.name),
        'is_muted': bool(getattr(link, 'is_muted', False)),
    }} for link in _ab_tree.links]
    _ab_interface = []
    for item in getattr(_ab_tree.interface, 'items_tree', ()):
        _ab_interface.append({{
            'item_type': str(getattr(item, 'item_type', '')),
            'name': str(getattr(item, 'name', '')),
            'identifier': str(getattr(item, 'identifier', '') or ''),
            'in_out': str(getattr(item, 'in_out', '') or ''),
            'socket_type': str(getattr(item, 'socket_type', '') or ''),
            'parent': str(item.parent.name) if getattr(item, 'parent', None) else None,
        }})
    result = {{
        'tree': {{
            'name': str(_ab_tree.name),
            'bl_idname': str(_ab_tree.bl_idname),
            'is_asset': _ab_tree.asset_data is not None,
            'node_count': len(_ab_nodes),
            'link_count': len(_ab_links),
        }},
        'nodes': _ab_nodes,
        'links': _ab_links,
        'interface': _ab_interface,
    }}
"""
