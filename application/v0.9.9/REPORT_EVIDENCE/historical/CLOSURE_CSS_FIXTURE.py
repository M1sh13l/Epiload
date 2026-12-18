from pathlib import Path
from playwright.sync_api import sync_playwright
import re
css=(Path(__file__).resolve().parents[1]/'frontend/src/styles.css').read_text()
html='''<main><div class="card"><p class="muted" id="muted">Muted</p><span class="level l2" id="l2">L2</span><span class="triage-badge l3" id="l3">L3</span><span class="triage-badge l4" id="l4">L4</span><span class="news high" id="news">High</span><span class="tag warn" id="warn">Warning</span><span class="tag" id="good">Good</span><span class="tag orange" id="orange">Orange</span><button class="primary" id="primary">Submit</button><div class="stepper"><ol><li class="done"><span id="done">1</span></li></ol></div><div class="jstep done"><span class="jn" id="jdone">2</span></div><button class="bed bed-occupied" disabled id="bed">Occupied</button></div></main>'''
def lum(rgb):
 vals=[int(x)/255 for x in re.findall(r'\d+',rgb)[:3]]
 return sum(a*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for a,v in zip((.2126,.7152,.0722),vals))
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'],timeout=8000);p=b.new_page();p.set_content('<style>'+css+'</style>'+html)
 for theme in ('light','dark'):
  p.evaluate('(x)=>document.documentElement.dataset.theme=x',theme)
  for id in ('muted','l2','l3','l4','news','warn','good','orange','primary','done','jdone'):
   fg,bg=p.locator('#'+id).evaluate('''e=>{let x=e,b=getComputedStyle(x).backgroundColor;while(b==='rgba(0, 0, 0, 0)'&&x.parentElement){x=x.parentElement;b=getComputedStyle(x).backgroundColor}return [getComputedStyle(e).color,b]}''')
   a,c=sorted([lum(fg),lum(bg)]);ratio=(c+.05)/(a+.05);print(theme,id,round(ratio,2));assert ratio>=4.5,(theme,id,fg,bg,ratio)
  assert p.locator('#bed').evaluate('e=>e.disabled&&getComputedStyle(e).opacity==="1"')
 b.close()
print('22 foreground/background pairs >= 4.5:1; disabled-bed opacity preserved in both themes. Static Chromium fixture only, not EpiLoad rendering or axe conformance.')
