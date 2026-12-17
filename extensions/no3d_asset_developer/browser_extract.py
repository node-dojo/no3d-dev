"""Selection-bound, one-off Asset Browser extraction without live appends."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

import bpy

KINDS = {'OBJECT': 'objects', 'MATERIAL': 'materials', 'COLLECTION': 'collections',
         'NODETREE': 'node_groups', 'WORLD': 'worlds', 'BRUSH': 'brushes',
         'ACTION': 'actions'}


def describe_asset(asset):
    kind = KINDS.get(asset.id_type)
    if not kind:
        raise ValueError(f"Unsupported asset type: {asset.id_type} ({asset.name})")
    local = asset.local_id
    source = asset.full_library_path
    if local and local.library:
        source = bpy.path.abspath(local.library.filepath)
        local = None
    if not local and (not source or not Path(source).is_file()):
        raise ValueError(f"Asset source is missing: {asset.name}: {source}")
    return {'name': asset.name, 'kind': kind,
            'session_uid': local.session_uid if local else None,
            'source': str(Path(source).resolve()) if source else ''}


def capture(context, active_only=False):
    """Use this browser, or the single browser selection in the same window."""
    def current():
        assets = ([context.asset] if context.asset else []) if active_only else list(context.selected_assets)
        return [describe_asset(a) for a in assets]
    area = getattr(context, 'area', None)
    if area and area.type == 'FILE_BROWSER' and area.ui_type == 'ASSETS':
        records = current()
    else:
        candidates = []
        window = getattr(context, 'window', None)
        if window:
            for area in window.screen.areas:
                if area.type != 'FILE_BROWSER' or area.ui_type != 'ASSETS':
                    continue
                with context.temp_override(window=window, area=area):
                    records = current()
                if records:
                    candidates.append(records)
        if len(candidates) > 1:
            raise ValueError('Use Extract in the intended Asset Browser; multiple browsers have selections')
        records = candidates[0] if candidates else []
    if not records:
        raise ValueError('Select an asset in the Asset Browser' if active_only else 'Select assets in the Asset Browser')
    return records


def resolve_local(record):
    for block in getattr(bpy.data, record['kind']):
        if block.library is None and block.session_uid == record['session_uid']:
            if not block.asset_data:
                raise ValueError(f"Selected item is no longer an asset: {block.name}")
            return block
    raise ValueError(f"Selected local asset is no longer available: {record['name']}")


def export_selection(records, directory):
    """Snapshot live IDs; copy external IDs only in factory-startup Blender."""
    root = Path(bpy.path.abspath(directory)).resolve()
    if root.exists() and not root.is_dir():
        raise ValueError(f'Export destination is not a folder: {root}')
    jobs = []
    destinations = set()
    with tempfile.TemporaryDirectory(prefix='no3d-selected-export-') as temp:
        for index, record in enumerate(records):
            local = resolve_local(record) if record.get('session_uid') is not None else None
            name = local.name if local else record['name']
            filename = name.replace('/', '_').replace(chr(92), '_')
            if filename in ('', '.', '..') or chr(0) in filename:
                raise ValueError(f'Invalid asset export filename: {name}')
            output = root / filename / (filename + '.blend')
            if str(output) in destinations:
                raise ValueError(f'Selected assets share an export filename: {name}')
            destinations.add(str(output))
            source = record['source']
            if source and output == Path(source).resolve():
                raise ValueError(f'Choose another folder; export would replace its source: {name}')
            if local:
                source = str(Path(temp) / f'local-{index}.blend')
                bpy.data.libraries.write(source, {local}, fake_user=True,
                                         compress=True, path_remap='ABSOLUTE')
            elif not Path(source).is_file():
                raise ValueError(f'Asset source is missing: {name}: {source}')
            jobs.append({'source': source, 'kind': record['kind'], 'name': name,
                         'output': str(output)})
        manifest = Path(temp) / 'jobs.json'
        manifest.write_text(json.dumps(jobs))
        script = Path(__file__).with_name('_export_asset_selection.py')
        run = subprocess.run([bpy.app.binary_path, '--background', '--factory-startup',
                              '--python-exit-code', '1', '--python', str(script),
                              '--', str(manifest)], capture_output=True, text=True,
                             timeout=max(60, 12 * len(jobs)))
        report = manifest.with_suffix('.results.json')
        if not report.exists():
            raise RuntimeError('Selected asset export failed: ' + (run.stderr[-1500:] or run.stdout[-1500:]))
        outcomes = json.loads(report.read_text())
        if len(outcomes) != len(jobs):
            raise RuntimeError('Selected asset export returned an incomplete result')
        return outcomes
