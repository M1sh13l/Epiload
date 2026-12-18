"""Read-only browser navigation smoke; must be run on a built local synthetic instance.
Prompts for demo/admin passwords if environment variables are absent. No passwords logged.
Not a complete functional E2E suite. Never point this at a real system.
"""
import os, getpass, json, sys
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
URL = os.getenv('EPILOAD_E2E_URL','http://127.0.0.1:8000')
assert urlsplit(URL).hostname in ('127.0.0.1','localhost'), 'Use a local disposable demo only'
demo = os.getenv('EPILOAD_E2E_PASSWORD') or getpass.getpass('Demo password: ')
admin = os.getenv('EPILOAD_E2E_ADMIN_PASSWORD') or getpass.getpass('Admin password: ')
users = ['admin','regional'] + ['jed06-'+role for role in ('nurse','icu-nurse','charge-nurse','head-nurse','icu-head-nurse','cno','clinician','icu-clinician','manager','coordinator','bed-manager','resource-officer','dispatcher','transport')]
results=[]
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None)
    for user in users:
        context=browser.new_context(viewport={'width':1440,'height':950})
        page=context.new_page(); failures=[]
        page.on('pageerror',lambda exc: failures.append(str(exc)))
        page.on('response',lambda r: failures.append(f'API {r.status} {urlsplit(r.url).path}') if '/api/' in r.url and r.status>=400 else None)
        result={'role_alias':user,'routes':[],'errors':failures}
        try:
            page.goto(URL,wait_until='domcontentloaded')
            page.locator('input[autocomplete=username]').fill(user)
            page.locator('input[autocomplete=current-password]').fill(admin if user=='admin' else demo)
            page.locator('form.auth-form button.primary').click()
            expect(page.locator('aside nav')).to_be_visible(timeout=30000)
            links=page.locator('aside nav a').evaluate_all('(nodes) => nodes.map(a => a.getAttribute("href"))')
            for href in links:
                page.locator(f'aside nav a[href="{href}"]').click()
                page.wait_for_url(URL.rstrip('/')+href,timeout=20000)
                expect(page.locator('main h1')).to_be_visible(timeout=20000)
                page.wait_for_timeout(1000)
                if page.locator('main .error-box:visible').count(): failures.append('Visible error at '+href)
                result['routes'].append(href)
        except Exception as exc:
            failures.append(type(exc).__name__+': '+str(exc))
        finally:
            results.append(result); context.close()
    browser.close()
print(json.dumps(results,indent=2))
sys.exit(1 if any(r['errors'] for r in results) else 0)
