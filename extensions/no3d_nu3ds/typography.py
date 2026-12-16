"""Discover every font variation axis and prepare instances outside draw callbacks."""
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import bpy

# Installed Blender extensions provision declared wheels. The source-only
# calibration launcher also supports the exact same bundled pure-Python wheel.
try:
    from fontTools.ttLib import TTFont
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent/'wheels/fonttools-4.59.2-py3-none-any.whl'))
    from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

metadata = {}
ready = {}
pending = {}
failures = {}


def source(settings):
    return bpy.path.abspath(settings.font_path) if settings.font_path else str(Path(__file__).parent/'fonts/Doto-Variable.ttf')


def request_key(settings):
    path = source(settings)
    try:
        stat = Path(path).stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        stamp = (0, 0)
    return path, stamp, settings.font_variations, settings.font_weight


def inspect(path, stamp):
    key = path, stamp
    if key in metadata:
        return metadata[key]
    with TTFont(path, lazy=True, fontNumber=0) as font:
        axes = []
        for axis in font['fvar'].axes if 'fvar' in font else []:
            axes.append({'tag':axis.axisTag, 'name':font['name'].getDebugName(axis.axisNameID) or axis.axisTag,
                         'min':axis.minValue, 'default':axis.defaultValue, 'max':axis.maxValue})
        result = {'axes':axes, 'family':font['name'].getDebugName(1) or Path(path).stem,
                  'digest':hashlib.sha256(Path(path).read_bytes()).hexdigest()}
    metadata[key] = result
    return result


def axis_values(key, info):
    path, stamp, encoded, legacy_weight = key
    saved = json.loads(encoded)
    if not isinstance(saved, dict):
        raise ValueError('Font variations must be an axis/value map')
    builtin = Path(path) == Path(__file__).parent/'fonts/Doto-Variable.ttf'
    values = {}
    for axis in info['axes']:
        default = ({'wght':float(legacy_weight), 'ROND':100}.get(axis['tag'],axis['default']) if builtin else axis['default'])
        value = float(saved.get(axis['tag'], default))
        if not math.isfinite(value):
            raise ValueError('Font axis values must be finite')
        values[axis['tag']] = min(axis['max'], max(axis['min'], value))
    return values


def resolved_path(settings):
    """A draw callback only queues preparation and uses an already ready font."""
    key = request_key(settings)
    if key in ready:
        return ready[key]
    if key not in pending and key not in failures:
        pending[key] = time.monotonic()
    # Built-in 400/fully rounded is available immediately while preparing axes.
    return str(Path(__file__).parent/'fonts/DotoRounded-400.ttf') if not settings.font_path else ''


def prepare(key):
    from . import config
    path, stamp, encoded, legacy_weight = key
    info = inspect(path, stamp)
    values = axis_values(key, info)
    if not info['axes']:
        ready[key] = path
        return
    digest = hashlib.sha256((info['digest']+json.dumps(values,sort_keys=True)).encode()).hexdigest()
    directory = config.library_path().parent/'font-cache'
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory/(digest+'.ttf')
    if not destination.exists():
        temporary = directory/(digest+'.tmp')
        with TTFont(path, fontNumber=0) as font:
            instance = instantiateVariableFont(font, values, inplace=True)
            instance.save(temporary)
        temporary.replace(destination)
    ready[key] = str(destination)


def update_axis(axis, context):
    if not context or not hasattr(context.window_manager,'nu3ds'):
        return
    session = next((s for s in context.window_manager.nu3ds.sessions if s.key==axis.owner),None)
    if session is None or session.font_syncing:
        return
    value = max(axis.minimum,min(axis.maximum,axis.value))
    session.font_syncing=True
    try:
        axis.value=value
        saved=json.loads(session.settings.font_variations)
        saved.update({control.tag:control.value for control in session.font_controls})
        session.settings.font_variations=json.dumps(saved,sort_keys=True)
    finally:
        session.font_syncing=False


def sync_controls(session):
    key = request_key(session.settings)
    signature = repr(key)
    if session.font_controls_key == signature:
        return
    session.font_syncing = True
    try:
        info = inspect(key[0], key[1])
        values = axis_values(key, info)
        session.font_controls.clear()
        for item in info['axes']:
            axis=session.font_controls.add()
            axis.owner=session.key;axis.tag=item['tag'];axis.label=item['name']
            axis.minimum=item['min'];axis.maximum=item['max'];axis.default=item['default'];axis.value=values[item['tag']]
        session.font_error=''
        session.font_controls_key=signature
    except Exception as error:
        session.font_controls.clear();session.font_error='Font unavailable: '+str(error)
        session.font_controls_key=signature
    finally:
        session.font_syncing=False


def housekeeping(wm, immediate=False):
    from . import config
    from . import preview
    live_keys=set()
    if preview.sessions:
        live_keys.add(request_key(preview.default_font))
        resolved_path(preview.default_font)
    for session in wm.nu3ds.sessions:
        sync_controls(session)
        key=request_key(session.settings)
        live_keys.add(key)
        resolved_path(session.settings)
    for key in list(pending):
        if key not in live_keys:
            pending.pop(key,None)
            continue
        if not immediate and time.monotonic()-pending[key]<.2:
            continue
        try:
            prepare(key)
        except Exception as error:
            failures[key]=str(error)
        pending.pop(key,None)
        for session in wm.nu3ds.sessions:
            if request_key(session.settings)==key and key in failures:
                session.font_error='Font preparation failed: '+failures[key]
        config.redraw(context=bpy.context)
        if not immediate:
            break  # One debounced preparation per tick, never in the draw loop.


def clear():
    metadata.clear();ready.clear();pending.clear();failures.clear()
