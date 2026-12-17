const fs=require('fs'),{chromium}=require('playwright-core');
(async()=>{
const browser=await chromium.launch();
try {
const p=await browser.newPage({viewport:{width:1380,height:820}});
await p.goto('file://'+process.env.PLAY+'/Menu Playground.html');
let data=JSON.parse(fs.readFileSync(process.env.PLAY+'/Viewport Tools states.json'));
data.design.title='QuasiDraw';data.design.tab='View';data.selected=3;
data.design.rows=['D · Left draw / Right erase','F · Size ↔   Opacity ↕','S · Smooth   Alt · Line','Convert active layer'].map((label,i)=>({kind:i===3?'Operator':'Label',label,target:i===3?'quasidraw.convert':'',icon:i===3?'GREASEPENCIL':'NONE',join:false}));
for (const themes of [[1,3],[0,2]]) {
data.themes=themes;
fs.writeFileSync('QuasiDraw.json',JSON.stringify(data,null,2));
await p.setInputFiles('#file','QuasiDraw.json');
await p.waitForTimeout(250);
await p.click('#try');
const buttons=p.locator('.cell [data-id="3"]');
console.log(themes,await buttons.allTextContents());
await buttons.first().hover(); await p.mouse.down();
console.log('pressed',await p.locator('.cell [data-id="3"].down').count());
await p.mouse.up();await p.click('#try');
}
}finally{await browser.close()}
})();
