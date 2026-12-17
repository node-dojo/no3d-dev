from playwright.sync_api import sync_playwright
from pathlib import Path
import json
with sync_playwright() as pw:
    chrome=next(Path.home().glob('Library/Caches/ms-playwright/*/*/chrome-headless-shell'))
    browser=pw.chromium.launch(executable_path=str(chrome))
    page=browser.new_page(viewport={'width':1320,'height':920})
    page.goto(Path('../Menu Playground/Menu Playground.html').resolve().as_uri())
    print(page.evaluate('names'))
    design=page.evaluate("""({...state,width:190,design:preset('New Scene',1,['New','New No3d Scene','Copy Settings','Linked Copy','Full Copy'].map((v,i)=>op(v,i===1?'scene.new_no3d':'scene.new')))})""")
    path=Path('New Scene.json')
    path.write_text(json.dumps(design,indent=2))
    page.set_input_files('#file',path)
    page.wait_for_function("state.design.title==='New Scene'")
    print(page.evaluate('python()')[:650])
    for theme in (0,1):
        page.evaluate('i=>{state.themes=[i,2];state.try=true;render()}',theme)
        el=page.locator('.cell[data-theme="0"] [data-id="1"]').first
        el.hover()
        page.mouse.down()
        print(page.evaluate("""Array.from(document.querySelectorAll('.cell [data-id="1"]')).map(e=>[e.innerText,e.scrollWidth,e.clientWidth,getComputedStyle(e).backgroundColor])"""))
        page.mouse.up()
        page.keyboard.press('Escape')
