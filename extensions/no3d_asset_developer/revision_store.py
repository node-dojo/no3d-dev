"""Crash-recoverable, append-only revision history for one WIP asset folder."""
import hashlib
import json
import os
import shutil
import tempfile
import uuid
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

MANIFEST = '.no3d-versions.json'


class Conflict(ValueError):
    """The source and the on-disk current revision have diverged."""


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def child(root, name):
    root = Path(root)
    if (not name or name in ('.', '..') or '/' in name or '\\' in name
            or name.startswith('.') or os.path.isabs(name)):
        raise ValueError(f'Invalid asset folder: {name!r}')
    path = root / name
    if path.is_symlink():
        raise ValueError(f'Asset path is a symbolic link: {path}')
    return path


def read(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf8'))
    except FileNotFoundError:
        return default


def write(path, value):
    path = Path(path)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, prefix='.no3d-', delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(value, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


@contextmanager
def locked(folder, *, create=True):
    if create:
        folder.mkdir(parents=True, exist_ok=True)
    with (folder / '.no3d-revision.lock').open('a+b') as f:
        if os.name == 'nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        yield


def current(folder):
    return child(folder, folder.name + '.blend')


def history(folder):
    return read(folder / MANIFEST, {})


def archive(folder, record, current_path):
    versions = child(folder, 'Versions')
    versions.mkdir(exist_ok=True)
    name = f"r{record['revision']:04d}--{record['sha256'][:12]}.zip"
    out = child(versions, name)
    if not out.exists():
        tmp = versions / ('.' + uuid.uuid4().hex + '.tmp')
        try:
            with zipfile.ZipFile(tmp, 'w', allowZip64=True) as z:
                z.write(current_path, current_path.name)
                z.writestr('revision.json', json.dumps(record, indent=2))
            verify_archive(tmp, current_path.name, record['sha256'])
            os.replace(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)
    else:
        verify_archive(out, current_path.name, record['sha256'])
    return name


def verify_archive(path, member, expected, output=None):
    h = hashlib.sha256()
    with zipfile.ZipFile(path) as z, z.open(member) as src:
        for block in iter(lambda: src.read(1024 * 1024), b''):
            h.update(block)
            if output is not None:
                output.write(block)
    if h.hexdigest() != expected:
        raise ValueError(f'History checksum mismatch: {path}')


def recover(folder):
    journal = folder / '.no3d-revision-pending.json'
    tx = read(journal)
    if tx:
        dest = current(folder)
        actual = digest(dest) if dest.exists() else ''
        if actual == tx['new']:
            write(folder / MANIFEST, tx['manifest'])
        elif actual != tx['old']:
            raise Conflict(f'Current file changed during a transaction: {dest}')
        journal.unlink()
    return history(folder)


def commit(folder, staged, info, *, identity, expected, adopt=False, title=None, legacy_asset=None,
           window_seconds=0):
    """Install a verified staged file. expected is the authoring copy's last known head."""
    folder = Path(folder)
    with locked(folder):
        manifest = recover(folder)
        dest = current(folder)
        actual = digest(dest) if dest.is_file() else ''
        head = manifest.get('current', {})
        if manifest and (manifest['id'] != identity or actual != head['sha256']):
            raise Conflict('The file or its identity changed outside this authoring copy')
        if actual != expected or (actual and not manifest and not adopt):
            raise Conflict('A newer library revision exists')
        if (head and info.get('fingerprint') and
                all(info.get(key) == head.get(key) for key in ('fingerprint', 'asset_name', 'legacy_name'))):
            if not window_seconds and head.pop('window_started_at', None) is not None:
                head['generation'] = head.get('generation', head['revision']) + 1
                write(folder / MANIFEST, manifest)
            return manifest
        if not manifest:
            manifest = {'schema': 1, 'id': identity, 'title': title or folder.name,
                        'history': []}
        timestamp = now()
        started = head.get('window_started_at')
        within_window = False
        if window_seconds and started:
            elapsed = datetime.fromisoformat(timestamp) - datetime.fromisoformat(started)
            within_window = 0 <= elapsed.total_seconds() < window_seconds
        if actual and not within_window:
            if not head:
                head = {'revision': 1, 'sha256': actual,
                        'time': datetime.fromtimestamp(dest.stat().st_mtime, timezone.utc).isoformat(),
                        'note': 'Existing WIP export', 'asset_name': legacy_asset or folder.name}
            manifest['history'].append(dict(head, archive=archive(folder, head, dest)))
        sha = digest(staged)
        if title:
            manifest['title'] = title
        revision = head['revision'] if within_window else head.get('revision', 0) + 1
        # Recovery queues acknowledge individual writes, even when the visible revision stays open.
        generation = head.get('generation', head.get('revision', 0)) + 1
        record = dict(info, sha256=sha, time=timestamp, revision=revision, generation=generation)
        record.pop('window_started_at', None)
        if window_seconds:
            record['window_started_at'] = started if within_window else timestamp
        manifest['current'] = record
        journal = folder / '.no3d-revision-pending.json'
        with tempfile.NamedTemporaryFile(dir=folder, prefix='.no3d-install-', delete=False) as f:
            install = Path(f.name)
        try:
            shutil.copyfile(staged, install)
            if digest(install) != sha:
                raise IOError('Staged copy verification failed')
            with install.open('rb') as f:
                os.fsync(f.fileno())
            write(journal, {'old': actual, 'new': sha, 'manifest': manifest})
            os.replace(install, dest)
            write(folder / MANIFEST, manifest)
            journal.unlink()
        finally:
            install.unlink(missing_ok=True)
        return manifest
