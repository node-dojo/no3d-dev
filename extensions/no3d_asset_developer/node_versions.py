"""Node asset checkpoints, optimistic library updates, and offline recovery."""
import hashlib
import json
import logging
import os
import re
from pathlib import Path
import subprocess
import tempfile
import time
import uuid
import zipfile

import bpy

from . import asset_archive, library_roles, node_fingerprint, revision_store as store

DEFAULT_HISTORY_MINUTES = 30
IDLE_SECONDS = 30
MAX_DIRTY_SECONDS = 120

PREFIX = '_no3d_version_'
STATUS = {}
_dirty = {}
_observed = {}
_last_retry = 0
_last_survey = 0
_busy = False


def get(g, key, default=''):
    return g.get(PREFIX + key, default)


def put(g, **values):
    for key, value in values.items():
        if get(g, key) != value:
            g[PREFIX + key] = value


def history_interval_seconds():
    addon = bpy.context.preferences.addons.get(__package__)
    return 60 * getattr(getattr(addon, 'preferences', None), 'history_minutes', DEFAULT_HISTORY_MINUTES)


def default_root():
    return Path.home() / 'NO3D' / 'Asset Autosave'


def recovery_root():
    return default_root().parent / 'Asset Recovery'


def usable(path):
    try:
        library_roles.require_file_wip(str(path))
        return Path(path).is_dir() and os.access(path, os.W_OK)
    except (OSError, ValueError):
        return False


def ensure_local():
    path = default_root()
    path.mkdir(exist_ok=True, parents=True)
    marker = path / library_roles.MARKER_FILENAME
    if not marker.exists():
        if any(path.iterdir()):
            raise ValueError(f'Automatic folder already contains unmanaged files: {path}')
        store.write(marker, dict(schema_version=library_roles.SCHEMA,
                                 library_id=library_roles.WIP_ID, role='wip', verified_at=store.now()))
    library_roles.require_wip(str(path))
    return path


def requested_root():
    from . import wip_sync
    configured = wip_sync.configured_wip_folder()
    return Path(configured) if configured else default_root()


def eligible(g):
    return isinstance(g, bpy.types.NodeTree) and not g.library and g.asset_data is not None


def author(g):
    return any(other != g and get(other, 'id') == get(g, 'id') and
               other.name == get(other, 'owner') and get(other, 'mode') != 'reference'
               for other in bpy.data.node_groups if not other.library)


def advertised_name(path, preferred):
    with bpy.data.libraries.load(str(path), assets_only=True) as (data, _):
        names = list(data.node_groups)
    if preferred in names:
        return preferred
    if len(names) != 1:
        raise ValueError(f'Cannot identify the primary node asset in {path.name}')
    return names[0]


def refresh_browsers():
    wm = bpy.context.window_manager
    if not wm:
        return
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type != 'FILE_BROWSER' or area.ui_type != 'ASSETS':
                continue
            region = next((r for r in area.regions if r.type == 'WINDOW'), None)
            if region:
                with bpy.context.temp_override(window=win, area=area, region=region):
                    if bpy.ops.asset.library_refresh.poll():
                        bpy.ops.asset.library_refresh()
                area.tag_redraw()


def export(g, file, title, origin):
    bpy.data.libraries.write(str(file), {g}, fake_user=True, compress=True, path_remap='ABSOLUTE')
    worker = Path(__file__).with_name('_verify_node_revision.py')
    proc = subprocess.run([bpy.app.binary_path, '--background', '--factory-startup',
                           '--disable-autoexec', '--python-exit-code', '1', '--python', str(worker),
                           '--', str(file), g.name, title, json.dumps(origin)], capture_output=True, text=True, timeout=120)
    if proc.returncode:
        raise RuntimeError('Node export verification failed: ' + (proc.stderr or proc.stdout)[-800:])


def binding(g):
    folder = get(g, 'folder') or g.name
    return folder, get(g, 'title') or folder


def status(g, msg, path):
    STATUS[g.session_uid] = (msg, str(path))
    return msg


def package(g):
    folder, _ = binding(g)
    return store.child(requested_root(), folder)


def queue_dir(root, token):
    key = hashlib.sha256((str(root) + token).encode()).hexdigest()[:24]
    return recovery_root() / key


def pending_dir(g, root):
    token = get(g, 'draft_id')
    if not token or any(other != g and get(other, 'draft_id') == token
                        and other.name == get(other, 'owner') for other in bpy.data.node_groups):
        token = uuid.uuid4().hex
        put(g, draft_id=token)
    return queue_dir(root, token)


def checkpoint(g, **options):
    root = Path(options.pop('root', None) or requested_root())
    if root == default_root():
        ensure_local()
    with asset_archive.library_lock(root):
        return _checkpoint(g, root=root, **options)


def _checkpoint(g, *, root, target=None, title=None, explicit=False, variant=False,
                expected=None, note=None, automatic=False):
    """The same operation serves Mark, idle, save, explicit sync and Sync All."""
    if not eligible(g):
        raise ValueError('Select a local asset-marked node group')
    window_seconds = history_interval_seconds() if automatic and not explicit else 0
    folder_name, display = binding(g)
    folder_name = target or folder_name
    display = title or (folder_name if variant else display)
    folder = store.child(root, folder_name)
    snap = node_fingerprint.snapshot(g)
    old_base = get(g, 'base')
    identity = get(g, 'id')
    competing = bool(identity and get(g, 'owner') != g.name and author(g))
    draft_reason = ''
    if get(g, 'mode') == 'reference' and not explicit:
        if get(g, 'reference') in (snap['fingerprint'], snap.get('legacy_fingerprint')):
            return status(g, 'Earlier working copy', folder)
        draft_reason = 'Changed earlier copy'
    if competing and not explicit:
        draft_reason = 'Independent copy'
    stem = re.sub(r'\.\d{3,}$', '', g.name)
    if not identity and not explicit and stem != g.name and eligible(bpy.data.node_groups.get(stem)):
        draft_reason = 'Choose how to retain this copy'
    if (not explicit and not competing and get(g, 'mode') == 'owner'
            and get(g, 'owner') == display and g.name != display):
        display = g.name
    if variant:
        if folder.exists():
            raise ValueError('Choose an unused name for the variant')
        old_base, identity = '', ''
    online = usable(root)
    archived = asset_archive.archived_to(folder) if online else None
    if archived:
        if explicit:
            raise ValueError(f'This package is archived at {archived}')
        previous = store.history(archived).get('current', {})
        if previous.get('fingerprint') == snap['fingerprint']:
            return status(g, asset_archive.ARCHIVED, archived)
        draft_reason = 'Asset is archived'
    if online and not explicit and get(g, 'draft_id'):
        pending = queue_dir(root, get(g, 'draft_id')) / 'pending.json'
        if pending.is_file():
            replay(pending)
            old_base = get(g, 'base')
            draft_reason = store.read(pending)['reason'] or draft_reason
    if online and (folder / '.no3d-revision-pending.json').exists():
        with store.locked(folder):
            store.recover(folder)
    try:
        manifest = store.history(folder) if online else {}
    except PermissionError:
        manifest, online = {}, False
    head = manifest.get('current', {})
    if (not old_base and identity == manifest.get('id') and head.get('fingerprint')
            and get(g, 'origin_fingerprint') == head['fingerprint']):
        old_base = head['sha256']
    if online and head and (not store.current(folder).is_file()
                            or store.digest(store.current(folder)) != head['sha256']):
        draft_reason = 'Library file changed outside No3d'
        if explicit:
            raise store.Conflict(draft_reason)
    if explicit:
        if not online:
            raise ValueError('Reconnect the selected WIP library to change an asset binding')
        if expected is None:
            expected = store.digest(store.current(folder)) if store.current(folder).exists() else ''
        if manifest:
            identity = manifest['id']
        old_base = expected
        display = title or manifest.get('title', folder_name)
    if not identity:
        identity = uuid.uuid4().hex
    previous = manifest.get('current', {})
    if not explicit and online and not draft_reason:
        if manifest and (manifest['id'] != identity or previous['sha256'] != old_base):
            draft_reason = 'Library revision differs'
        elif not manifest and store.current(folder).is_file() and not old_base:
            draft_reason = 'Existing library asset needs a binding'
    if (online and not draft_reason and previous.get('fingerprint') == snap['fingerprint']
            and previous.get('asset_name') == display):
        if not explicit and old_base != previous['sha256']:
            raise store.Conflict('Select Update Existing to accept the library revision')
        if not window_seconds and previous.get('window_started_at'):
            # Seal the already-synced current file without creating an identical ZIP.
            store.commit(folder, store.current(folder), previous, identity=identity, expected=old_base)
        put(g, id=identity, folder=folder_name, title=display, owner=g.name,
            mode='owner', base=previous['sha256'])
        return status(g, f"Synced to WIP · r{previous['revision']}", folder)
    snap['asset_name'] = display
    snap['note'] = note or node_fingerprint.change_note(previous, snap)
    snap['source_file'] = bpy.data.filepath or '(unsaved)'
    # Stage outside indexed libraries. Only the verified file is installed.
    with tempfile.TemporaryDirectory(prefix='no3d-node-stage-') as tmp:
        stage = Path(tmp) / 'candidate.blend'
        origin = dict(id=identity, folder=folder_name, title=display, owner=display,
                      origin_fingerprint=snap['fingerprint'], mode='owner')
        legacy_asset = None
        alias = previous.get('legacy_name', '')
        if explicit and not manifest and store.current(folder).is_file():
            legacy_asset = advertised_name(store.current(folder), folder_name)
            if display != legacy_asset:
                alias = legacy_asset
        if alias:
            origin['legacy_name'] = alias
            snap['legacy_name'] = alias
        try:
            export(g, stage, display, origin)
        except Exception as exc:
            if not stage.is_file() or not stage.stat().st_size:
                raise
            recovery = pending_dir(g, root)
            recovery.mkdir(parents=True, exist_ok=True)
            archive = recovery / ('unverified-' + snap['fingerprint'] + '.zip')
            temp_zip = recovery / ('.' + uuid.uuid4().hex + '.tmp')
            try:
                with zipfile.ZipFile(temp_zip, 'w') as z:
                    z.write(stage, 'recovery.blend')
                store.verify_archive(temp_zip, 'recovery.blend', store.digest(stage))
                os.replace(temp_zip, archive)
            finally:
                temp_zip.unlink(missing_ok=True)
            return status(g, 'Raw recovery saved · verification failed: ' + str(exc), recovery)
        if online and not draft_reason:
            try:
                result = store.commit(folder, stage, snap, identity=identity, expected=old_base,
                                      title=display, adopt=explicit, legacy_asset=legacy_asset, window_seconds=window_seconds)
            except store.Conflict as exc:
                if explicit:
                    raise
                draft_reason = str(exc)
            except OSError:
                online = False
            else:
                head = result['current']
                put(g, id=identity, folder=folder_name, title=display, mode='owner',
                    owner=g.name, base=head['sha256'])
                update_companions(g, folder)
                try:
                    refresh_browsers()
                except RuntimeError as exc:
                    logging.getLogger(__name__).warning('Library refresh deferred: %s', exc)
                _observed[g.session_uid] = snap['fingerprint']
                if explicit and get(g, 'draft_id'):
                    q = pending_dir(g, root) / 'pending.json'
                    if q.exists():
                        q.unlink()  # The local revision files remain recoverable.
                return status(g, f"Synced to WIP · r{head['revision']}", folder)
        recovery = pending_dir(g, root)
        recovery.mkdir(parents=True, exist_ok=True)
        local = store.child(recovery, folder_name)
        queue_path = recovery / 'pending.json'
        queue = store.read(queue_path) or dict(destination=str(root), folder=folder_name, title=display,
            id=identity, base=old_base, sent=0, reason=draft_reason, draft_id=get(g, 'draft_id'))
        if draft_reason:
            queue['reason'] = draft_reason
        last = store.history(local).get('current', {})
        if (last and queue['sent'] == last.get('generation', last['revision'])
                and not queue['reason'] and identity == queue['id']):
            queue['base'] = old_base
        store.write(queue_path, queue)
        store.commit(local, stage, snap, identity=queue['id'], expected=last.get('sha256', ''),
                     title=display, window_seconds=window_seconds)
        if not competing and get(g, 'mode') != 'reference':
            put(g, id=identity, folder=folder_name, title=display, owner=g.name)
        if archived:
            return status(g, 'Archived · changes saved to local draft', local)
        label = 'Draft saved · choose Update or Variant' if queue['reason'] else 'Saved locally · WIP sync pending'
        return status(g, label, local)


def update_companions(g, folder):
    from . import utils, wip_sync
    from .notes import note_manager
    try:
        utils.export_asset_thumbnail(g, str(folder.parent), overwrite=True, folder_name=folder.name)
        utils.generate_asset_frontmatter(g, str(folder.parent), wip_sync._get_prefs_obj(),
                                         overwrite=False, folder_name=folder.name)
        if note_manager.has_notes(g.name):
            note_manager.export_notes(g.name, str(folder), overwrite=False)
        state = wip_sync._load_state(str(folder.parent))
        wip_sync._record_sync(state, folder.name)
        wip_sync._save_state(str(folder.parent), state)
    except Exception as exc:
        logging.getLogger(__name__).warning('Node revision retained; companion update failed: %s', exc)


def replay(queue_path):
    queue = store.read(queue_path)
    root = Path(queue['destination'])
    if queue['reason'] or not usable(root):
        return
    with asset_archive.library_lock(root):
        folder = store.child(root, queue['folder'])
        if not asset_archive.archived_to(folder):
            _replay(queue_path, queue, folder)


def _replay(queue_path, queue, folder):
    local = store.child(queue_path.parent, queue['folder'])
    manifest = store.history(local)
    if not manifest:
        return
    records = manifest['history'] + [manifest['current']]
    for item in records:
        generation = item.get('generation', item['revision'])
        if generation <= queue['sent']:
            continue
        head = store.history(folder).get('current', {})
        already = head.get('sha256') == item['sha256'] and head.get('fingerprint') == item['fingerprint']
        working = 'archive' not in item and bool(item.get('window_started_at'))
        if already and not working and head.get('window_started_at'):
            store.commit(folder, store.current(folder), head, identity=queue['id'], expected=head['sha256'])
        if not already:
            with tempfile.TemporaryDirectory(prefix='no3d-replay-') as tmp:
                src = store.current(local)
                if 'archive' in item:
                    src = Path(tmp) / 'revision.blend'
                    with src.open('wb') as out:
                        store.verify_archive(local / 'Versions' / item['archive'], store.current(local).name,
                                             item['sha256'], out)
                if store.digest(src) != item['sha256']:
                    raise ValueError('Recovery checksum mismatch')
                info = {k:v for k,v in item.items() if k not in {'sha256','revision','archive','time'}}
                try:
                    result = store.commit(folder, src, info, identity=queue['id'], expected=queue['base'],
                                          title=queue['title'],
                                          window_seconds=history_interval_seconds() if working else 0)
                except store.Conflict as exc:
                    queue['reason'] = str(exc)
                    store.write(queue_path, queue)
                    return
                head = result['current']
        queue.update(sent=generation, base=head['sha256'])
        store.write(queue_path, queue)
        for g in bpy.data.node_groups:
            if get(g, 'draft_id') == queue['draft_id'] and get(g, 'id') == queue['id']:
                put(g, base=head['sha256'])
                status(g, f"Synced to WIP · r{head['revision']}", folder)


def remember_reference(g, owner):
    folder, title = binding(owner)
    put(g, id=get(owner, 'id'), folder=folder, title=title, owner=owner.name, mode='reference',
        base=get(owner, 'base'), reference=node_fingerprint.snapshot(g)['fingerprint'])


def restore(g, revision):
    folder = package(g)
    with asset_archive.library_lock(folder.parent):
        return _restore(g, revision, folder)


def _restore(g, revision, folder):
    manifest = store.history(folder)
    record = next((r for r in manifest.get('history', []) if r['revision'] == revision), None)
    if not record:
        raise ValueError('Choose a revision present in this asset history')
    with tempfile.TemporaryDirectory(prefix='no3d-restore-') as tmp:
        data = Path(tmp) / 'restore.blend'
        with data.open('wb') as out:
            store.verify_archive(folder / 'Versions' / record['archive'], store.current(folder).name,
                                 record['sha256'], out)
        worker = Path(__file__).with_name('_verify_node_revision.py')
        origin = dict(id=manifest['id'], folder=folder.name, owner=manifest['title'], title=manifest['title'],
                      mode='owner', origin_fingerprint=record.get('fingerprint',''),
                      legacy_name=manifest['current'].get('legacy_name',''))
        subprocess.run([bpy.app.binary_path,'-b','--factory-startup','--disable-autoexec',
            '--python-exit-code','1','--python',str(worker),'--',str(data),
            advertised_name(data, record.get('asset_name',folder.name)),manifest['title'], json.dumps(origin)], check=True, capture_output=True, timeout=120)
        info = {k:v for k,v in record.items() if k not in {'revision','sha256','archive','time'}}
        info.update(note=f'Restored revision {revision}', asset_name=manifest['title'], legacy_name=origin['legacy_name'])
        updated = store.commit(folder,data,info,identity=manifest['id'],
                               expected=manifest['current']['sha256'])
    refresh_browsers()
    return status(g, f"Restored r{revision} as r{updated['current']['revision']}", folder)

def note_updates(depsgraph):
    if _busy:
        return
    now = time.monotonic()
    for update in depsgraph.updates:
        tree = update.id.original
        if isinstance(tree, bpy.types.NodeTree):
            first, _ = _dirty.get(tree.session_uid, (now, now))
            _dirty[tree.session_uid] = (first, now)


def dependencies(tree):
    found = set()
    def visit(g):
        if g.session_uid in found:
            return
        found.add(g.session_uid)
        for n in g.nodes:
            dep = getattr(n, 'node_tree', None)
            if isinstance(dep, bpy.types.NodeTree):
                visit(dep)
    visit(tree)
    return found


def tick():
    global _busy, _last_retry, _last_survey
    from . import wip_sync
    if _busy:
        return 1.0
    t = time.monotonic()
    _busy = True
    try:
        if t - _last_retry > 20:
            _last_retry = t
            for q in recovery_root().glob('*/pending.json'):
                try:
                    replay(q)
                except (ValueError, OSError) as exc:
                    wip_sync._set_status('Recovery pending · ' + str(exc))
        if t - _last_survey > 25 and wip_sync._is_auto_enabled('no3d_wip_auto_save'):
            _last_survey = t
            for g in bpy.data.node_groups:
                if eligible(g):
                    sig = node_fingerprint.snapshot(g)['fingerprint']
                    baseline = _observed.get(g.session_uid)
                    if baseline is None:
                        if not _dirty.keys() & dependencies(g):
                            _observed[g.session_uid] = sig
                    elif baseline != sig and g.session_uid not in _dirty:
                        _dirty[g.session_uid] = (t, t)
        ready = {uid for uid,(first,last) in _dirty.items() if t-last >= IDLE_SECONDS or t-first >= MAX_DIRTY_SECONDS}
        if ready and wip_sync._is_auto_enabled('no3d_wip_auto_save'):
            for uid in ready:
                _dirty.pop(uid, None)
            for g in list(bpy.data.node_groups):
                if not eligible(g) or not ready.intersection(dependencies(g)):
                    continue
                try:
                    sig = node_fingerprint.snapshot(g)['fingerprint']
                    if _observed.get(g.session_uid) == sig:
                        continue
                    message = checkpoint(g, automatic=True)
                    if 'verification failed' in message:
                        _dirty[g.session_uid] = (t + 30, t + 30)
                    else:
                        _observed[g.session_uid] = sig
                except Exception as exc:
                    status(g, 'Checkpoint failed · ' + str(exc), default_root())
                    _dirty[g.session_uid] = (t, t + 8)
    except Exception as exc:
        wip_sync._set_status('Node checkpoint failed · ' + str(exc))
    finally:
        _busy = False
    return 1.0


def reset():
    _dirty.clear()
    _observed.clear()
    STATUS.clear()
