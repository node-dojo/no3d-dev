# SPDX-License-Identifier: GPL-3.0-or-later
"""Agent Bridge command-line interface."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from . import registry
from .blender_capabilities import BlenderCapabilities, CapabilityError
from .resolver import Resolver, TargetError


SCHEMA_VERSION = "agent-bridge.operation-result/v0.1"
ADAPTER_VERSION = "0.1.0"


def package_version() -> str:
    try:
        return version("agent-bridge")
    except PackageNotFoundError:
        return "0.2.0"


def runtime_resolver() -> Resolver:
    """Return the resolver also used by the patched blmcp transport."""
    from .bridge_server import RESOLVER
    return RESOLVER


class UsageError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _parser() -> Parser:
    parser = Parser(prog="agent-bridge", description="Control named live creative-application sessions.")
    parser.add_argument("--version", action="store_true")
    subs = parser.add_subparsers(dest="command")

    subs.add_parser("serve", help="Run the MCP stdio server")
    subs.add_parser("adapters", help="List installed application adapters")
    instances = subs.add_parser("instances", help="List live application instances")
    instances.add_argument("--adapter", default="blender", choices=("blender",))

    for command in ("describe", "capabilities"):
        sub = subs.add_parser(command)
        sub.add_argument("target")
        sub.add_argument("--pid", type=int)

    doctor = subs.add_parser("doctor", help="Check adapter and registry health")
    doctor.add_argument("--adapter", default="blender", choices=("blender",))

    blender = subs.add_parser("blender", help="Blender live-development capabilities")
    blender_sub = blender.add_subparsers(dest="blender_command", required=True)

    python = blender_sub.add_parser("python")
    python_sub = python.add_subparsers(dest="python_command", required=True)
    python_run = python_sub.add_parser("run")
    _target_args(python_run)
    python_run.add_argument("script")

    addon = blender_sub.add_parser("addon")
    addon_sub = addon.add_subparsers(dest="addon_command", required=True)
    for command in ("inspect", "reload"):
        action = addon_sub.add_parser(command)
        _target_args(action)
        action.add_argument("addon_id")

    nodes = blender_sub.add_parser("nodes")
    nodes_sub = nodes.add_subparsers(dest="nodes_command", required=True)
    inspect = nodes_sub.add_parser("inspect")
    _target_args(inspect)
    inspect.add_argument("tree")
    return parser


def _target_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("target")
    parser.add_argument("--pid", type=int)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _target_payload(entry: dict) -> dict:
    return {
        "logical_name": registry.stem_of(entry),
        "pid": entry.get("blender_pid"),
        "host": entry.get("host", "localhost"),
        "port": entry.get("port"),
        "application_version": entry.get("blender_version"),
        "document_path": entry.get("blendfile", ""),
    }


def _result(operation: str, *, status: str = "succeeded", target=None, changed=False,
            observations=None, warnings=None, started_at=None) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "operation": operation,
        "status": status,
        "adapter": {"id": "blender", "version": ADAPTER_VERSION},
        "target": target,
        "started_at": started_at or _now(),
        "finished_at": _now(),
        "changed": bool(changed),
        "observations": observations or {},
        "warnings": warnings or [],
    }


def _error(code: str, message: str, operation: str = "cli") -> dict:
    payload = _result(operation, status="failed")
    payload["error"] = {"code": code, "message": message}
    return payload


def _capability_rows() -> list[dict]:
    return [
        {"id": "blender.python.run", "mutates": True, "status": "available"},
        {"id": "blender.addon.inspect", "mutates": False, "status": "available"},
        {"id": "blender.addon.reload", "mutates": True, "status": "available"},
        {"id": "blender.nodes.inspect", "mutates": False, "status": "available"},
    ]


def dispatch(args, resolver: Resolver, capabilities: BlenderCapabilities) -> tuple[dict, int]:
    started = _now()
    if args.command == "adapters":
        return _result("adapters.list", observations={"adapters": [{
            "id": "blender", "version": ADAPTER_VERSION, "status": "available"
        }]}, started_at=started), 0

    if args.command == "instances":
        rows = [_target_payload(entry) for entry in resolver.list_live()]
        return _result("instances.list", observations={"instances": rows}, started_at=started), 0

    if args.command in ("describe", "capabilities"):
        entry = resolver.set_target(args.target, pid=args.pid)
        observations = {"instance": _target_payload(entry)}
        operation = "instance.describe"
        if args.command == "capabilities":
            observations["capabilities"] = _capability_rows()
            operation = "capabilities.list"
        return _result(operation, target=_target_payload(entry), observations=observations,
                       started_at=started), 0

    if args.command == "doctor":
        checks = []
        try:
            import blmcp  # noqa: F401
            checks.append({"id": "blmcp.import", "status": "passed"})
        except Exception as exc:  # pylint: disable=broad-exception-caught
            checks.append({"id": "blmcp.import", "status": "failed", "message": str(exc)})
        entries = resolver.list_live()
        checks.append({
            "id": "registry.read",
            "status": "passed",
            "path": str(registry.REGISTRY_DIR),
            "live_instance_count": len(entries),
        })
        failed = any(check["status"] == "failed" for check in checks)
        return _result("doctor", status="failed" if failed else "succeeded",
                       observations={"checks": checks}, started_at=started), 1 if failed else 0

    if args.command == "blender":
        entry = resolver.set_target(args.target, pid=args.pid)
        target = _target_payload(entry)
        if args.blender_command == "python" and args.python_command == "run":
            observation = capabilities.run_python(args.target, args.script, pid=args.pid)
            operation, changed = "blender.python.run", True
        elif args.blender_command == "addon" and args.addon_command == "inspect":
            observation = capabilities.inspect_addon(args.target, args.addon_id, pid=args.pid)
            operation, changed = "blender.addon.inspect", False
        elif args.blender_command == "addon" and args.addon_command == "reload":
            observation = capabilities.reload_addon(args.target, args.addon_id, pid=args.pid)
            operation, changed = "blender.addon.reload", True
        elif args.blender_command == "nodes" and args.nodes_command == "inspect":
            observation = capabilities.inspect_nodes(args.target, args.tree, pid=args.pid)
            operation, changed = "blender.nodes.inspect", False
        else:
            raise UsageError("Unsupported Blender capability")
        return _result(operation, target=target, changed=changed,
                       observations=observation, started_at=started), 0

    raise UsageError(f"Unknown command: {args.command}")


def _human(payload: dict) -> str:
    status = payload.get("status", "unknown")
    operation = payload.get("operation", "operation")
    if "error" in payload:
        return f"{status}: {operation}: {payload['error']['message']}"
    observations = payload.get("observations", {})
    if operation == "instances.list":
        rows = observations.get("instances", [])
        if not rows:
            return "No live Blender instances."
        return "\n".join(
            f"{row['logical_name'] or '(unsaved)'} (pid {row['pid']}, :{row['port']}) {row['document_path']}"
            for row in rows
        )
    if operation == "adapters.list":
        return "\n".join(row["id"] for row in observations["adapters"])
    target = payload.get("target") or {}
    suffix = f" [{target.get('logical_name')}]" if target.get("logical_name") else ""
    return f"{status}: {operation}{suffix}"


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    json_output = "--json" in argv
    argv = [value for value in argv if value != "--json"]

    if not argv:
        from .bridge_server import main as serve
        return serve()

    try:
        args = _parser().parse_args(argv)
        if args.version:
            print(package_version())
            return 0
        if args.command == "serve":
            from .bridge_server import main as serve
            return serve()
        if args.command is None:
            raise UsageError("a command is required")
        resolver = runtime_resolver()
        capabilities = BlenderCapabilities(resolver)
        payload, exit_code = dispatch(args, resolver, capabilities)
    except UsageError as exc:
        payload, exit_code = _error("usage", str(exc)), 64
    except TargetError as exc:
        payload, exit_code = _error("target_unavailable", str(exc)), 69
    except CapabilityError as exc:
        payload, exit_code = _error(exc.code, str(exc)), exc.exit_code
    except (ConnectionError, RuntimeError) as exc:
        payload, exit_code = _error("operation_failed", str(exc)), 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        payload, exit_code = _error("operation_failed", str(exc)), 1

    stream = sys.stdout if json_output else (sys.stderr if exit_code else sys.stdout)
    if json_output:
        stream.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    else:
        stream.write(_human(payload) + "\n")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
