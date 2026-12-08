"""Stage a verified node revision in an existing member product's delivery shape."""
import array
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

import bpy

from . import library_roles, node_fingerprint, node_versions, revision_store as store, utils

PENDING = '.no3d-member-pending.json'


def source_signature(asset):
    return node_fingerprint.snapshot(asset)['fingerprint']


def still_current(asset, member):
    if source_signature(asset) != member['source_fingerprint']:
        return False
    with tempfile.TemporaryDirectory(prefix='no3d-thumbnail-check-') as tmp:
        path = utils.export_asset_thumbnail(asset, tmp, folder_name='preview')
        return bool(path and store.digest(path) == member['thumbnail_sha256'])


def catalog_file(folder, name):
    if not name or Path(name).name != name or name.startswith('.'):
        raise ValueError('Invalid member delivery filename')
    result = folder / name
    if result.is_symlink():
        raise ValueError('Member delivery is a symbolic link')
    return result


def atomic_copy(source, dest):
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix='.no3d-', delete=False) as stream:
        tmp = Path(stream.name)
    try:
        shutil.copyfile(source, tmp)
        if dest.exists():
            shutil.copymode(dest, tmp)
        else:
            tmp.chmod(0o644)
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def rollback(folder):
    marker = folder / PENDING
    if not marker.is_file():
        return
    journal = store.read(marker)
    backup = Path(journal['backup']).resolve()
    if not backup.is_relative_to(folder.parent.parent / '.no3d-member-backups'):
        raise ValueError('Invalid member backup path')
    for entry in journal['files']:
        dest = catalog_file(folder, entry['name'])
        actual = store.digest(dest) if dest.exists() else None
        if actual not in (entry['before'], entry['after']):
            raise ValueError(f'Concurrent edit to {dest.name}; preserved backup at {backup}')
        if entry['before'] and store.digest(backup / dest.name) != entry['before']:
            raise ValueError(f'Incomplete member backup at {backup}')
    for entry in journal['files']:
        dest = catalog_file(folder, entry['name'])
        if entry['before']:
            atomic_copy(backup / dest.name, dest)
        else:
            dest.unlink(missing_ok=True)
    marker.unlink()


def install(folder, replacements, expected):
    backup_root = folder.parent.parent / '.no3d-member-backups' / folder.name
    backup = backup_root / uuid.uuid4().hex
    backup.mkdir(parents=True)
    files = []
    for dest, src in replacements:
        before = store.digest(dest) if dest.exists() else None
        if before != expected[dest]:
            raise ValueError('Catalog changed while preparing the update. Review it again.')
        if before:
            shutil.copy2(dest, backup / dest.name)
        files.append(dict(name=dest.name, before=before, after=store.digest(src)))
    journal = dict(backup=str(backup), files=files)
    store.write(backup / 'receipt.json', journal)
    store.write(folder / PENDING, journal)
    try:
        for dest, src in replacements:
            atomic_copy(src, dest)
        if any(store.digest(dest) != entry['after'] for (dest, _), entry in zip(replacements, files)):
            raise ValueError('Member package readback failed')
        (folder / PENDING).unlink()
    except BaseException:
        rollback(folder)
        raise


def prepare(asset, product, library, run, dependency_folder=''):
    library_roles.require_staged(str(library))
    folder = Path(product['_folder_path'])
    if folder.is_symlink() or folder.resolve().parent != Path(library).resolve():
        raise ValueError('Select a product in the configured staged library')
    with store.locked(folder, create=False):
        rollback(folder)
        return _prepare(asset, folder, Path(product['_json_path']), product['handle'], run, dependency_folder)


def _prepare(asset, folder, json_path, handle, run, dependency_folder):
    if not node_versions.eligible(asset) or node_versions.get(asset, 'mode') == 'reference':
        raise ValueError('Select the current local node asset')
    product = store.read(json_path)
    if product.get('handle') != handle or product.get('status') != 'active':
        raise ValueError('The target must be an existing active member product')
    fields = {f['key']: f for f in product.get('metafields', [])}
    blends = list(folder.glob('*.blend'))
    if len(blends) != 1:
        raise ValueError('Member delivery must have one unambiguous .blend file')
    blend = catalog_file(folder, fields.get('blend_file', {}).get('value') or blends[0].name)
    if blend != blends[0]:
        raise ValueError('Declared member download differs from the .blend on disk')
    thumb_name = product.get('thumbnail_image') or fields.get('thumbnail', {}).get('value') or ('icon_' + folder.name + '.png')
    if Path(thumb_name).suffix.lower() != '.png':
        thumb_name = 'icon_' + folder.name + '.png'
    icon = catalog_file(folder, thumb_name)
    expected = {p: store.digest(p) if p.exists() else None for p in (json_path, blend, icon)}
    msg = node_versions.checkpoint(asset)
    wip = node_versions.package(asset)
    head = store.history(wip).get('current', {})
    sig = source_signature(asset)
    if (node_versions.get(asset, 'mode') != 'owner' or not head or head['fingerprint'] != sig
            or node_versions.get(asset, 'base') != head['sha256'] or store.digest(store.current(wip)) != head['sha256']):
        raise ValueError('A verified current WIP revision is required. ' + msg)
    dashboard = product.setdefault('dashboard', {})
    previous = dashboard.get('member_update') or {}
    previous_id = previous.get('source_id')
    source_id = node_versions.get(asset, 'id')
    if previous_id and previous_id != source_id:
        raise ValueError('This member product is already bound to a different WIP asset')
    with tempfile.TemporaryDirectory(prefix='no3d-member-') as tmp:
        work = Path(tmp)
        exported = utils.export_asset_thumbnail(asset, tmp, folder_name='preview')
        if not exported or not Path(exported).is_file():
            raise ValueError('Set a thumbnail on the selected node asset first')
        thumbnail = Path(exported)
        thumb_hash = store.digest(thumbnail)
        if (previous.get('revision_sha256') == head['sha256'] and previous.get('thumbnail_sha256') == thumb_hash
                and expected[icon] == thumb_hash and expected[blend] == previous.get('blend_sha256')):
            return product, 'Member package already matches the current revision'
        output = work / 'member.blend'
        cmd = [bpy.app.binary_path, '-b', '--factory-startup', '--disable-autoexec', '--python-exit-code', '1',
               '--python', str(Path(__file__).with_name('_member_package.py')), '--', str(blend),
               str(store.current(wip)), str(output), head['asset_name'], dependency_folder]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
        if proc.returncode:
            errors = [line for line in (proc.stderr + '\n' + proc.stdout).splitlines()
                      if line.startswith(('ValueError:', 'RuntimeError:', 'Error: Unable'))]
            raise ValueError(errors[-1] if errors else 'Member package verification failed')
        receipt = next(json.loads(s.split('=', 1)[1]) for s in proc.stdout.splitlines() if s.startswith('NO3D_MEMBER_PACKAGE='))
        pixels = array.array('i', asset.preview.image_pixels)
        if hashlib.sha256(pixels.tobytes()).hexdigest() != receipt['preview_sha256']:
            raise ValueError('The WIP tile differs from the selected preview. Sync the asset again.')
        ok, outcome = run(['member-identity', '--product', handle, '--expected-folder', str(folder)])
        if not ok:
            raise ValueError(outcome[-400:])
        identity = json.loads(outcome.splitlines()[-1])['product_id']
        linked = asset.get('no3d_product_id')
        if linked and linked != identity:
            raise ValueError('Selected WIP asset already belongs to a different member product')
        product.setdefault('metadata', {}).setdefault('solvet', {}).update(product_id=identity, identity_schema='solvet.identity/v0.1')
        dashboard.update(blender_asset_name=asset.name, staged_at=store.now())
        dashboard['member_update'] = dict(receipt, source_id=source_id, revision_sha256=head['sha256'],
            source_fingerprint=sig, blend=blend.name, blend_sha256=store.digest(output),
            thumbnail=icon.name, thumbnail_sha256=thumb_hash)
        product['thumbnail_image'] = icon.name
        if 'thumbnail' in fields:
            fields['thumbnail']['value'] = icon.name
        else:
            product.setdefault('metafields', []).append(dict(namespace='no3d_tools', key='thumbnail',
                type='single_line_text_field', value=icon.name))
        # Legacy URL-only records can't detect changed bytes. Retain the URL
        # as a baseline until Cloudinary returns the new versioned URL.
        hosted = product.setdefault('hosted_media', {})
        if isinstance(hosted.get(icon.name), str):
            hosted[icon.name] = dict(url=hosted[icon.name], checksum=expected[icon] or 'unknown')
        metadata = work / 'product.json'
        store.write(metadata, product)
        install(folder, [(blend, output), (icon, thumbnail), (json_path, metadata)], expected)
        return product, 'Member package and thumbnail verified locally'
