"""Bounded, resumable v0.9.9 browser check. Never authenticate against the live server."""
import argparse, collections, contextlib, shutil, zipfile, uuid, datetime as dt, hashlib, json, os, re, socket, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright
from audit_support import (Audit, AuditSetupError, locate_root, backup, creds, roster, health, capacity_reference, export_report, safe_path, slug, utc, PERMISSION_CONTRACT, EXPECTED_PERSONAS, VIEWPORTS)
HERE=Path(__file__).resolve().parent
# Independent expectation from documented role responsibilities, not inferred from links under test.
RULES={
 '/patients':('patient.list',None), '/transfers':('transfer.view',None), '/beds':('beds.board',None),
 '/outpatients':('outpatient.view',None), '/assignments':('assignments.view',None), '/ward':('ward.board',None),
 '/nursing':('nursing.overview',{'nurse'}), '/staff':('staff.manage.hospital',{'manager'}),
 '/audit':('audit.read',None), '/admin':('admin.users',None), '/models':('admin.system',None), '/resources':('resources.manage',None),
 '/overview':(None,{'manager','coordinator','regional','admin'}), '/forecasts':(None,{'manager','regional','admin'}),
 '/alerts':(None,{'manager','regional','admin'}), '/schedule':(None,{'nurse','clinician'}), '/profile':(None,None), '/':(None,None)}
API={'/api/admin/users':'admin.users','/api/audit':'audit.read','/api/patients':'patient.list','/api/bed-board':'beds.board','/api/transfer-center':'transfer.view','/api/ward/board':'ward.board'}
ACCOUNTS={'staff_nurse':'jed06-nurse','charge_nurse':'jed06-charge-nurse','head_nurse':'jed06-head-nurse','director_of_nursing':'jed06-cno','resident':'qa-resident','specialist':'qa-specialist','consultant':'jed06-clinician','coordinator':'jed06-coordinator','manager':'jed06-manager','bed_manager':'jed06-bed-manager','resource_officer':'jed06-resource-officer','dispatcher':'jed06-dispatcher','transport':'jed06-transport','regional':'regional','admin':'admin'}
EXTRA={'staff_nurse':['/ward','/schedule','/patients'],'charge_nurse':['/assignments','/schedule'],'head_nurse':['/ward','/nursing'],'director_of_nursing':['/ward','/nursing'],'resident':['/ward','/schedule'],'specialist':['/ward','/schedule'],'consultant':['/ward','/outpatients'],'coordinator':['/beds','/patients'],'manager':['/resources','/forecasts','/staff','/audit'],'bed_manager':['/transfers'],'resource_officer':['/beds'],'dispatcher':['/transfers'],'transport':['/transfers'],'regional':['/forecasts','/audit'],'admin':['/admin','/models','/resources']}
def save(path,obj):
    # A unique sibling avoids collisions; Windows scanners may briefly lock the target.
    fd,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=path.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,'w',encoding='utf8') as f:json.dump(obj,f,indent=2)
        for attempt in range(6):
            try:tmp.replace(path);return
            except PermissionError:
                if attempt==5:raise
                time.sleep(.15*(attempt+1))
    finally:
        with contextlib.suppress(OSError):tmp.unlink(missing_ok=True)

def diagnostic(e,stage):
    # No exception message, paths, credentials, response bodies or arbitrary text.
    return f'{stage}: {type(e).__name__}; errno={getattr(e,"errno",None)}; winerror={getattr(e,"winerror",None)}'

def stop_owned(proc,entry,label,tree=False):
    if proc is None:return
    try:
        if proc.poll() is None:
            # Only a worker spawned by this verifier, never a process name or port.
            if tree and os.name=='nt':
                try:
                    result=subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=False)
                    if result.returncode and proc.poll() is None:entry('REVIEW','process cleanup',label+' tree termination returned nonzero')
                except Exception as e:entry('REVIEW','process cleanup',diagnostic(e,label))
            if proc.poll() is None:proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)
        entry('PASS','process cleanup',label+' owned process exited')
    except Exception as e:entry('BLOCKED','process cleanup',diagnostic(e,label))

def remove_private(work,entry):
    if work is None:return
    for delay in (0,.2,.5,1,2):
        time.sleep(delay)
        try:shutil.rmtree(work);entry('PASS','private cleanup','Temporary clone removed');return
        except FileNotFoundError as e:
            if not work.exists():entry('PASS','private cleanup','Temporary clone absent');return
            last=e
        except OSError as e:last=e
    entry('BLOCKED','private cleanup',diagnostic(last,'temporary clone removal')+'; retained privately outside results; close owned verifier processes before removing it locally')

def package_fallback(out,report):
    # Essential machine-readable evidence must survive optional gallery failures.
    report['summary']=dict(collections.Counter(x['status'] for x in report['checks']))
    save(out/'audit.json',report)
    archive=out.with_name(out.name+'-recovered.zip')
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for name in ('audit.json','progress.json','checkpoint.json'):
            if (out/name).is_file():z.write(out/name,name)
        for item in report['screenshots']:
            p=(out/item['file']).resolve()
            if p.is_relative_to(out.resolve()/'screenshots') and p.is_file():
                try:z.write(p,p.relative_to(out.resolve()))
                except OSError:pass
    return archive
def allowed(u,path):
    if path not in RULES:return False
    p,roles=RULES[path]
    if roles and u['role'] not in roles:return False
    if path=='/schedule':return bool(u.get('staff_id')) and ('schedule.physicians' if u['role']=='clinician' else 'schedule.request') in u['permissions']
    return not p or p in u['permissions']
def fixture_accounts(clone):
    # Only the throwaway snapshot. No change to staff records, passwords or original dataset.
    with contextlib.closing(sqlite3.connect(clone)) as c:
        for position in ('resident','specialist'):
            st=c.execute("SELECT id,display_name,email,hospital_id FROM staff WHERE hospital_id='JED06' AND role='physician' AND position=? AND active=1 AND id NOT IN (SELECT staff_id FROM account WHERE staff_id IS NOT NULL) ORDER BY id LIMIT 1",(position,)).fetchone()
            if st and not c.execute('SELECT 1 FROM account WHERE username=?',('qa-'+position,)).fetchone():
                c.execute('''INSERT INTO account(username,display_name,role,hospital_id,password_hash,must_change_password,active,failed_attempts,created_at,staff_id,email,approval_status) SELECT ?,?,'clinician',?,password_hash,0,1,0,created_at,?,?,'approved' FROM account WHERE username='jed06-clinician' ''',('qa-'+position,st[1],st[3],st[0],st[2]))
        c.commit()
def worker(cfg):
    out=Path(cfg['out']);part=Path(cfg['part']); persona=cfg['persona']; user=cfg['username']; pwd=cfg['password']; report={'checks':[],'screenshots':[],'completed':False,'persona':persona,'snapshot':cfg['snapshot'],'coverage_mode':cfg.get('mode','full')}
    axe=(HERE/'node_modules/axe-core/axe.min.js').read_text(encoding='utf8');a=Audit(out,report,cfg['base'],axe,[pwd]); a.meta={'account':user,'device':'desktop','theme':'light','route':'/','state':'home'}
    def checkpoint():
        try:save(part,report);return True
        except OSError as e:
            # Preserve traversal and retry on the next checkpoint. Parent records nonzero if final write fails.
            a.check('BLOCKED','checkpoint write',diagnostic(e,'checkpoint write'));return False
    def check(status,name,detail):a.check(status,name,detail);checkpoint()
    stage='browser launch'
    def goto(p,path,expect):
        nonlocal stage
        stage='navigation '+path
        a.meta.update(route=path,state='page');p.goto(cfg['base']+path,wait_until='domcontentloaded',timeout=12000);p.locator('main h1').wait_for(timeout=10000)
        # Match the application's 45s GET deadline; distinguish ward list from chart.
        ward_route=(path=='/ward' or (path=='/' and persona in ('charge_nurse','staff_nurse'))) and expect and persona in ('head_nurse','director_of_nursing','charge_nurse','staff_nurse')
        started=time.monotonic();deadline=started+(48 if ward_route else 10)
        loading=p.locator('main .loading:visible')
        if ward_route:loading=p.locator('main .loading:visible:not([data-ward-chart] .loading)')
        while time.monotonic()<deadline:
            if p.locator('main .error-box:visible').count():break
            if ward_route:
                if p.locator('[data-ward-board="ready"]').count() and not loading.count():break
            elif not loading.count():break
            p.wait_for_timeout(200)
        pending=loading.count()>0
        errors=p.locator('main .error-box:visible').count()
        if ward_route:
            ready=p.locator('[data-ward-board="ready"]').count()>0
            check('PASS' if ready and not pending else 'FAIL' if errors else 'BLOCKED','Ward board readiness',f'board marker={ready}; loading={pending}; error panels={errors}; wait={time.monotonic()-started:.1f}s')
            if ready:
                chart=p.locator('[data-ward-chart] .loading:visible')
                check('REVIEW' if chart.count() else 'PASS','Ward chart loading','Chart still loading; separate from board' if chart.count() else 'No visible chart loading indicator; may be unselected')
        elif pending:check('BLOCKED','page completion','Loading persists after bounded wait')
        denied=p.get_by_text('Not available for your role',exact=True).count()>0
        heading=p.locator('main h1').first.inner_text(timeout=3000)
        check('BLOCKED' if pending or (ward_route and not ready and not errors) else 'PASS' if denied!=expect else 'FAIL','direct route permission',f'Expected {"allowed" if expect else "denied"}; observed {"denied" if denied else "allowed"}')
        if expect:
            check('FAIL' if heading=='Patient' and path not in ('/patients',) else 'PASS','shared title mapping','Generic Patient title on non-patient page' if heading=='Patient' and path!='/patients' else 'No generic Patient title on tested route')
            check('FAIL' if p.locator('.error-box:visible').count() else 'PASS','visible error panels',str(p.locator('.error-box:visible').count()))
            if path == '/resources':
                beds=p.locator('button.bed:disabled')
                if beds.count():
                    styles=beds.evaluate_all('(xs)=>xs.map(x=>({opacity:getComputedStyle(x).opacity,disabled:x.disabled,label:x.getAttribute("aria-label")}))')
                    check('PASS' if all(x['opacity']=='1' and x['disabled'] and x['label'] for x in styles) else 'FAIL','noninteractive bed status visibility','Disabled bed controls remain fully visible and labelled')
                else:check('UNTESTED','noninteractive bed status visibility','No disabled bed controls on selected resource state')
            if path=='/':
                identity=p.locator('.pc-text b,.pc-text small')
                if identity.count():
                    clipped=identity.evaluate_all('(xs)=>xs.some(x=>x.scrollWidth>x.clientWidth+2 && getComputedStyle(x).overflow!=="visible")')
                    check('FAIL' if clipped else 'PASS','sidebar identity readability','Horizontal clipping check; inspect representative image')
                else:check('UNTESTED','sidebar identity readability','Profile text not visible')

        else:
            check('PASS' if heading=='Access restricted' else 'FAIL','restricted page title','Expected Access restricted')
        a.flush();checkpoint()
    def visual(p,path,device,theme):
        nonlocal stage
        stage='visual '+path+' '+device+' '+theme
        a.meta.update(route=path,state='representative',device=device,theme=theme)
        p.set_viewport_size(dict(zip(('width','height'),VIEWPORTS[device])))
        if p.evaluate('document.documentElement.dataset.theme || "light"')!=theme:p.get_by_role('button',name='Toggle dark mode').click(timeout=4000)
        check('PASS' if p.evaluate('document.documentElement.dataset.theme || "light"')==theme else 'FAIL','applied theme',theme)
        p.wait_for_timeout(350)
        sizes=p.evaluate('''()=>({doc:document.documentElement.scrollWidth-document.documentElement.clientWidth, main:document.querySelector('main')?document.querySelector('main').scrollWidth-document.querySelector('main').clientWidth:0})''')
        check('FAIL' if max(sizes.values())>3 else 'PASS','horizontal overflow',str(sizes))
        try:
            if not p.evaluate('Boolean(window.axe)'):p.evaluate(axe+'\n;void 0;')
            results=p.evaluate('''async()=>{const r=await Promise.race([axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}}),new Promise((_,rej)=>setTimeout(()=>rej(Error('timeout')),10000))]);return {violations:r.violations.map(v=>({id:v.id,count:v.nodes.length,impact:v.impact,elements:v.nodes.slice(0,12).map(n=>{try{const e=document.querySelector(n.target[0]);if(!e)return {tag:'unresolved'};return {tag:e.tagName.toLowerCase(),classes:[...e.classList].filter(c=>/^[a-z][a-z_-]{1,40}$/.test(c)).slice(0,8),foreground:getComputedStyle(e).color,background:getComputedStyle(e).backgroundColor}}catch{return {tag:'unresolved'}}})})),incomplete:r.incomplete.map(v=>({id:v.id,count:v.nodes.length}))}}''')
            a.check('FAIL' if results['violations'] else 'PASS','axe-core scan','Rule counts and sanitized structural elements only',axe=results);checkpoint()
            if results['incomplete']:check('REVIEW','accessibility manual review','Incomplete axe rules')
        except Exception:check('BLOCKED','axe-core scan','Evaluation failed or timed out')
        try:
            p.evaluate('''(secret)=>{const all=[secret,sessionStorage.getItem('epiload-session')].filter(Boolean);let w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);while(w.nextNode()){const n=w.currentNode;if(all.some(s=>n.textContent.includes(s))||/(?:password|secret|token)\\s*[:=]\\s*\\S{8,}/i.test(n.textContent))n.parentElement.setAttribute('data-audit-mask','1')}document.querySelectorAll('input,textarea,[contenteditable=true]').forEach(e=>{if(e.type==='password'||e.value||e.isContentEditable)e.setAttribute('data-audit-mask','1')})}''',pwd)
            n=len(report['screenshots'])+1;rel=f'screenshots/{slug(user)}/{cfg["snapshot"][:10]}-{uuid.uuid4().hex[:10]}-{n:02}-{device}-{theme}.jpg';dest=out/rel;dest.parent.mkdir(parents=True,exist_ok=True)
            p.screenshot(path=str(dest),type='jpeg',quality=72,full_page=False,animations='disabled',mask=[p.locator('[data-audit-mask],input[type=password]')],timeout=10000)
            report['screenshots'].append(dict(a.meta,id=f'S{n:03}',file=rel,full_page=False));checkpoint()
        except Exception:check('BLOCKED','representative screenshot','Capture failed')
        finally:
            with contextlib.suppress(Exception):p.evaluate("document.querySelectorAll('[data-audit-mask]').forEach(e=>e.removeAttribute('data-audit-mask'))")
    try:
        with sync_playwright() as pw:
            browser=None
            for channel in ('msedge','chrome',None):
                try:browser=pw.chromium.launch(channel=channel,headless=True,timeout=12000);break
                except Exception:pass
            if browser is None:raise RuntimeError('No usable local browser')
            context=None
            try:
                context=browser.new_context(viewport={'width':1440,'height':900},service_workers='block');context.route('**/*',a.guard)
                p=context.new_page();p.set_default_timeout(8000);p.set_default_navigation_timeout(12000);a.install_events(p)
                stage='login';u=a.login(p,user,pwd,settle=False);check('PASS' if u['persona']==persona else 'FAIL','persona login',f'Expected {persona}; observed {u["persona"]}')
                expected=set(PERMISSION_CONTRACT[persona]);check('PASS' if set(u['permissions'])==expected else 'FAIL','permission contract','Compared exact permission set')
                if cfg.get('mode','full')=='full':
                    # Server checks deliberately bypass UI, with the same authenticated session.
                    for endpoint,perm in API.items():
                        stage='API '+endpoint;st,_=a.get(p,endpoint);check('PASS' if (200<=st<300 if perm in expected else st in (401,403)) else 'FAIL','API authorization',f'{endpoint}: {st}; expected {"2xx" if perm in expected else "401/403"}')
                    stage='API /api/network';st,net=a.get(p,'/api/network')
                    if st==200:
                        hid=u.get('hospital_id');check('PASS' if not hid or {h['id'] for h in net['hospitals']}=={hid} else 'FAIL','hospital scope','Network scope compared')
                        for h in net['hospitals']:
                            for kind,d in h['departments'].items():
                                ref=capacity_reference(d);check('PASS' if all(d[k]==v for k,v in ref.items()) else 'FAIL','capacity formula',f'{h["id"]} {kind}: independent staffed/headroom/rate calculation')
                        if hid:
                            other='JED02' if hid!='JED02' else 'JED06'
                            for path in (f'/api/hospitals/{other}/layout',f'/api/forecasts/{other}',f'/api/forecasts/{other}/ed'):
                                stage='cross-hospital API';status,_=a.get(p,path);check('PASS' if status in (401,403,404) else 'FAIL','cross-hospital denial',safe_path(path)+': '+str(status))
                        if hid and 'beds.board' in expected:
                            stage='API capacity parity';st,b=a.get(p,'/api/bed-board');h=next(h for h in net['hospitals'] if h['id']==hid)
                            check('PASS' if st==200 and all(b['summary'][k]['admission_ready']==(0 if d['stale'] else d['available']) and b['summary'][k]['free_physical']==d['free_physical'] for k,d in h['departments'].items()) else 'FAIL','cross-dashboard capacity API parity','Bed Board vs Network')
                    else:check('FAIL','network request',str(st))
                    links=set(p.locator('nav a[href]').evaluate_all('(els)=>els.map(e=>new URL(e.href).pathname)'))
                    check('PASS' if all(allowed(u,x) for x in links) else 'FAIL','navigation permissions','Visible links compared to independent contract')
                    goto(p,'/',True);visual(p,'/','desktop','light')
                    for path in EXTRA[persona]:
                        if allowed(u,path):goto(p,path,True)
                        else:check('UNTESTED','planned positive page',path+' is not authorized for actual account')
                    for path in ('/admin','/resources','/schedule','/audit'):
                        if not allowed(u,path):goto(p,path,False)
                    if persona in ('manager','staff_nurse','regional'):
                        goto(p,'/',True);visual(p,'/','desktop','dark')
                        if persona in ('staff_nurse','regional'):visual(p,'/','mobile' if persona=='staff_nurse' else 'tablet','dark')
                else:
                    goto(p,'/',True);visual(p,'/','desktop','light')
                    if persona in ('manager','staff_nurse'):
                        visual(p,'/','desktop','dark')
                    if persona=='staff_nurse':visual(p,'/','mobile','dark')
                    if persona in ('head_nurse','director_of_nursing','charge_nurse') and allowed(u,'/ward'):
                        goto(p,'/ward',True)
                        if persona=='charge_nurse' and p.get_by_role('button',name='Whole unit',exact=True).count():
                            stage='Ward whole-unit selection';p.get_by_role('button',name='Whole unit',exact=True).click(timeout=4000)
                            try:p.locator('[data-ward-board="ready"][data-ward-scope="ward"]').wait_for(timeout=48000);check('PASS','Ward whole-unit selection','Board rendered')
                            except Exception as e:check('BLOCKED','Ward whole-unit selection',diagnostic(e,stage))
                        visual(p,'/ward','desktop','light')
                        # Explicit chart selection on isolated read-only board; no business mutation.
                        cards=p.locator('[data-ward-board] button.pcard')
                        if cards.count():
                            stage='Ward chart selection';cards.first.click(timeout=4000)
                            deadline=time.monotonic()+48;panel=p.locator('[data-ward-chart]')
                            while time.monotonic()<deadline and not (panel.locator('[data-chart-ready]').count() or panel.locator('.error-box:visible').count() or panel.get_by_text('This patient is not assigned to you.',exact=False).count()):p.wait_for_timeout(200)
                            ready=panel.locator('[data-chart-ready]').count()>0;restricted=panel.get_by_text('This patient is not assigned to you.',exact=False).count()>0;err=panel.locator('.error-box:visible').count()>0
                            check('FAIL' if err else 'PASS' if ready or restricted else 'BLOCKED','Ward selected chart settled',f'chart rendered={ready}; explicitly restricted={restricted}; error={err}; no mutation')
                        else:check('UNTESTED','Ward selected chart settled','No visible patients for this account')
                report['completed']=True;checkpoint()
            finally:
                try:
                    if context is not None:context.close()
                except Exception as e:check('REVIEW','browser context cleanup',diagnostic(e,'context close'))
                try:browser.close()
                except Exception as e:check('REVIEW','browser cleanup',diagnostic(e,'browser close'))
    except Exception as e:check('BLOCKED','account traversal',diagnostic(e,stage))
    finally:
        a.flush();persisted=checkpoint()
    return 0 if report['completed'] and persisted else 2

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--app-root');ap.add_argument('--db');ap.add_argument('--resume',action='store_true');ap.add_argument('--closure',action='store_true');ap.add_argument('--yes-synthetic',action='store_true');ap.add_argument('--role-timeout',type=int,default=120);args=ap.parse_args()
    if not 45<=args.role_timeout<=180:ap.error('role timeout must be 45–180 seconds')
    root=locate_root(args.app_root);db=Path(args.db).resolve() if args.db else root/'backend/runtime/epiload.sqlite3';py=root/'backend/.venv/Scripts/python.exe'
    base=HERE/'RESULTS';base.mkdir(exist_ok=True);prefix='closure-' if args.closure else 'targeted-';dirs=sorted(p for p in base.glob(prefix+'*') if p.is_dir());out=dirs[-1] if args.resume and dirs else base/(prefix+dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f'));out.mkdir(exist_ok=True)
    parts=out/'parts';parts.mkdir(exist_ok=True);report={'started':utc(),'version':'0.9.9-targeted','checks':[],'screenshots':[],'personas_seen':[],'mode':'read-only source snapshot; isolated login and route checks','privacy':'Synthetic only; no credentials, raw API bodies, cookies, traces, DB or private logs exported.'}
    def entry(status,name,detail):report['checks'].append(dict(status=status,check=name,detail=detail,account='setup',route='',state='',device='',theme=''))
    proc=None;work=None;eligible=False;active_worker=None;resume_rejected=False
    try:
        if not args.yes_synthetic and input('Confirm all records are synthetic (type SYNTHETIC): ').strip()!='SYNTHETIC':raise AuditSetupError('Synthetic confirmation required')
        if not db.is_file() or not py.is_file() or not (root/'frontend/dist/index.html').is_file():raise AuditSetupError('Launch/build the candidate first; local SQLite and backend venv required')
        try:live=health(8000)
        except OSError:
            if not args.closure:raise
            live=None;entry('INFO','local server','No reachable server on 8000; closure uses explicitly confirmed local synthetic SQLite copy only')
        if live is not None and (live.get('synthetic_operations') is not True or live.get('clinical_use') is not False or live.get('database')!='sqlite' or not str(live.get('version','')).startswith('0.9.9')):raise AuditSetupError('Live service must be v0.9.9 synthetic SQLite')
        fingerprint=hashlib.sha256()
        for folder in ('frontend/dist','frontend/src','backend/epiload'):
            for f in sorted((root/folder).rglob('*')):
                if f.is_file() and '__pycache__' not in f.parts:fingerprint.update(f.relative_to(root).as_posix().encode());fingerprint.update(f.read_bytes())
        fprint=fingerprint.hexdigest();manifest=out/'checkpoint.json'
        if args.closure:
            receipt=HERE/'closure_build_receipt.json'
            if receipt.is_file():
                try:
                    local=json.loads(receipt.read_text(encoding='utf8'))
                    digest=hashlib.sha256()
                    for folder in ('frontend/src','frontend/dist'):
                        for f in sorted((root/folder).rglob('*')):
                            if f.is_file():digest.update(f.relative_to(root).as_posix().encode());digest.update(f.read_bytes())
                    if local.get('exit')==0 and local.get('frontend_hash')==digest.hexdigest():
                        entry('PASS','local frontend build','npm run build (tsc -b and Vite) recorded with matching source/dist fingerprint');report['local_build_receipt']=local
                    else:entry('BLOCKED','local frontend build','Build receipt absent or does not match current frontend files')
                except (OSError,ValueError):entry('BLOCKED','local frontend build','Could not read build receipt')
            else:entry('UNTESTED','local frontend build','No closure build receipt; run APPLY_AND_VERIFY.cmd')
        if manifest.exists() and json.loads(manifest.read_text())['build']!=fprint:
            # Never overwrite an earlier run on a different build.
            resume_rejected=True;raise AuditSetupError('Build changed; previous results preserved. Start without --resume')
        save(manifest,{'build':fprint});eligible=True
        admin,demo=creds(root/'backend/runtime/initial_credentials.txt');work=Path(tempfile.mkdtemp(prefix='epi99-private-'));clone=work/'epiload.sqlite3';backup(db,clone);snap=hashlib.sha256(clone.read_bytes()).hexdigest();fixture_accounts(clone)
        entry('PASS','database isolation','Consistent source snapshot; fixture accounts only in temporary copy')
        env={k:v for k,v in os.environ.items() if not k.upper().startswith('EPILOAD_') and k.upper()!='DATABASE_URL'};env.update(EPILOAD_RUNTIME_DIR=str(work),DATABASE_URL='sqlite:///'+clone.as_posix(),EPILOAD_FRONTEND_DIST=str(root/'frontend/dist'),EPILOAD_SCHEDULER='0',EPILOAD_ROSTER_SYNC='0',EPILOAD_HOSTED_DEMO='0',EPILOAD_SEED_DEMO_USERS='1',EPILOAD_LOGIN_RATE_PER_MINUTE='120',PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        if port==8000:raise AuditSetupError('Isolated port collision')
        with (work/'server.log').open('wb') as log:proc=subprocess.Popen([str(py),'-m','uvicorn','epiload.main:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],cwd=root/'backend',env=env,stdout=log,stderr=subprocess.STDOUT)
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            if proc.poll() is not None:raise AuditSetupError('Isolated startup failed')
            try:
                h=health(port)
                if h.get('synthetic_operations') is True and h.get('database')=='sqlite':break
            except OSError:pass
            time.sleep(1)
        else:raise AuditSetupError('Isolated startup timeout')
        entry('PASS','isolated startup','Separate synthetic server ready')
        for persona,user in ACCOUNTS.items():
            part=parts/(persona+'.json')
            if args.resume and part.exists():
                try:
                    if json.loads(part.read_text(encoding='utf8')).get('completed'):continue
                except (OSError,ValueError) as e:entry('REVIEW','checkpoint read',diagnostic(e,persona))
            print('Checking',persona,flush=True)
            # Preserve old evidence and even prior incomplete closure attempt before replacing its part.
            if part.exists():
                history=out/'previous_attempts';history.mkdir(exist_ok=True)
                try:shutil.copy2(part,history/(persona+'-'+str(time.time_ns())+'.json'))
                except OSError as e:entry('BLOCKED','preserve checkpoint',diagnostic(e,persona));continue
            mode='full' if not args.closure or persona in ('specialist','bed_manager','resource_officer','transport','regional') else 'visual'
            cfg=dict(out=str(out),part=str(part),persona=persona,username=user,password=admin if user=='admin' else demo,base=f'http://127.0.0.1:{port}',snapshot=snap,mode=mode)
            # Each account is a separate process; disconnect/timeouts cannot stall remaining roles.
            try:
                r=active_worker=subprocess.Popen([sys.executable,__file__,'--worker'],stdin=subprocess.PIPE,text=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:r.communicate(json.dumps(cfg),timeout=args.role_timeout)
                except (subprocess.TimeoutExpired,KeyboardInterrupt):
                    stop_owned(r,entry,persona+' worker',tree=True);raise
                if r.returncode:entry('BLOCKED','account worker',persona+' did not complete; rerun --resume')
            except subprocess.TimeoutExpired:entry('BLOCKED','account timeout',persona+' exceeded per-account limit; rerun --resume')
            except OSError as e:entry('BLOCKED','account worker',diagnostic(e,persona))
            finally:
                if active_worker is not None and active_worker.poll() is None:stop_owned(active_worker,entry,persona+' worker',tree=True)
                active_worker=None
            completed=[]
            for pp in parts.glob('*.json'):
                try:
                    if json.loads(pp.read_text(encoding='utf8')).get('completed'):completed.append(pp.stem)
                except (OSError,ValueError):continue
            save(out/'progress.json',{'checks':report['checks'],'completed':completed})
    except (Exception,KeyboardInterrupt) as e:entry('BLOCKED','setup or interrupted',str(e) if isinstance(e,AuditSetupError) else type(e).__name__+' (private details omitted)')
    finally:
        if resume_rejected:
            print('Build mismatch: previous results preserved. Start without --resume.');return 2
        stop_owned(active_worker,entry,'account worker',tree=True)
        stop_owned(proc,entry,'isolated server')
        remove_private(work,entry)
        snaps=set()
        for persona in ACCOUNTS:
            p=parts/(persona+'.json')
            if not eligible or not p.exists():entry('UNTESTED','persona',persona);continue
            try:r=json.loads(p.read_text(encoding='utf8'))
            except (OSError,ValueError) as e:entry('BLOCKED','part recovery',diagnostic(e,persona));continue
            report['checks'].extend(r['checks']);snaps.add(r['snapshot'])
            for s in r['screenshots']:
                if (out/s['file']).is_file():s['id']=f'S{len(report["screenshots"])+1:03}';report['screenshots'].append(s)
                else:entry('BLOCKED','indexed screenshot missing',persona)
            if r['completed']:report['personas_seen'].append(persona)
            else:entry('UNTESTED','remaining persona coverage',persona)
        report['snapshot_hashes']=sorted(snaps)
        if len(snaps)>1:entry('REVIEW','resumed snapshots','Roles ran against distinct snapshots; do not infer cross-run synchronization')
        entry('UNTESTED','workflow mutations in browser','Run isolated backend lifecycle regression separately; this utility does not click clinical mutations')
        entry('UNTESTED','exhaustive routes, tabs and states','Targeted desktop routes only; representative dark/mobile/tablet; manual UX and accessibility review required')
        # Do not remove historical evidence. Export only indexed current screenshots.
        if args.closure:entry('INFO','scope','Five incomplete personas full traversal; other roles accessibility rechecks only; Ward targeted. Historical v0.9.9 evidence remains separate.')
        report['finished']=utc()
        save(out/'audit.json',report)
        try:archive=export_report(out,report)
        except Exception as e:
            entry('BLOCKED','gallery/export',diagnostic(e,'optional report generation'));archive=package_fallback(out,report)
        print('Review then upload:',archive)
    return 1 if any(x['status'] in ('FAIL','BLOCKED','UNTESTED','REVIEW') for x in report['checks']) else 0
if __name__=='__main__':sys.exit(worker(json.load(sys.stdin)) if sys.argv[1:]==['--worker'] else main())
