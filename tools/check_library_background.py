"""Run with --background --factory-startup in a disposable process."""
import bpy, addon_utils, json, sys
from pathlib import Path
from types import SimpleNamespace as Item
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'extensions'))
pkg = 'no3d_asset_developer'
m=addon_utils.enable(pkg,default_set=True)
assert m
bg=m.library_background
ctx=bpy.context
prefs=ctx.preferences.addons[pkg].preferences
theme=ctx.preferences.themes[0]
space=theme.file_browser.space
def color():
    return tuple(round(c*255) for c in space.back)

def palette():
    return {key: (bool if isinstance(site, bool) else tuple)(getattr(owner, prop))
            for key,owner,prop,site in bg._site_slots(theme)}

def rgb(value):
    return tuple(round(c*255) for c in value[:3])

def contrast(a, b):
    def luma(color):
        return sum(weight * (c/12.92 if c <= 0.04045 else ((c+0.055)/1.055)**2.4)
                   for weight,c in zip((0.2126,0.7152,0.0722),color))
    dark,light=sorted((luma(a),luma(b)))
    return (light+0.05)/(dark+0.05)

def check_site():
    colors=palette()
    assert rgb(colors['back'])==(241,240,235)
    assert rgb(colors['text'])==rgb(colors['text_hi'])==(17,17,17)
    assert contrast(colors['text'],colors['back'])>12
    assert colors['alternate'][3]==0
    if 'selected_file' in colors:
        assert contrast(colors['text'],colors['selected_file'])>12
        return
    assert rgb(colors['list.text'])==rgb(colors['list.text_sel'])==(17,17,17)
    assert rgb(colors['list.inner_sel'])==(245,255,0)
    assert not colors['list.show_shaded']
    assert contrast(colors['list.text_sel'],colors['list.inner_sel'])>12
    assert contrast(colors['list.outline_sel'],colors['back'])>12
    assert colors['list.inner'][3]==colors['list.outline'][3]==0
    assert rgb(colors['list.inner'])==rgb(colors['back'])
    assert colors['list.inner_sel'][3]==colors['list.outline_sel'][3]==1
    assert contrast(colors['list.text'],colors['back'])>12

def area(mode,op=None):
    return Item(type="FILE_BROWSER",spaces=Item(active=Item(browse_mode=mode,active_operator=op)))
def role(*areas):
    return bg._role(Item(windows=[Item(screen=Item(areas=areas))]))
picker=area('FILES',True)
files=area('FILES')
library=area('ASSETS')
assert role()==None and role(files)=='picker'
assert role(files,library)==role(library,files)=='library'
assert role(picker,library)==role(library,picker)=='picker'
base=color()
original=palette()
assert prefs.library_background_mode==prefs.picker_background_mode=='THEME'
assert bg._tick() is None
bg._role=lambda wm:'library'
prefs.library_background_mode='SITE'
assert color()==(241,240,235),color()
check_site()
bg._apply(prefs,ctx,'library')
check_site()
bg._role=lambda wm:'picker'
bg._tick()
assert color()==base,color()
assert palette()==original
prefs.picker_background_color=(.2,.4,.6)
assert color()==(51,102,153),color()
bg._role=lambda wm:'library'
bg._tick()
assert color()==(241,240,235)
prefs.library_background_color=(.8,.6,.2)
assert color()==(204,153,51),color()
assert palette()==dict(original,back=tuple(space.back))
prefs.library_background_mode='THEME'
assert color()==base
assert palette()==original and not prefs.browser_color_restore
prefs.library_background_mode='CUSTOM'
assert color()==(204,153,51)
bg._role=lambda wm:None
bg._tick()
assert color()==base
bg._role=lambda wm:'picker'
bg._tick()
assert color()==(51,102,153)
space.back=(.2,.2,.2)
prefs.picker_background_mode='THEME'
assert color()==(51,51,51)
# Simulate a saved background-only override from the previous add-on.
bg._role=lambda wm:'library'
old=palette()
space.back=bg._PAPER
prefs.browser_color_restore=json.dumps(dict(theme=theme.filepath,original=old['back'],applied=tuple(space.back)))
prefs.library_background_mode='SITE'
check_site()
space.text=(.3,.2,.1)
edited=tuple(space.text)
prefs.library_background_mode='THEME'
assert palette()==dict(old,text=edited)
assert not prefs.browser_color_restore
prefs.library_background_mode='CUSTOM'
bg._role=lambda wm:'library'
bg._tick()
assert color()==(204,153,51)
prefs.library_background_mode='SITE'
check_site()
addon_utils.disable(pkg,default_set=True)
assert color()==(51,51,51)
assert palette()==dict(old,text=edited)
assert not bpy.app.timers.is_registered(bg._tick)
print('BG_CHOICES_OK')
