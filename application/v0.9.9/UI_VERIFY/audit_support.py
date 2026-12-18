"""EpiLoad 0.9.6 local UI auditor. No application-source or live business-record writes."""
import argparse, collections, contextlib, datetime as dt, getpass, hashlib, html, json, os, re, shutil, socket, sqlite3, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw

HERE=Path(__file__).resolve().parent
VIEWPORTS={'desktop':(1440,900),'tablet':(820,1180),'mobile':(390,844)}
# Contract independently extracted from frontend/src/App.tsx v0.9.6.
ROUTES={'/patients':['patient.list'],'/transfers':['transfer.view'],'/beds':['beds.board'],'/outpatients':['outpatient.view'],'/assignments':['assignments.view'],'/ward':['ward.board'],'/staff':['staff.manage.hospital','resources.manage'],'/audit':['audit.read'],'/admin':['admin.users'],'/models':['admin.system'],'/nursing':['nursing.overview'],'/schedule':['schedule.request','schedule.physicians']}
API_PERMS={'/api/patients':'patient.list','/api/bed-board':'beds.board','/api/assignments':'assignments.view','/api/ward/board':'ward.board','/api/nursing/overview':'nursing.overview','/api/outpatients':'outpatient.view','/api/transfer-center':'transfer.view','/api/admin/users':'admin.users','/api/admin/system':'admin.system','/api/model-info':'admin.system','/api/audit':'audit.read'}
UNGUARDED=['/overview','/forecasts','/alerts','/resources']
NAV={
 'nurse':['/','/patients','/outpatients','/assignments','/transfers','/schedule'],
 'clinician':['/','/ward','/patients','/outpatients','/schedule','/transfers'],
 'coordinator':['/','/patients','/beds','/overview'], 'bed_manager':['/','/transfers'], 'resource_officer':['/','/beds'], 'dispatcher':['/'], 'transport':['/'],
 'manager':['/','/transfers','/beds','/staff','/forecasts','/resources','/alerts','/audit'], 'regional':['/','/transfers','/forecasts','/alerts','/audit'], 'admin':['/','/admin','/resources','/forecasts','/alerts','/audit','/models']}
PERMISSION_CONTRACT=json.loads((HERE/'permission_contract.json').read_text(encoding='utf-8'))
AUTH_POST={'/api/auth/login','/api/auth/logout','/api/auth/activity'}
KNOWN_STATUS={'Full':'bad','High occupancy':'warn','Needs verification':'warn','Normal':'good','Available':'good','Unavailable':'bad','Declined':'bad','Cancelled':'bad','Reserved':'warn','Pending':'warn','Arrived':'good','Admitted':'good'}
EXPECTED_PERSONAS={'staff_nurse','charge_nurse','head_nurse','director_of_nursing','resident','specialist','consultant','coordinator','manager','bed_manager','resource_officer','dispatcher','transport','regional','admin'}
# Only explicitly read-only display controls. No generic button clicking.
SAFE_BUTTONS={'View archived ED simulation','Hide archived ED simulation','Add patient','＋ Add patient'}

class AuditSetupError(RuntimeError):
    pass

def valid_root(p):
    return (p/'backend'/'epiload'/'main.py').is_file() and (p/'frontend'/'src'/'App.tsx').is_file()
def locate_root(arg):
    if arg:
        p=Path(arg).expanduser().resolve()
        if not valid_root(p): raise AuditSetupError('Invalid EpiLoad root')
        return p
    for p in [HERE,HERE.parent,*HERE.parents]:
        if valid_root(p): return p
    p=Path(input('Paste the path to your extracted EpiLoad folder: ').strip().strip('"')).expanduser().resolve()
    if not valid_root(p): raise AuditSetupError('Invalid EpiLoad root')
    return p

def safe_path(url):
    # Strip query, fragment, raw patient/employee IDs, non-local host and all arbitrary segments.
    path=urlsplit(url).path
    for pattern,replacement in [(r'/patients/[^/]+','/patients/:id'),(r'/staff/[^/]+','/staff/:id'),(r'/hospitals/[^/]+','/hospitals/:id'),(r'/forecasts/[^/]+','/forecasts/:id'),(r'/transfers/[^/]+','/transfers/:id'),(r'/assets/.*','/assets/:file')]: path=re.sub(pattern,replacement,path)
    # Never export unexpected user-controlled URLs.
    if re.search(r'[^a-zA-Z0-9_:/.-]',path) or len(path)>130: return '[other route]'
    allowed={'api','patients',':id','staff','hospitals','forecasts','transfers','assets',':file','auth','login','logout','activity','me','network','health','layout','equipment','ed','chart','notes','messages','care-plans','admin','users','system','settings','routes','audit','model-info','bed-board','assignments','ward','board','nursing','overview','incidents','outpatients','clinics','physician','worklist','schedule','unit','oncall','colleagues','requests','physicians','education','accounts','research','ed-forecast','transfer-center','operational-review','alerts','profile','candidates','transfer-review','resources','beds','models','brand','logo-icon.png','logo-full.png','favicon.ico'}
    return path if all(s in allowed for s in path.split('/') if s) else '[other route]'

def slug(s): return re.sub(r'[^a-zA-Z0-9_-]+','-',s).strip('-')[:65] or 'home'
def utc(): return dt.datetime.now(dt.timezone.utc).isoformat()
def health(port):
    with urlopen(f'http://127.0.0.1:{port}/api/health',timeout=4) as r: return json.load(r)
def backup(src,dest):
    # Online Backup API, not filesystem copy of a possibly active WAL database.
    a=sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True,timeout=5); b=sqlite3.connect(dest)
    try:
        a.backup(b,pages=128,sleep=.05)
        if b.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise AuditSetupError('SQLite snapshot integrity failed')
    finally:
        a.close();b.close()
def creds(path):
    text=path.read_text(encoding='utf-8') if path.exists() else ''
    a=re.search(r'^admin password: (.+)$',text,re.M); d=re.search(r'^demo accounts .*password: (.+)$',text,re.M)
    return (a.group(1).strip() if a else getpass.getpass('Admin password (local only): '),d.group(1).strip() if d else getpass.getpass('Demo password (local only): '))
def roster(db, all_accounts=False):
    with contextlib.closing(sqlite3.connect(db)) as c:
        rows=c.execute('''SELECT a.username,a.role,a.hospital_id,coalesce(s.position,''),coalesce(d.kind,''),a.active,a.approval_status,a.must_change_password FROM account a LEFT JOIN staff s ON s.id=a.staff_id LEFT JOIN department d ON d.id=s.department_id ORDER BY a.username''').fetchall()
    # Only built-in demo identities, not arbitrary locally-added employee accounts.
    rows=[r for r in rows if re.fullmatch(r'admin|regional|jed\d\d-(?:nurse|icu-nurse|charge-nurse|head-nurse|icu-head-nurse|cno|clinician|icu-clinician|manager|coordinator|bed-manager|resource-officer|dispatcher|transport)',r[0])]
    groups=collections.defaultdict(list)
    for r in rows: groups[(r[1],r[3],r[4])].append(r)
    selected={}
    for group in groups.values():
        r=sorted(group,key=lambda r:(not (r[5] and r[6]=='approved' and not r[7]),r[2]!='JED06',r[0]))[0];selected[r[0]]=r
    for r in rows:
        if all_accounts or r[1]=='manager' or r[0] in ('jed02-nurse','jed06-nurse','jed06-clinician','jed06-icu-clinician'): selected[r[0]]=r
    return list(selected.values()), rows

def capacity_reference(d):
    staffed=min(d['physical']-d['out_of_service'],d['nurses_on_shift']*d['beds_per_nurse'])
    return {'staffed':staffed,'available':min(d['free_physical'],max(0,staffed-d['occupied']-d['reserved'])),'rate':round(100*d['occupied']/staffed,2) if staffed else None}

def contact_sheets(out,shots):
    directory=out/'contact_sheets';directory.mkdir(exist_ok=True)
    for i in range(0,len(shots),12):
        group=shots[i:i+12]; sheet=Image.new('RGB',(1440,4*280),'#e5e7eb'); draw=ImageDraw.Draw(sheet)
        for j,s in enumerate(group):
            x=(j%3)*480;y=(j//3)*280
            with Image.open(out/s['file']) as im:
                im.thumbnail((464,235));sheet.paste(im,(x+(480-im.width)//2,y+3))
            draw.text((x+8,y+242),f"{s['id']} {s['account']} {s['device']}/{s['theme']}"[:74],fill='#111827');draw.text((x+8,y+258),f"{s['route']} {s['state']}"[:74],fill='#111827')
        sheet.save(directory/f'sheet-{i//12+1:03}.jpg',quality=84)

def export_report(out,report):
    counts=collections.Counter(x['status'] for x in report['checks']);report['summary']=dict(counts)
    (out/'audit.json').write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding='utf-8')
    esc=lambda v:html.escape(str(v))
    rows=''.join('<tr>'+''.join(f'<td>{esc(x.get(k,""))}</td>' for k in ('status','account','device','theme','route','state','check','detail'))+'</tr>' for x in report['checks'])
    galleries=''.join(f'<figure><a href="{esc(s["file"])}"><img loading="lazy" src="{esc(s["file"])}"></a><figcaption>{esc(s["id"]+" "+s["account"]+" "+s["route"]+" "+s["state"]+" "+s["device"]+" "+s["theme"])}</figcaption></figure>' for s in report['screenshots'])
    contact_sheets(out,report['screenshots'])
    sheets=' '.join(f'<a href="contact_sheets/sheet-{i+1:03}.jpg">sheet-{i+1:03}</a>' for i in range((len(report['screenshots'])+11)//12))
    (out/'REPORT.html').write_text(f'''<!doctype html><meta charset="utf-8"><title>EpiLoad UI audit</title><style>body{{font:15px Arial,sans-serif;margin:24px;background:#f8fafc;color:#17202a}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #cbd5e1;padding:6px;vertical-align:top;overflow-wrap:anywhere}}th{{background:#e2e8f0}}figure{{display:inline-block;width:300px;vertical-align:top}}img{{max-width:300px;max-height:260px}}h1,h2{{color:#0d615e}}</style><h1>EpiLoad browser audit</h1><p>Actual run: {esc(report['started'])} | {esc(report.get('version','unknown'))}</p><p>Counts: {esc(dict(counts))}. These are checks, not a release or accessibility certification.</p><p>Open audit.json for machine-readable evidence; review all screenshots before sharing. Live instance not authenticated; isolated copy used for browser requests.</p><p><a href="#gallery">Jump to screenshots</a> | Contact sheets: {sheets or 'none'}</p><h2>Coverage and findings</h2><table><tr>{''.join('<th>'+k+'</th>' for k in ('Status','Account','Device','Theme','Route','State','Check','Detail'))}</tr>{rows}</table><h2 id="gallery">Screenshots</h2>{galleries}''',encoding='utf-8')
    archive=out.with_suffix('.zip')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for name in ('audit.json','REPORT.html','progress.json','checkpoint.json'):
            p=out/name
            if p.is_file():z.write(p,name)
        for shot in report['screenshots']:
            p=(out/shot['file']).resolve()
            if p.is_relative_to(out.resolve()/'screenshots') and p.is_file():z.write(p,p.relative_to(out.resolve()))
        for i in range((len(report['screenshots'])+11)//12):
            p=out/'contact_sheets'/f'sheet-{i+1:03}.jpg'
            if p.is_file():z.write(p,p.relative_to(out))
    return archive

class Audit:
    def __init__(self,out,report,base,axe,secrets):
        self.out=out;self.report=report;self.base=base;self.axe=axe;self.secrets=[x for x in secrets if x];self.meta={};self.events=[];self.tags=collections.defaultdict(set);self.expected_denials=False;self.image_bytes=0;self.image_budget=380*1024*1024;self.theme_colors=collections.defaultdict(dict)
    def check(self,status,check,detail='',**extra):
        self.report['checks'].append(dict(self.meta,status=status,check=check,detail=detail,**extra))
    def guard(self,route):
        r=route.request; u=urlsplit(r.url); p=u.path
        if u.scheme not in ('http','https') or u.netloc!=urlsplit(self.base).netloc:
            self.events.append(('BLOCKED','external request','External origin blocked (URL omitted)'));route.abort();return
        if r.method not in ('GET','HEAD','OPTIONS') and not (r.method=='POST' and p in AUTH_POST):
            self.events.append(('FAIL','mutation guard',f'{r.method} {safe_path(r.url)} blocked'));route.abort();return
        route.continue_()
    def install_events(self,p):
        def response(r):
            if r.status>=400 and not (self.expected_denials and r.status in (401,403)):
                self.events.append(('FAIL','HTTP response',f'{r.status} {safe_path(r.url)}'))
        p.on('response',response)
        p.on('requestfailed',lambda r:self.events.append(('REVIEW','failed request',f'{r.method} {safe_path(r.url)} (cancellation or network failure)')))
        # Deliberately do not record raw console text, stack, header or body: may contain secrets.
        p.on('pageerror',lambda e:self.events.append(('FAIL','uncaught JS exception',type(e).__name__+' (message omitted)')))
        p.on('console',lambda m:self.events.append(('FAIL','console error',f'{safe_path(m.location.get("url",""))}:{m.location.get("lineNumber",0)} (message omitted)')) if m.type=='error' else None)
        p.on('dialog',lambda d:d.dismiss())
    def flush(self):
        for status,name,detail in sorted(set(self.events)):self.check(status,name,detail)
        self.events.clear()
    def settle(self,p):
        deadline=time.monotonic()+20
        while p.locator('.loading:visible').count() and time.monotonic()<deadline:p.wait_for_timeout(200)
        if p.locator('.loading:visible').count():self.check('REVIEW','loading state','Loading indicator persisted beyond 20 seconds')
        p.wait_for_timeout(300)
    def get(self,p,path):
        token=p.evaluate("sessionStorage.getItem('epiload-session')")
        r=p.request.get(self.base+path,headers={'Authorization':'Bearer '+token} if token else {},timeout=8000,max_redirects=0)
        try: data=r.json()
        except Exception: data=None
        status=r.status;r.dispose();return status,data
    def login(self,p,username,password,settle=True):
        p.goto(self.base,wait_until='domcontentloaded');p.locator('input[autocomplete=username]').fill(username);p.locator('input[autocomplete=current-password]').fill(password)
        p.get_by_role('button',name=re.compile('Sign In',re.I)).click();p.locator('.shell').wait_for(timeout=25000)
        if settle:self.settle(p)
        status,u=self.get(p,'/api/auth/me')
        if status!=200 or u.get('username')!=username:raise RuntimeError('login identity mismatch')
        return u
    def capture(self,p,state):
        self.meta['state']=state
        self.settle(p)
        try:
            data=p.evaluate('''() => {const vis=e=>!!(e.getClientRects().length);const w=document.documentElement.clientWidth;return {overflow:Math.max(document.documentElement.scrollWidth,document.body.scrollWidth)-w, mainOverflow:document.querySelector('main')?document.querySelector('main').scrollWidth-document.querySelector('main').clientWidth:0, errors:document.querySelectorAll('.error-box').length, tags:[...document.querySelectorAll('.tag')].filter(vis).map(e=>({label:e.innerText.trim(),tone:[...e.classList].filter(x=>['bad','warn','good','neutral','orange'].includes(x)).join(','),fg:getComputedStyle(e).color,bg:getComputedStyle(e).backgroundColor})), theme:document.documentElement.dataset.theme, background:getComputedStyle(document.body).backgroundColor, body:document.body.innerText.length, links:[...document.querySelectorAll('a[href]')].filter(vis).length, empty:document.querySelectorAll('.empty').length}}''')
            self.check('FAIL' if max(data['overflow'],data['mainOverflow'])>3 else 'PASS','horizontal overflow',f"document={data['overflow']}px; main={data['mainOverflow']}px (local table scroll not automatically a defect)")
            self.check('FAIL' if data['errors'] else 'PASS','visible error panels',str(data['errors']))
            self.check('PASS' if data['body'] else 'FAIL','nonempty rendered page',f"visible text length={data['body']}; empty-state elements={data['empty']}")
            self.check('PASS' if data['theme']==self.meta['theme'] else 'FAIL','applied theme',str(data['theme']) if data['theme'] in ('light','dark') else 'unexpected or absent')
            self.theme_colors[(self.meta['account'],self.meta['device'],self.meta['route'],state)][self.meta['theme']]=data['background']
            for path in set(p.locator('main a[href]').evaluate_all('(els)=>els.filter(e=>new URL(e.href).origin===location.origin).map(e=>new URL(e.href).pathname)')):
                if path not in ('/','/profile',*ROUTES,*UNGUARDED) and not re.fullmatch(r'/patients/[^/]+',path):self.check('FAIL','unknown internal link',safe_path(path))
            for t in data['tags']:
                if t['label'] in KNOWN_STATUS:
                    self.tags[(self.meta['theme'],t['label'])].add((t['tone'],t['fg'],t['bg']))
                    if t['tone']!=KNOWN_STATUS[t['label']]:self.check('REVIEW','status styling',f"{t['label']}: observed {t['tone']}, expected {KNOWN_STATUS[t['label']]}")
        except Exception as e:self.check('FAIL','DOM inspection',type(e).__name__)
        try:
            # Evaluate the installed axe bundle inside Playwright, bypassing script injection CSP without modifying the server.
            if not p.evaluate('Boolean(window.axe)'):p.evaluate(self.axe+'\n;void 0;')
            result=p.evaluate('''async () => {const r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}});return {violations:r.violations.map(v=>({id:v.id,impact:v.impact,count:v.nodes.length,elements:v.nodes.slice(0,12).map(n=>(n.html.match(/^<([a-zA-Z0-9-]+)/)||[])[1]||'unknown')})),incomplete:r.incomplete.map(v=>({id:v.id,count:v.nodes.length})),passes:r.passes.length}}''')
            self.check('FAIL' if result['violations'] else 'PASS','axe-core scan',f"{result['passes']} rule passes; {len(result['violations'])} violated rules; {len(result['incomplete'])} incomplete rules; violations: {', '.join(v['id'] for v in result['violations']) or 'none'}",axe=result)
            if result['incomplete']:self.check('REVIEW','axe manual review','Incomplete rules require manual assessment')
        except Exception as e:self.check('BLOCKED','axe-core scan',type(e).__name__)
        # Export only images, structured aggregates and route templates. Mask every editable input plus known secret strings.
        # The entire page must be synthetic; arbitrary real-world free text cannot be reliably sanitized automatically.
        try:
            if self.image_bytes>=self.image_budget:
                self.check('UNTESTED','full-page screenshot','Export image budget reached; rerun with larger --image-budget-mb or reduced account/device scope');self.flush();return
            candidates=self.secrets+[p.evaluate("() => { try { return sessionStorage.getItem('epiload-session') || ''; } catch { return ''; } }")]
            p.evaluate('''(secrets) => {let found=0;const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);while(walker.nextNode()){const n=walker.currentNode; if(secrets.some(s=>s&&n.textContent.includes(s)) || /(?:Bearer\\s+[A-Za-z0-9._-]{12,}|eyJ[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+\\.[A-Za-z0-9_-]+|(?:password|secret|token)\\s*[:=]\\s*\\S{8,})/i.test(n.textContent)){n.parentElement.setAttribute('data-audit-mask','1');found++;}}document.querySelectorAll('input,textarea,[contenteditable=true]').forEach(e=>{if(e.type==='password'||(!['checkbox','radio','button','submit','reset'].includes(e.type)&&(e.value||e.isContentEditable&&e.textContent))) e.setAttribute('data-audit-mask','1');});return found;}''',candidates)
            n=len(self.report['screenshots'])+1
            rel=f"screenshots/{slug(self.meta['account'])}/{self.meta['device']}/{self.meta['theme']}/{n:05}-{slug(self.meta['route'])}-{slug(state)}.jpg"
            dest=self.out/rel;dest.parent.mkdir(parents=True,exist_ok=True)
            mask=p.locator('[data-audit-mask],input[type=password],.password')
            p.screenshot(path=str(dest),type='jpeg',quality=68,full_page=True,animations='disabled',mask=[mask],mask_color='#64748b',timeout=30000)
            with Image.open(dest) as image:
                size=image.size
                if dest.stat().st_size>900_000:
                    image.load(); image.thumbnail((1200,18000)); image.convert('RGB').save(dest,quality=62,optimize=True)
                    self.check('INFO','screenshot compression',f'Full-page image resized from {size[0]}×{size[1]} to {image.width}×{image.height} for export')
            self.image_bytes+=dest.stat().st_size
            active=p.locator('[role=tab][aria-selected=true],.seg button.active').all_inner_texts()
            active=[x.strip()[:60] for x in active if len(x)<80 and re.fullmatch(r'[A-Za-z0-9 &/·().+–—_-]+',x.strip()) and not any(secret in x for secret in self.secrets)]
            self.report['screenshots'].append(dict(self.meta,id=f'S{n:05}',file=rel,full_page=True,active_tabs=active))
        except Exception as e:
            if 'dest' in locals():dest.unlink(missing_ok=True)
            self.check('BLOCKED','full-page screenshot',type(e).__name__)
        finally:
            try:p.evaluate("document.querySelectorAll('[data-audit-mask]').forEach(e=>e.removeAttribute('data-audit-mask'))")
            except Exception:pass
        self.flush()
    def metric(self,p,label,expected,index=0):
        cards=p.locator('.metric-card').filter(has=p.locator('.eyebrow',has_text=re.compile('^'+re.escape(label)+'$')))
        if cards.count()<=index:self.check('UNTESTED','displayed metric',label+' not rendered');return
        actual=cards.nth(index).locator('.metric').inner_text().strip().replace(',','')
        expected=str(expected)
        self.check('PASS' if actual==expected else 'FAIL','displayed metric',f'{label}: expected {expected}; observed '+(actual if re.fullmatch(r'[\d ./−—%]+',actual) else '[non-numeric value]'))
    def numbers(self,p,u,route,network):
        hs=network.get('hospitals',[]); h=next((x for x in hs if x['id']==u.get('hospital_id')),None)
        if route in ('/','/overview') and not h and u['role'] in ('regional','admin'):
            active=[x for x in hs if x['active']]
            for label,expected in [('Staffed beds',sum(sum(d['staffed'] for d in x['departments'].values()) for x in active)),('ICU beds free',sum(x['departments']['icu']['available'] for x in active)),('Ventilators free',sum(x['ventilators']['available'] for x in active))]:self.metric(p,label,expected)
        if route in ('/','/overview') and not h and u['role'] in ('regional','admin'):
            rows=p.locator('section.card').filter(has=p.get_by_role('heading',name='All hospitals',exact=True)).locator('tbody tr')
            for x in hs:
                if not x['active']:continue
                row=rows.filter(has=p.get_by_role('button',name=x['name'],exact=True))
                if not row.count():self.check('FAIL','network hospital row',x['id']+' absent');continue
                for j,k in enumerate(('general','icu'),1):
                    d=x['departments'][k]; actual=row.first.locator('td').nth(j).inner_text();m=re.match(r'^\s*(\d+)\s*/\s*(\d+)',actual.replace(',',''))
                    self.check('PASS' if m and (int(m[1]),int(m[2]))==(d['occupied'],d['staffed']) else 'FAIL','network table capacity',f"{x['id']} {k}: expected {d['occupied']}/{d['staffed']}")
        if route=='/resources' and not h and u['role']=='admin':
            sel=p.locator('main select').first
            if sel.count():h=next((x for x in hs if x['id']==sel.input_value()),None)
        if (route in ('/','/overview') and h and u['role']=='manager') or (route=='/resources' and h):
            for i,k in enumerate(('general','icu')):
                card=p.locator('.dept-card').nth(i)
                if not card.count():self.check('UNTESTED','manager department card',k);continue
                actual=card.locator('.big-num').inner_text().strip();expected=h['departments'][k]['available']; m=re.match(r'^\s*(\d+)',actual)
                self.check('PASS' if m and int(m.group(1))==expected else 'FAIL','manager available beds',f'{k}: expected {expected}; displayed {m.group(1) if m else "unreadable"}')
        if (route=='/beds' or route=='/' and u['role']=='bed_manager') and h:
            status,b=self.get(p,'/api/bed-board')
            if status==200:
                for i,(k,s) in enumerate(b['summary'].items()):
                    for key in ('available','occupied','reserved','cleaning','unavailable'):self.metric(p,key.title(),s[key],i)
                    d=h['departments'][k];ok=s['available']==d['free_physical'] and s['occupied']==d['occupied'] and s['reserved']==d['reserved'] and s['cleaning']+s['unavailable']==d['out_of_service']
                    self.check('PASS' if ok else 'FAIL','bed board / network consistency',k+' physical counts (not staffed availability)')
    def forecast_numbers(self,p,u,network):
        hs=network.get('hospitals',[]); hid=u.get('hospital_id')
        if not hid:
            s=p.locator('main select').first
            if s.count():hid=s.input_value()
        h=next((x for x in hs if x['id']==hid),None)
        if not h:return
        tab=p.locator('[role=tab][aria-selected=true]').first
        if not tab.count():return
        label=tab.inner_text()
        if 'Emergency' in label:
            st,d=self.get(p,f'/api/forecasts/{hid}/ed')
            if st==200 and d.get('current'):
                c=d['current'];self.metric(p,'Simulated occupied spaces',f"{c['occupied']} / {c['staffed']}");self.metric(p,'Simulated waiting',c['waiting']);self.metric(p,'Simulated arrivals / exits',f"{c['arrivals_since_previous_snapshot']} / {c['ed_exits_since_previous_snapshot']}")
            else:self.check('UNTESTED','ED capacity comparison','No available current ED observation')
        elif 'beds' in label:
            k='general' if 'General' in label else 'icu';d=h['departments'][k];self.metric(p,'Occupied now (actual)',f"{d['occupied']} / {d['staffed']}");self.metric(p,'Free staffed beds now',d['available'])
            st,f=self.get(p,f'/api/forecasts/{hid}')
            self.check('PASS' if st==200 and all(f[k]['current'].get(x)==d.get(x) for x in ('occupied','staffed','available','reserved')) else 'FAIL','forecast / network consistency',k)
    def authorization(self,p,u,network,db):
        perms=set(u['permissions']);role=u['role'];hid=u.get('hospital_id')
        expected=set(PERMISSION_CONTRACT.get(u.get('persona'),[]))
        self.meta.update(route='API',state='authorization')
        self.check('PASS' if perms==expected else 'FAIL','source permission contract',f'Unexpected privilege count: {len(perms-expected)}; missing expected privileges: {sorted(expected-perms)}')
        for endpoint,perm in API_PERMS.items():
            try:
                st,_=self.get(p,endpoint); allowed=perm in expected
                self.check('PASS' if (200<=st<300 if allowed else st in (401,403)) else 'FAIL','API authorization',f'{endpoint}: expected {"2xx" if allowed else "401/403"}, received {st}')
            except Exception as e:self.check('BLOCKED','API authorization',endpoint+' '+type(e).__name__)
        if hid:
            ids={h['id'] for h in network['hospitals']};self.check('PASS' if ids=={hid} else 'FAIL','network hospital scope',f'{len(ids)} visible hospital(s); expected own hospital only')
            with contextlib.closing(sqlite3.connect(db)) as c:
                other=c.execute('select id from hospital where id!=? and active=1 order by id limit 1',(hid,)).fetchone()
                otherp=c.execute("select id from patient where hospital_id!=? and status='admitted' and id not in (select patient_id from transfer) limit 1",(hid,)).fetchone()
            if other:
                for route in (f'/api/forecasts/{other[0]}',f'/api/forecasts/{other[0]}/ed',f'/api/hospitals/{other[0]}/layout'):
                    st,_=self.get(p,route);self.check('PASS' if st in (401,403,404) else 'FAIL','cross-hospital API denial',f'{safe_path(route)}: {st}')
            if otherp:
                for suffix in ('','/chart'):
                    st,_=self.get(p,f'/api/patients/{otherp[0]}{suffix}');self.check('PASS' if st in (401,403,404) else 'FAIL','unrelated patient denial',f'patient route {suffix or "summary"}: {st}')
        if role=='nurse' and u.get('position') in (None,'staff_nurse'):
            with contextlib.closing(sqlite3.connect(db)) as c:
                r=c.execute("select p.id from patient p join staff s on s.id=? join department d on d.id=s.department_id where p.hospital_id=? and p.status='admitted' and p.department_kind=d.kind and (p.assigned_staff_id is null or p.assigned_staff_id!=?) limit 1",(u.get('staff_id'),hid,u.get('staff_id'))).fetchone()
            if r:
                st,_=self.get(p,f'/api/patients/{r[0]}/chart');self.check('PASS' if st in (401,403,404) else 'FAIL','unassigned inpatient chart denial',str(st))
            else:self.check('UNTESTED','unassigned inpatient chart denial','No matching seeded record')
        for h in network['hospitals']:
            for k,d in h['departments'].items():
                ref=capacity_reference(d);self.check('PASS' if all(d[x]==v for x,v in ref.items()) else 'FAIL','independent capacity formula',f"{h['id']} {k}: staffed={d['staffed']}, available={d['available']}, occupied={d['occupied']}, reserved={d['reserved']}")
                with contextlib.closing(sqlite3.connect(db)) as c:
                    counts=dict(c.execute('SELECT b.status,count(*) FROM bed b JOIN room r ON b.room_id=r.id JOIN department d ON r.department_id=d.id WHERE d.hospital_id=? AND d.kind=? GROUP BY b.status',(h['id'],k)).fetchall())
                    nurses=c.execute("SELECT count(*) FROM staff s JOIN department d ON s.department_id=d.id WHERE d.hospital_id=? AND d.kind=? AND s.role='nurse' AND s.on_shift=1 AND s.active=1",(h['id'],k)).fetchone()[0]
                independent={'physical':sum(counts.values()),'out_of_service':counts.get('out_of_service',0),'free_physical':counts.get('available',0),'occupied':counts.get('occupied',0),'reserved':counts.get('reserved',0),'nurses_on_shift':nurses}
                self.check('PASS' if all(d[key]==value for key,value in independent.items()) else 'FAIL','SQLite inventory / API parity',f"{h['id']} {k}: independently counted beds and on-duty nurses")
    def navigate(self,p,route):
        response=p.goto(self.base+route,wait_until='domcontentloaded',timeout=45000)
        p.locator('.shell').wait_for(timeout=20000);self.settle(p)
        if response is None or response.status>=400:self.check('FAIL','navigation HTTP','missing or unsuccessful document response')
        actual=urlsplit(p.url).path
        if actual!=urlsplit(route).path:self.check('FAIL','navigation redirect',f'{safe_path(route)} redirected to {safe_path(actual)}')
        if p.locator('main h1').count()==0:self.check('FAIL','navigation shell','Missing page heading')
        return p.get_by_text('Not available for your role',exact=True).count()>0
    def states(self,p,u,route,network,max_states):
        # Breadth-first replay of safe display controls. No form submission, edit, delete or action buttons.
        # Each control is identified by group/index, and replay starts from the same page baseline.
        selector='[role=tablist], .seg'
        def controls():
            result=[]
            groups=p.locator(selector)
            for i in range(groups.count()):
                g=groups.nth(i)
                if not g.is_visible():continue
                buttons=g.locator('button')
                for j in range(buttons.count()):
                    b=buttons.nth(j)
                    if not b.is_visible() or not b.is_enabled():continue
                    if b.get_attribute('aria-selected')=='true' or 'active' in (b.get_attribute('class') or '').split():continue
                    result.append(('tab',i,j))
            # Safe, source-known views only. No generic form selections.
            if route in ('/forecasts','/resources'):
                sel=p.locator('main select').first
                if sel.count() and not u.get('hospital_id') and (route=='/forecasts' or u['role']=='admin'):
                    opts=sel.locator('option'); current=sel.input_value()
                    for j in range(opts.count()):
                        if opts.nth(j).get_attribute('value')!=current:result.append(('forecast-hospital',0,j))
                for label in ('View archived ED simulation',) if route=='/forecasts' else ():
                    if p.get_by_role('button',name=label,exact=True).count():result.append(('archive',0,0))
            if route in ('/','/overview') and u['role'] in ('regional','admin'):
                table=p.locator('section.card').filter(has=p.get_by_role('heading',name='All hospitals',exact=True)).locator('table button.link')
                for j in range(table.count()):
                    if table.nth(j).is_visible():result.append(('network-hospital',0,j))
            if route=='/alerts':
                box=p.get_by_role('checkbox',name='Include closed')
                if box.count() and not box.is_checked():result.append(('closed-alerts',0,0))
            if route=='/patients':
                sel=p.locator('main select').first
                if sel.count() and sel.locator('option[value=unit]').count() and sel.input_value()!='unit':result.append(('patient-scope',0,0))
                if p.get_by_role('button',name=re.compile('Add patient')).count() and not p.locator('[role=dialog]').count():result.append(('registration',0,0))
            return result
        def apply(a):
            kind,i,j=a
            if kind=='tab':p.locator(selector).nth(i).locator('button').nth(j).click(timeout=5000)
            elif kind=='forecast-hospital':p.locator('main select').first.select_option(index=j)
            elif kind=='patient-scope':p.locator('main select').first.select_option('unit')
            elif kind=='network-hospital':p.locator('section.card').filter(has=p.get_by_role('heading',name='All hospitals',exact=True)).locator('table button.link').nth(j).click(timeout=5000)
            elif kind=='closed-alerts':p.get_by_role('checkbox',name='Include closed').check(timeout=5000)
            elif kind=='archive':p.get_by_role('button',name='View archived ED simulation',exact=True).click(timeout=5000)
            elif kind=='registration':p.get_by_role('button',name=re.compile('Add patient')).first.click(timeout=5000)
            self.settle(p)
        queue=collections.deque((a,) for a in controls());seen=set(); fingerprints=set();n=0
        while queue and n<max_states:
            seq=queue.popleft()
            if seq in seen:continue
            seen.add(seq)
            state='-'.join(f'{a[0]}{a[1]+1}.{a[2]+1}' for a in seq)
            self.meta['state']=state
            try:
                if self.navigate(p,route):raise RuntimeError('page denied')
                for a in seq:apply(a)
                # State identity excludes changing timestamps and private content. Hash never exported.
                fp=p.evaluate('''() => JSON.stringify({selected:[...document.querySelectorAll('[role=tab][aria-selected=true],.seg button.active')].map(e=>e.innerText),selects:[...document.querySelectorAll('main select')].map(e=>e.selectedIndex),modal:!!document.querySelector('[role=dialog]'),archive:document.body.innerText.includes('archived simulated outbreak'),headings:[...document.querySelectorAll('main h3')].map(e=>e.innerText),checks:[...document.querySelectorAll('main input[type=checkbox]')].map(e=>e.checked)})''')
                if fp in fingerprints:continue
                fingerprints.add(fp);n+=1
                self.capture(p,state)
                if route=='/forecasts':self.forecast_numbers(p,u,network)
                if route=='/resources':self.numbers(p,u,route,network)
                if len(seq)<2 and seq[-1][0] not in ('registration','network-hospital','closed-alerts'):
                    for a in controls():
                        if a not in seq:queue.append(seq+(a,))
                elif len(seq)>=2:
                    # Nested tab combinations beyond two interactions are explicitly not exhaustive.
                    pass
            except Exception as e:self.check('BLOCKED','state traversal',type(e).__name__);self.flush()
        if queue:self.check('UNTESTED','state traversal budget',f'{len(queue)} queued sequences not explored; increase --max-states')
        self.check('INFO','state traversal coverage',f'{n} unique nondefault states; maximum two safe interactions per state')
    def account(self,browser,r,password,db,devices,themes,max_states):
        user,role,hid,pos,dept,active,approval,must_change=r
        self.meta=dict(account=user,device='desktop',theme='light',route='/',state='login')
        if not active or approval!='approved' or must_change:
            self.check('UNTESTED','account login','Inactive, unapproved or password-change-required account; not modified');return
        ctx=browser.new_context(viewport={'width':1440,'height':900},locale='en-US',service_workers='block',accept_downloads=False)
        ctx.route('**/*',self.guard);p=ctx.new_page();self.install_events(p)
        try:
            u=self.login(p,user,password)
            self.report['personas_seen'].append(u.get('persona','unknown'))
            self.check('PASS','login identity',f"{role}; {u.get('persona','unknown')}; {hid or 'network'}; {dept or 'no unit'}")
            st,network=self.get(p,'/api/network')
            if st!=200 or not isinstance(network,dict):raise RuntimeError('network unavailable')
            self.authorization(p,u,network,db)
            perms=set(PERMISSION_CONTRACT.get(u.get('persona'),[])); expected_nav=NAV.get(role,[])
            if role=='nurse' and pos in ('head_nurse','director_of_nursing'):expected_nav=['/','/ward','/assignments','/patients']
            expected_nav={x for x in expected_nav if x not in ROUTES or perms.intersection(ROUTES[x])}
            # Direct routes are audited even if hidden from the navigation.
            pages=['/','/profile']+[x for x,v in ROUTES.items() if perms.intersection(v)]+UNGUARDED
            samples=[]
            if 'patient.record' in perms:
                for status in ('waiting','admitted','discharged','in_transit'):
                    s,d=self.get(p,f'/api/patients?status={status}&include_census=true&limit=30')
                    eligible=[x for x in d.get('patients',[]) if x.get('chart_access',True)] if s==200 and isinstance(d,dict) else []
                    if eligible:samples.append((f"/patients/{eligible[0]['id']}",status))
                    else:self.check('UNTESTED','patient detail sample',f'No accessible {status} patient')
            for device in devices:
                for theme in themes:
                    self.meta.update(device=device,theme=theme,route='/',state='navigation')
                    width,height=VIEWPORTS[device];p.set_viewport_size({'width':width,'height':height});p.emulate_media(color_scheme=theme)
                    p.evaluate('(theme)=>{localStorage.setItem("epiload-theme",theme)}',theme)
                    self.navigate(p,'/')
                    # Links may be visually hidden behind a mobile menu, but hrefs should match the role.
                    actual=set(p.locator('.sidebar nav a').evaluate_all('(els)=>els.map(e=>new URL(e.href).pathname)'))
                    self.check('PASS' if actual==expected_nav else 'FAIL','role navigation',f'expected {sorted(expected_nav)}; observed {sorted(safe_path(x) for x in actual)}')
                    if device!='desktop' and p.get_by_role('button',name='Menu',exact=True).is_visible():
                        try:p.get_by_role('button',name='Menu',exact=True).click();self.capture(p,'mobile-menu-open');p.get_by_role('button',name='Menu',exact=True).click()
                        except Exception as e:self.check('BLOCKED','mobile navigation menu',type(e).__name__)
                    for route in dict.fromkeys(pages+list(actual)):
                        if route not in ('/','/profile',*ROUTES,*UNGUARDED):self.check('REVIEW','unknown navigation route',safe_path(route));continue
                        self.meta.update(route=safe_path(route),state='default')
                        if route in actual:
                            try:
                                # Exact href from allowlisted route, including root. Mobile menu if needed.
                                link=p.locator(f'.sidebar nav a[href="{route}"]').first
                                if not link.is_visible() and p.get_by_role('button',name='Menu',exact=True).is_visible():p.get_by_role('button',name='Menu',exact=True).click()
                                link.click(timeout=5000);self.settle(p)
                                self.check('PASS' if urlsplit(p.url).path==route else 'FAIL','sidebar link navigation',route)
                            except Exception as e:self.check('BLOCKED','sidebar link navigation',type(e).__name__)
                        print(f"{user} {device}/{theme} {safe_path(route)}",flush=True)
                        try:
                            denied=self.navigate(p,route)
                            # Unguarded routes are inspected, not assumed authorized merely because a SPA renders.
                            if denied and route not in UNGUARDED:self.check('FAIL','authorized route','Unexpected permission denial')
                            if route in UNGUARDED and route not in expected_nav and not denied:self.check('REVIEW','unlisted direct route','Page is reachable although absent from role navigation; inspect server disclosure')
                            self.capture(p,'default')
                            if not denied:
                                self.numbers(p,u,route,network)
                                if route=='/forecasts':self.forecast_numbers(p,u,network)
                                self.states(p,u,route,network,max_states)
                        except Exception as e:self.check('BLOCKED','page traversal',type(e).__name__);self.flush()
                    for route,label in samples:
                        self.meta.update(route='/patients/:id',state=label)
                        try:
                            self.navigate(p,route);self.capture(p,label);self.states(p,u,route,network,max_states)
                        except Exception as e:self.check('BLOCKED','patient detail traversal',type(e).__name__);self.flush()
                    # Negative direct page navigation: desktop/light only, same guards independent of viewport.
                    if device==devices[0] and theme==themes[0]:
                        for route,required in ROUTES.items():
                            if perms.intersection(required):continue
                            self.meta.update(route=route,state='denied')
                            try:
                                self.expected_denials=True;denied=self.navigate(p,route);self.check('PASS' if denied else 'FAIL','direct protected route denial','Role guard rendered' if denied else 'No role guard rendered');self.capture(p,'denied')
                            except Exception as e:self.check('BLOCKED','direct protected route denial',type(e).__name__)
                            finally:self.expected_denials=False
            self.meta.update(route='/',state='logout')
            try:
                p.locator('.side-foot button').click(timeout=5000);p.locator('input[autocomplete=username]').wait_for(timeout=10000);self.check('PASS','sign out','Login form returned')
            except Exception as e:self.check('BLOCKED','sign out',type(e).__name__)
        except Exception as e:self.check('BLOCKED','account audit',type(e).__name__+' (private message omitted)')
        finally:self.flush();ctx.close()
    def login_screens(self,browser,devices,themes):
        for device in devices:
            for theme in themes:
                w,h=VIEWPORTS[device];ctx=browser.new_context(viewport={'width':w,'height':h},color_scheme=theme,service_workers='block');ctx.route('**/*',self.guard)
                ctx.add_init_script(f"localStorage.setItem('epiload-theme','{theme}');")
                p=ctx.new_page();self.install_events(p);self.meta=dict(account='signed-out',device=device,theme=theme,route='/',state='login')
                try:
                    p.goto(self.base);p.locator('input[autocomplete=username]').wait_for(timeout=20000);self.capture(p,'login')
                    p.get_by_role('button',name='Forgot Password?',exact=True).click();self.capture(p,'forgot-password-form')
                    p.goto(self.base);p.get_by_role('button',name='Create / activate staff account').click();self.capture(p,'activation-form')
                    # No login token; validate unauthenticated API denial once.
                    if device==devices[0] and theme==themes[0]:
                        st,_=self.get(p,'/api/network');self.check('PASS' if st in (401,403) else 'FAIL','unauthenticated network denial',str(st))
                except Exception as e:self.check('BLOCKED','signed-out states',type(e).__name__)
                finally:self.flush();ctx.close()
    def final_checks(self):
        self.meta=dict(account='all',device='all',theme='all',route='/',state='summary')
        for key,colors in self.theme_colors.items():
            if 'light' in colors and 'dark' in colors and colors['light']==colors['dark']:
                self.check('REVIEW','theme rendering',f'{key[0]} {key[1]} {key[2]} {key[3]}: body background identical in light and dark; inspect screenshot')
        for (theme,label),styles in self.tags.items():
            if len(styles)>1:self.check('REVIEW','cross-page status styling',f'{theme}: {label} has {len(styles)} distinct color/tone combinations')
        missing=EXPECTED_PERSONAS-set(self.report['personas_seen'])
        for x in sorted(missing):self.check('UNTESTED','persona coverage',x+' not successfully authenticated from seeded demo accounts')
        self.check('INFO','persona coverage',f'{len(EXPECTED_PERSONAS & set(self.report["personas_seen"]))}/15 source-defined personas authenticated')
        for item in ['Every individual patient/transfer and all filter combinations (representative samples only)','All modal and form validation states beyond listed safe controls','Keyboard-only navigation, screen reader quality and manual WCAG review','Long-running load, PostgreSQL concurrency and clinical workflow correctness','All mutation workflows other than optional isolated registration/ED exercise','Forced loading/network-error states and arbitrary dynamic deep links','True touch hardware and Safari/Firefox behavior (viewport emulation only)','Application source may differ from the v0.9.6 route contract; inspect mismatches']:
            self.check('UNTESTED','scope limitation',item)
    def workflow(self,browser,rows,password,db):
        """Explicit controlled write test on disposable snapshot only. Browser guard remains on."""
        self.meta=dict(account='isolated-workflow',device='desktop',theme='light',route='/patients',state='registration')
        chosen=next((r for r in rows if r[0]=='jed06-nurse' and r[5] and r[6]=='approved' and not r[7]),None)
        if not chosen:self.check('UNTESTED','isolated registration','Demo nurse not available');return
        ctx=browser.new_context(service_workers='block');ctx.route('**/*',self.guard);p=ctx.new_page();self.install_events(p)
        try:
            u=self.login(p,chosen[0],password);hid=u['hospital_id']
            token=p.evaluate("sessionStorage.getItem('epiload-session')")
            # Deliberately limited to exact business writes, using the separate private audit server.
            def post(path,body):
                assert urlsplit(self.base).hostname=='127.0.0.1' and urlsplit(self.base).port!=8000
                assert path=='/api/patients' or re.fullmatch(r'/api/patients/[A-Za-z0-9_-]+/ed-action',path)
                r=p.request.post(self.base+path,data=body,headers={'Authorization':'Bearer '+token},timeout=8000,max_redirects=0)
                status=r.status;data=r.json() if r.ok else None;r.dispose();return status,data
            st,before=self.get(p,f'/api/forecasts/{hid}/ed')
            if st!=200 or not before.get('live'):self.check('UNTESTED','isolated registration','ED live counts unavailable');return
            st,new=post('/api/patients',{'full_name':'Audit Synthetic Patient','id_type':'unidentified','date_of_birth':'1986-01-01','sex':'Male','encounter':'emergency'})
            if not 200<=st<300:self.check('FAIL','isolated registration',f'HTTP {st}');return
            pid=new['id'];st,after=self.get(p,f'/api/forecasts/{hid}/ed')
            expected=before['live']['tracked_waiting']+1
            self.check('PASS' if st==200 and after['live']['tracked_waiting']==expected else 'FAIL','isolated registration queue reconciliation',f'Expected tracked waiting {expected}')
            self.meta.update(route='/patients/:id',state='new-synthetic-patient');self.navigate(p,f'/patients/{pid}');self.capture(p,'new-synthetic-patient')
            st,_=post(f'/api/patients/{pid}/ed-action',{'action':'assign'})
            if 200<=st<300:
                _,assigned=self.get(p,f'/api/forecasts/{hid}/ed');self.check('PASS' if assigned['live']['tracked_occupied']==after['live']['tracked_occupied']+1 and assigned['live']['tracked_waiting']==after['live']['tracked_waiting']-1 else 'FAIL','isolated treatment-space reconciliation','Check tracked occupied/waiting after assignment')
                dup,_=post(f'/api/patients/{pid}/ed-action',{'action':'assign'});self.check('PASS' if dup in (400,409,422) else 'FAIL','duplicate ED assignment denial',f'HTTP {dup}')
                st,_=post(f'/api/patients/{pid}/ed-action',{'action':'release'});self.check('PASS' if 200<=st<300 else 'FAIL','isolated treatment-space release',f'HTTP {st}')
                _,released=self.get(p,f'/api/forecasts/{hid}/ed');self.check('PASS' if released['live']['tracked_waiting']==after['live']['tracked_waiting'] and released['live']['tracked_occupied']==after['live']['tracked_occupied'] else 'FAIL','isolated release reconciliation','Check waiting and occupied counts after release')
            else:self.check('REVIEW','isolated treatment-space assignment',f'HTTP {st}; could be capacity or authorization constraint; no forced override')
        except Exception as e:self.check('BLOCKED','isolated workflow',type(e).__name__)
        finally:self.flush();ctx.close()

def launch_browser(pw):
    for channel in ('msedge','chrome'):
        try:return pw.chromium.launch(channel=channel,headless=True),channel
        except Exception:pass
    try:return pw.chromium.launch(headless=True),'playwright-chromium'
    except Exception:
        # Download into Playwright cache, never into app directory.
        subprocess.run([sys.executable,'-m','playwright','install','chromium'],check=True)
        return pw.chromium.launch(headless=True),'playwright-chromium'

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--app-root');ap.add_argument('--db',help='Explicit local synthetic SQLite file if nonstandard');ap.add_argument('--credentials',help='Local credentials file; never exported');ap.add_argument('--all-accounts',action='store_true');ap.add_argument('--max-states',type=int,default=40);ap.add_argument('--image-budget-mb',type=int,default=380,help='Stop adding screenshots at this image size; continue checks and report omissions');ap.add_argument('--quick',action='store_true',help='Desktop light only; explicit reduced coverage');ap.add_argument('--skip-workflow',action='store_true');ap.add_argument('--yes-synthetic',action='store_true',help='Confirm all records are synthetic');args=ap.parse_args()
    if args.image_budget_mb<1 or args.image_budget_mb>4000:ap.error('--image-budget-mb must be 1–4000')
    if args.max_states<1 or args.max_states>500:ap.error('--max-states must be 1–500')
    out=HERE/'RESULTS'/('EpiLoad_UI_Audit_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f'));out.mkdir(parents=True)
    report={'started':utc(),'version':'unknown','checks':[],'screenshots':[],'personas_seen':[],'mode':'isolated SQLite snapshot; business writes blocked during visual audit','source_contract':'v0.9.6','privacy':'No raw request bodies, headers, session state, storage, credentials, database, trace or console messages exported. Synthetic screenshots with editable fields and recognized secrets masked.'}
    a=None;proc=None;private=None;blocked=False
    def entry(status,name,detail):report['checks'].append({'status':status,'check':name,'detail':detail,'account':'setup','route':'','state':'','device':'','theme':''})
    try:
        root=locate_root(args.app_root);db=Path(args.db).expanduser().resolve() if args.db else root/'backend'/'runtime'/'epiload.sqlite3'
        if not args.yes_synthetic and input('Confirm ALL records in this database are synthetic (type SYNTHETIC): ').strip()!='SYNTHETIC':raise AuditSetupError('Synthetic confirmation required')
        if not db.is_file():raise AuditSetupError('Local SQLite database not found; use --db if custom')
        if not (root/'frontend'/'dist'/'index.html').is_file():raise AuditSetupError('Built frontend missing; launch/build EpiLoad first')
        py=root/'backend'/'.venv'/'Scripts'/'python.exe'
        if not py.is_file():raise AuditSetupError('Existing EpiLoad backend virtual environment not found')
        axe_path=HERE/'node_modules'/'axe-core'/'axe.min.js'
        if not axe_path.is_file():raise AuditSetupError('axe-core not installed')
        axe=axe_path.read_text(encoding='utf-8')
        report['axe_bundle_sha256']=hashlib.sha256(axe_path.read_bytes()).hexdigest()
        report['source_app_sha256']=hashlib.sha256((root/'frontend'/'src'/'App.tsx').read_bytes()).hexdigest()
        report['built_index_sha256']=hashlib.sha256((root/'frontend'/'dist'/'index.html').read_bytes()).hexdigest()
        try:
            live=health(8000);report['live_version']=live.get('version','unknown')
            if live.get('synthetic_operations') is not True or live.get('clinical_use') is not False:raise AuditSetupError('Live instance is not flagged synthetic')
            if live.get('database')!='sqlite':raise AuditSetupError('Live database is not SQLite; this audit will not guess a matching snapshot')
            entry('PASS','localhost:8000 health','Synthetic SQLite service responded; no live authentication performed')
        except (OSError,TimeoutError):entry('REVIEW','localhost:8000 health','Live service unavailable; using selected local snapshot only')
        admin, demo=creds(Path(args.credentials) if args.credentials else root/'backend'/'runtime'/'initial_credentials.txt')
        if not admin or not demo:raise AuditSetupError('Missing local demonstration credentials')
        private=tempfile.TemporaryDirectory(prefix='epiload-ui-private-');work=Path(private.name); clone=work/'epiload.sqlite3';backup(db,clone)
        entry('PASS','SQLite snapshot','Read-only SQLite backup and quick_check completed')
        # Strong isolation: no inherited database URL or application environment options; fresh private runtime.
        env={k:v for k,v in os.environ.items() if not k.upper().startswith('EPILOAD_') and k.upper()!='DATABASE_URL'}
        env.update(EPILOAD_RUNTIME_DIR=str(work),DATABASE_URL='sqlite:///'+clone.as_posix(),EPILOAD_FRONTEND_DIST=str(root/'frontend'/'dist'),EPILOAD_SCHEDULER='0',EPILOAD_ROSTER_SYNC='0',EPILOAD_HOSTED_DEMO='0',EPILOAD_SEED_DEMO_USERS='1',EPILOAD_LOGIN_RATE_PER_MINUTE='120',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
        # Bind an ephemeral local port, never use the live port. No credentials passed via command line or environment.
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        assert port!=8000
        with (work/'private_server.log').open('wb') as log:
            proc=subprocess.Popen([str(py),'-m','uvicorn','epiload.main:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],cwd=root/'backend',env=env,stdout=log,stderr=subprocess.STDOUT)
        for _ in range(180):
            if proc.poll() is not None:raise AuditSetupError('Isolated server exited during startup')
            try:
                info=health(port)
                if info.get('database')!='sqlite' or info.get('synthetic_operations') is not True:raise AuditSetupError('Isolated health did not confirm synthetic SQLite')
                break
            except (OSError,TimeoutError):time.sleep(1)
        else:raise AuditSetupError('Isolated server startup timeout')
        report['version']=info.get('version','unknown');entry('PASS','isolated server','Started on separate loopback port; scheduler and roster sync disabled; login rate increased on clone only')
        if not str(report['version']).startswith('0.9.6'):entry('REVIEW','source contract version','Selected application is not v0.9.6; permission and UI contract differences require review')
        if report.get('live_version') and report['live_version']!=report['version']:entry('REVIEW','version match','Live service and selected source version differ; not a verified match')
        rows,allrows=roster(clone,args.all_accounts)
        report['demo_accounts_discovered']=len(allrows);report['accounts_selected']=[r[0] for r in rows];entry('INFO','account selection',f'{len(rows)} selected of {len(allrows)} recognized demo identities; persona/unit representatives plus all hospital managers by default')
        if len(rows)!=len(allrows):entry('UNTESTED','individual-account coverage',f'{len(allrows)-len(rows)} redundant demo accounts not individually audited; use --all-accounts')
        a=Audit(out,report,f'http://127.0.0.1:{port}',axe,[admin,demo]);a.image_budget=args.image_budget_mb*1024*1024
        devices=['desktop'] if args.quick else list(VIEWPORTS);themes=['light'] if args.quick else ['light','dark']
        if args.quick:entry('UNTESTED','reduced profile','Quick mode: tablet, mobile and dark mode not executed')
        with sync_playwright() as pw:
            browser,engine=launch_browser(pw);report['browser']=engine
            try:
                a.login_screens(browser,devices,themes)
                for r in rows:a.account(browser,r,admin if r[0]=='admin' else demo,clone,devices,themes,args.max_states)
                if not args.skip_workflow:a.workflow(browser,rows,demo,clone)
                else:entry('UNTESTED','isolated mutation exercise','Skipped by option')
                a.final_checks()
            finally:browser.close()
    except KeyboardInterrupt:blocked=True;entry('BLOCKED','run interrupted','Partial report; remaining coverage not executed')
    except Exception as e:
        blocked=True
        # Setup exceptions we raise contain fixed messages only; other exceptions may include local paths or secrets.
        entry('BLOCKED','setup/runtime',str(e) if isinstance(e,AuditSetupError) else type(e).__name__+' (private details omitted)')
    finally:
        if blocked:entry('UNTESTED','remaining audit coverage','Setup or run was interrupted. Any roles, pages, states and checks not explicitly recorded were not verified.')
        if proc is not None:
            proc.terminate()
            try:proc.wait(timeout=15)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        if private is not None:
            try:private.cleanup();entry('PASS','private cleanup','Temporary SQLite snapshot and server log removed')
            except Exception:entry('REVIEW','private cleanup','Temporary private files could not be deleted; do not share them')
        report['finished']=utc()
        archive=export_report(out,report);print('\nSanitized report:',out/'REPORT.html');print('Review then upload:',archive);print('Check counts:',report['summary'])
    if blocked:return 2
    return 1 if any(x['status'] in ('FAIL','BLOCKED','REVIEW','UNTESTED') for x in report['checks']) else 0

if __name__=='__main__':sys.exit(main())
