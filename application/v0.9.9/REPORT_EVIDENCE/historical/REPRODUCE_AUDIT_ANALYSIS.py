import json,csv,collections,re,hashlib,zipfile,pathlib
from pathlib import Path
import argparse
ap=argparse.ArgumentParser();ap.add_argument('audit_json',type=Path);ap.add_argument('report_html',type=Path);ap.add_argument('baseline_zip',type=Path);args=ap.parse_args()
root=Path(__file__).resolve().parents[1]; ev=root/'REPORT_EVIDENCE'; j=json.loads(args.audit_json.read_text(encoding='utf8')); checks=j['checks']
counts=collections.Counter(r['status'] for r in checks); groups=collections.Counter(); rules=collections.Counter(); account=collections.defaultdict(collections.Counter)
for r in checks:
    account[r.get('account','')][r['status']]+=1
    if r['status'] not in ('FAIL','REVIEW','BLOCKED','UNTESTED'):continue
    name=r['check']; detail=r.get('detail',''); endpoint=''; cause=detail
    if name=='axe-core scan':
        for v in r.get('axe',{}).get('violations',[]):
            rules[v['id']]+=1
            groups[(r['status'],name,r.get('route',''),r.get('account',''),'',v['id'],'Accessibility observation; shared component investigation')]+=1
        continue
    if name=='HTTP response':
        m=re.match(r'(\d+) (.*)',detail); endpoint=m[2] if m else detail;cause=m[1] if m else 'unknown'; classification='Investigate route and authorization context; denial alone is not a defect'
    elif name=='console error':classification='Correlate with API or traversal; message intentionally omitted'
    elif name=='failed request':classification='Possible navigation cancellation; not confirmed application defect'
    elif name=='loading state':classification='Bounded wait exceeded; not proof of indefinite loading'
    elif name=='horizontal overflow':classification='Responsive layout observation; verify local scroll vs document overflow';cause='overflow observed'
    elif name=='axe manual review':classification='Manual review required; not an automated violation'
    elif r['status']=='UNTESTED':classification='Coverage gap, not application failure'
    elif r['status']=='BLOCKED':classification='Execution interrupted/blocked; no conclusion'
    else:classification='Review evidence and source; not automatically a unique defect'
    groups[(r['status'],name,r.get('route',''),r.get('account',''),endpoint,cause,classification)]+=1
with (ev/'AUDIT_DEDUPLICATED.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f);w.writerow(['status','check_or_component','route','account','endpoint','cause_or_observation','classification','count']);w.writerows([(*k,n) for k,n in groups.most_common()])
with (ev/'AUDIT_ACCESSIBILITY_RULES.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['rule','scan_records_with_rule']);w.writerows(rules.most_common())
with (ev/'AUDIT_ACCOUNT_COVERAGE.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['account',*sorted(counts)]);w.writerows([[a,*[v[s] for s in sorted(counts)]] for a,v in sorted(account.items())])
print('groups',len(groups),'rules',rules)
(ev/'AUDIT_SUMMARY.json').write_text(json.dumps({'source_audit_sha256':hashlib.sha256(args.audit_json.read_bytes()).hexdigest(),'source_html_sha256':hashlib.sha256(args.report_html.read_bytes()).hexdigest(),'version':j['version'],'started':j['started'],'finished':j.get('finished'),'counts':dict(counts),'checks':len(checks),'indexed_screenshots':len(j['screenshots']),'personas_seen':j.get('personas_seen'),'accounts_selected':j.get('accounts_selected'),'grouped_observations':len(groups),'axe_rules':dict(rules),'note':'Repeated axe violations explode one record to multiple rule groups; these groups are not unique root causes. Source screenshot files were not supplied.'},indent=2))
# Byte-level integrity versus baseline archive for protected files, and change inventory.
zpath=args.baseline_zip;z=zipfile.ZipFile(zpath); names=[n for n in z.namelist() if not n.endswith('/')]; prefix=names[0].split('/')[0]+'/'
protected=('backend/frozen/','backend/selected_models/','backend/seed_data/','docs/selected_models/','docs/original_requirements/')
changes=[]; unchanged=[];bad=[]
for n in names:
    rel=n.removeprefix(prefix); p=root/rel
    a=hashlib.sha256(z.read(n)).hexdigest(); b=hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else 'MISSING'
    if rel.startswith(protected):
        if a!=b:bad.append(rel)
        unchanged.append((rel,a,b,'MATCH' if a==b else 'MISMATCH'))
    if a!=b:changes.append((rel,'modified' if p.is_file() else 'missing'))
assert not bad,bad
with (ev/'RESEARCH_INTEGRITY.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['file','baseline_sha256','candidate_sha256','result']);w.writerows(unchanged)
(ev/'RESEARCH_INTEGRITY.txt').write_text(f'Baseline: {zpath.name}\nBaseline ZIP SHA256: {hashlib.sha256(zpath.read_bytes()).hexdigest()}\nProtected files compared: {len(unchanged)}; mismatches: 0\nNo modifications to frozen model, dataset, selected-model reports or original-requirements files.\n')
with (ev/'CHANGED_BASELINE_FILES.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['file','change']);w.writerows(changes)
print('protected',len(unchanged),'changes',changes)
