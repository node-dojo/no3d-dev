"""Move complete WIP asset packages outside Blender's indexed libraries."""
import os
import tempfile
import threading
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import bpy
from bpy.props import StringProperty

from . import library_roles, revision_store as store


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
    from . import node_versions
    if not context.area or context.area.ui_type != 'ASSETS':
        raise ValueError('Select an asset in the Asset Browser')
    asset = getattr(context, 'asset', None)
    if not asset:
        raise ValueError('Select an asset to archive')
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


class NO3D_AD_OT_archive_asset(bpy.types.Operator):
    bl_idname = 'asset.no3d_archive_asset'
    bl_label = 'Archive Asset'
    bl_description = 'Move the selected WIP folder and its version history to the sibling archive'

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    identity: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        try:
            selected_package(context)
            return True
        except (OSError, ValueError) as exc:
            cls.poll_message_set(str(exc))
            return False

    def invoke(self, context, event):
        folder = selected_package(context)
        self.source = str(folder)
        stat = folder.stat()
        self.identity = f'{stat.st_dev}/{stat.st_ino}'
        return context.window_manager.invoke_props_dialog(self, width=520, confirm_text='Archive Asset')

    def draw(self, context):
        folder = Path(self.source)
        self.layout.label(text=folder.name, icon='FILE_FOLDER')
        self.layout.label(text='Move the whole folder and its version history to')
        self.layout.label(text=str(archive_root(folder.parent)))
        self.layout.label(text='Files linked to the old path may need relinking.')

    def execute(self, context):
        from . import node_versions, wip_sync
        try:
            folder = selected_package(context)
            if self.source and str(folder) != self.source:
                raise ValueError('The selected asset folder changed. Select it again.')
            paths = [bpy.path.abspath(lib.path) for lib in context.preferences.filepaths.asset_libraries]
            destination = archive_package(folder, paths, identity=self.identity)
        except (ValueError, OSError) as exc:
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        wip_sync._recent_cache = (0.0, '', [])
        if node_versions.requested_root().resolve() == folder.parent:
            for g in bpy.data.node_groups:
                if node_versions.eligible(g) and node_versions.get(g, 'folder') == folder.name:
                    node_versions.status(g, ARCHIVED, destination)
        try:
            node_versions.refresh_browsers()
        except RuntimeError as exc:
            self.report({'WARNING'}, f'Archived to {destination}. Refresh the Asset Browser: {exc}')
        else:
            self.report({'INFO'}, f'Archived to {destination}')
        return {'FINISHED'}
