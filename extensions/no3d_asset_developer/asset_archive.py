"""Archive primary WIP packages or clear selected embedded listings."""
import json
import shutil
import subprocess
import os
import re
import tempfile
import threading
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import bpy
from bpy.props import StringProperty

from . import browser_extract, library_roles, revision_store as store
from ._archive_listings import inventory


ARCHIVED = 'Archived'
_locks = threading.local()


@contextmanager
def library_lock(root):
    """Serialize archiving with sync batches, including their deferred file writes."""
    root = Path(root).resolve()
    held = getattr(_locks, 'held', set())
    if root in held or not (root / library_roles.MARKER_FILENAME).is_file() or not os.access(root, os.W_OK):
        yield
        return
    with store.locked(root, create=False):
        _locks.held = held | {root}
        try:
            yield
        finally:
            _locks.held = held


def receipt_path(folder):
    receipts = folder.parent / '.no3d-archived'
    if receipts.is_symlink():
        raise ValueError(f'Archive records folder is a symbolic link: {receipts}')
    return store.child(receipts, folder.name)


def archived_to(folder):
    """A package manually returned to WIP is active again."""
    if folder.exists():
        return None
    record = store.read(receipt_path(folder))
    if record is None:
        return None
    archive = archive_root(folder.parent)
    relative = Path(record['package'])
    if relative.is_absolute() or '..' in relative.parts or relative.name != folder.name:
        raise ValueError(f'Invalid archive record for {folder.name}')
    return archive / relative


def archive_root(root):
    return store.child(root.parent, root.name + ' Archive')


def package_from_file(path):
    source = Path(path)
    if not source.is_absolute():
        raise ValueError('Select a saved WIP library asset')
    folder = source.parent
    if folder.is_symlink() or source.is_symlink() or source != store.current(folder) or not source.is_file():
        raise ValueError('Select an asset in a dedicated WIP asset folder')
    folder = folder.resolve()
    library_roles.require_file_wip(str(folder.parent))
    return folder


def selected_package(context):
    if not context.area or context.area.ui_type != 'ASSETS':
        raise ValueError('Select an asset in the Asset Browser')
    asset = getattr(context, 'asset', None)
    if not asset:
        raise ValueError('Select an asset to archive')
    return _package(asset)


def _package(asset):
    from . import node_versions
    local = asset.local_id
    if local and not local.library:
        if not (node_versions.eligible(local) and node_versions.get(local, 'mode') == 'owner'):
            raise ValueError('Select the exported asset in the WIP library')
        folder = node_versions.package(local)
        if not node_versions.get(local, 'id') or store.history(folder).get('id') != node_versions.get(local, 'id'):
            raise ValueError('The local asset has no matching WIP package')
        return package_from_file(store.current(folder))
    source = bpy.path.abspath(local.library.filepath) if local else asset.full_library_path
    return package_from_file(source or '')


def archive_package(folder, library_paths, *, identity=''):
    folder = package_from_file(store.current(folder))
    root = folder.parent
    archive = archive_root(root)
    if bpy.data.filepath and Path(bpy.data.filepath).resolve().is_relative_to(folder):
        raise ValueError('Close the file inside this asset folder before archiving it')
    with library_lock(root):
        package_from_file(store.current(folder))
        stat = folder.stat()
        if identity and identity != f'{stat.st_dev}/{stat.st_ino}':
            raise ValueError('The selected asset folder was replaced. Select it again.')
        if (folder / '.no3d-revision-pending.json').exists():
            with store.locked(folder, create=False):
                store.recover(folder)
        destination = archive / folder.name
        indexed = [Path(p).resolve() for p in library_paths if p]
        if any(archive.is_relative_to(p) or p.is_relative_to(destination) for p in indexed):
            raise ValueError(f'The archive destination overlaps a registered Asset Library: {destination}')
        archive.mkdir(exist_ok=True)
        if os.path.lexists(destination):
            # Give the older archive and the new package their original filenames.
            bucket = tempfile.mkdtemp(prefix=date.today().isoformat() + '-', dir=archive)
            destination = Path(bucket) / folder.name
        receipt = receipt_path(folder)
        receipt.parent.mkdir(exist_ok=True)
        previous = store.read(receipt)
        store.write(receipt, {'package': str(destination.relative_to(archive)), 'archived_at': store.now()})
        try:
            # Same-volume rename moves all companions and hidden files together.
            folder.rename(destination)
        except OSError:
            if previous is None:
                receipt.unlink(missing_ok=True)
            else:
                store.write(receipt, previous)
            if destination.parent != archive:
                destination.parent.rmdir()
            raise
    return destination


def _selection(context):
    if not context.area or context.area.ui_type != 'ASSETS':
        return []
    selected = list(getattr(context, 'selected_assets', None) or ())
    active = getattr(context, 'asset', None)
    return selected or ([active] if active else [])


def _primary(folder, marks):
    manifest = store.history(folder)
    if manifest:
        return ('node_groups', manifest['current']['asset_name'])
    matches = [key for key in marks if key[1] == folder.name]
    if len(matches) == 1:
        return matches[0]
    if len(marks) == 1:
        # A single mark can itself be a dependency. Account for legacy title
        # changes and the library suffix without assuming every singleton owns it.
        key, = marks
        normalized = re.sub(r'\s*\[no3d(?:\.wip)?\]$', '', key[1], flags=re.I)
        if normalized.casefold() == folder.name.casefold():
            return key
        companion = folder / f'desc_{folder.name}.md'
        if companion.is_file() and not companion.is_symlink():
            title = re.search(r'^title: *"([^"]+)" *$', companion.read_text(encoding='utf8'), re.M)
            if title and title[1] == key[1]:
                return key
    raise ValueError('Unclear package owner. Review the source file')


def _stamp(folder):
    stat = folder.stat()
    path = store.current(folder)
    current = path.stat()
    return (f'{stat.st_dev}/{stat.st_ino}', current.st_ino, current.st_size, current.st_mtime_ns)


def plan_selection(context):
    """Capture typed IDs, never infer an archive from a dependency's container."""
    grouped, skipped, plans = {}, [], []
    for asset in _selection(context):
        try:
            folder = _package(asset)
            local = asset.local_id
            if local and not local.library:
                key = ('node_groups', store.history(folder)['current']['asset_name'])
            else:
                kind = browser_extract.KINDS.get(asset.id_type, asset.id_type.lower() + 's')
                key = (kind, asset.name)
            grouped.setdefault(folder, set()).add(key)
        except (OSError, ValueError, KeyError, RuntimeError) as exc:
            skipped.append(f'{asset.name} — {exc}')
    for folder, keys in grouped.items():
        try:
            file = store.current(folder)
            stamp = _stamp(folder)
            marks = set(inventory(file, True))
            primary = _primary(folder, marks)
            if primary not in marks or not keys <= marks:
                raise ValueError('Stale selection. Refresh the Asset Browser')
            # A selected owner includes every dependency in that same package.
            action = 'MOVE' if primary in keys else 'CLEAR'
            plans.append(dict(folder=str(folder), stamp=list(stamp), action=action,
                              primary=list(primary), keys=[list(k) for k in sorted(keys)]))
        except (OSError, RuntimeError, ValueError, KeyError) as exc:
            skipped.append(f'{folder.name} — {exc}')
    return sorted(plans, key=lambda item: item['folder']), skipped


def _validate(plan):
    folder = Path(plan['folder'])
    file = store.current(folder)
    package_from_file(file)
    if list(_stamp(folder)) != plan['stamp']:
        raise ValueError('Package changed since selection. Select again')
    if bpy.data.filepath and Path(bpy.data.filepath).resolve() == file.resolve():
        raise ValueError('Close the source file before archiving')
    return folder


def _backup(folder, paths):
    archive = archive_root(folder.parent)
    if any(archive.is_relative_to(Path(p).resolve()) for p in paths if p):
        raise ValueError('Archive destination overlaps a registered Asset Library')
    archive.mkdir(exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix='Embedded-', dir=archive))
    source = store.current(folder)
    checksum = store.digest(source)
    name = store.archive(backup, dict(revision=1, sha256=checksum, time=store.now(),
                                      source=str(source)), source)
    store.write(backup / 'source.json', dict(file=str(source), backup=name, sha256=checksum))
    return backup/'Versions'/name, checksum


def _install(job):
    plan = job['plan']
    folder = Path(plan['folder'])
    dest = store.current(folder)
    stage = Path(job['stage'])
    with library_lock(folder.parent):
        _validate(plan)
        manifest = store.history(folder)
        with tempfile.NamedTemporaryFile(dir=folder, prefix='.no3d-clear-', delete=False) as tmp:
            install = Path(tmp.name)
        try:
            shutil.copyfile(stage, install)
            shutil.copymode(dest, install)
            new = store.digest(install)
            if new != store.digest(stage) or store.digest(dest) != job['checksum']:
                raise store.Conflict('File changed during listing cleanup')
            with install.open('rb') as f:
                os.fsync(f.fileno())
            if manifest:
                # Clearing a secondary mark leaves the primary graph fingerprint
                # unchanged. Keep its revision and update the container checksum.
                with store.locked(folder, create=False):
                    manifest = store.recover(folder)
                    if manifest['current']['sha256'] != job['checksum']:
                        raise store.Conflict('Revision changed during listing cleanup')
                    manifest['current']['sha256'] = new
                    journal = folder/'.no3d-revision-pending.json'
                    store.write(journal, dict(old=job['checksum'], new=new, manifest=manifest))
                    os.replace(install, dest)
                    store.recover(folder)
            else:
                os.replace(install, dest)
        finally:
            install.unlink(missing_ok=True)


def _clear_embedded(plans, paths, errors):
    """One isolated worker per batch, and a verified recovery ZIP per source."""
    cleared = 0
    with tempfile.TemporaryDirectory(prefix='no3d-archive-') as tmp:
        root = Path(tmp)
        jobs = []
        for i, plan in enumerate(plans):
            try:
                folder = _validate(plan)
                backup, checksum = _backup(folder, paths)
                jobs.append(dict(plan=plan, source=str(store.current(folder)), backup=str(backup),
                                 checksum=checksum, stage=str(root/f'{i}.blend'),
                                 primary=plan['primary'], remove=plan['keys']))
            except (OSError, ValueError, KeyError, RuntimeError) as exc:
                errors.append(f"{Path(plan['folder']).name} — {exc}")
        if not jobs:
            return 0
        batch, report = root/'jobs.json', root/'results.jsonl'
        batch.write_text(json.dumps(jobs), encoding='utf8')
        worker = Path(__file__).with_name('_archive_listings.py')
        subprocess.run([bpy.app.binary_path, '-b', '--factory-startup', '--disable-autoexec',
                        '-t', '2', '--python-exit-code', '1', '-P', str(worker), '--',
                        str(batch), str(report)], capture_output=True, check=True,
                       timeout=max(120, 30*len(jobs)))
        results = {r['source']: r for r in map(json.loads, report.read_text().splitlines())}
        for job in jobs:
            try:
                result = results[job['source']]
                if result.get('error'):
                    raise ValueError(result['error'])
                _install(job)
                cleared += result['removed']
                print('Embedded listing backup', job['backup'])
            except (OSError, ValueError, KeyError, RuntimeError) as exc:
                errors.append(f"{Path(job['source']).stem} — {exc}")
    return cleared


def run_plans(plans, paths):
    moved, errors = {}, []
    embedded = [p for p in plans if p['action'] == 'CLEAR']
    try:
        cleared = _clear_embedded(embedded, paths, errors) if embedded else 0
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        errors.append(f'Embedded listing cleanup failed — {exc}')
        cleared = 0
    for plan in plans:
        if plan['action'] == 'MOVE':
            try:
                folder = _validate(plan)
                with library_lock(folder.parent):
                    _validate(plan)
                    moved[folder] = archive_package(folder, paths, identity=plan['stamp'][0])
            except (OSError, ValueError) as exc:
                errors.append(f"{Path(plan['folder']).name} — {exc}")
    return moved, cleared, errors


class NO3D_AD_OT_archive_asset(bpy.types.Operator):
    bl_idname = 'asset.no3d_archive_asset'
    bl_label = 'Archive Selected Assets'
    bl_description = ('Move selected primary assets with their history. For embedded assets, '
                      'back up the file and clear only the selected asset marks')

    selection: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(_selection(context))

    def invoke(self, context, event):
        plans, skipped = plan_selection(context)
        if not plans:
            self.report({'WARNING'}, skipped[0] if skipped else 'Select WIP assets to archive')
            return {'CANCELLED'}
        self.selection = json.dumps([plans, skipped])
        return context.window_manager.invoke_props_dialog(self, width=560, confirm_text='Apply')

    def draw(self, context):
        plans, skipped = json.loads(self.selection)
        layout = self.layout
        for action, label in [('MOVE', 'Move whole folders and history'), ('CLEAR', 'Clear embedded asset marks')]:
            items = [p for p in plans if p['action'] == action]
            if not items:
                continue
            box = layout.box()
            unit = 'file' if len(items) == 1 else 'files'
            box.label(text=f'{label} ({len(items)} {unit})', icon='FILE_FOLDER')
            for p in items[:8]:
                names = ', '.join(k[1] for k in p['keys'])
                owner = Path(p['folder']).name
                if action == 'MOVE':
                    box.label(text=owner if len(p['keys']) == 1 else f"{owner}  ·  includes selected dependencies")
                else:
                    box.label(text=f'{names}  ·  in {owner}')
            if len(items) > 8:
                box.label(text=f'And {len(items)-8} more files')
            if action == 'MOVE':
                destinations = {archive_root(Path(p['folder']).parent) for p in items}
                for dest in sorted(destinations):
                    box.label(text=str(dest), icon='FILE_FOLDER')
                box.label(text='Links to moved files may need relinking.', icon='INFO')
            else:
                box.label(text='Keep the dependencies. Back up each original in the WIP archive.')
        if skipped:
            layout.label(text=f'Skipping {len(skipped)} items. {skipped[0]}', icon='ERROR')

    def execute(self, context):
        from . import node_versions, wip_sync
        plans, skipped = plan_selection(context)
        if self.selection and plans != json.loads(self.selection)[0]:
            self.report({'WARNING'}, 'Selection or source changed. Review the selection again')
            return {'CANCELLED'}
        paths = [bpy.path.abspath(lib.path) for lib in context.preferences.filepaths.asset_libraries]
        moved, cleared, errors = run_plans(plans, paths)
        for folder, destination in moved.items():
            if node_versions.requested_root().resolve() == folder.parent:
                for g in bpy.data.node_groups:
                    if node_versions.eligible(g) and node_versions.get(g, 'folder') == folder.name:
                        node_versions.status(g, ARCHIVED, destination)
        if moved or cleared:
            wip_sync._recent_cache = (0.0, '', [])
            try:
                node_versions.refresh_browsers()
            except RuntimeError as exc:
                errors.append(f'Refresh the Asset Browser — {exc}')
        issues = skipped + errors
        summary = f'Archived {len(moved)} folders, cleared {cleared} embedded marks'
        if issues:
            print('Archive review', *issues, sep='\n')
            self.report({'WARNING'}, f'{summary}. {len(issues)} issues. {issues[0]}')
        else:
            self.report({'INFO'}, summary)
        return {'FINISHED'} if moved or cleared else {'CANCELLED'}
