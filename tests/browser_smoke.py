"""Optional Chromium smoke test: real DOM and events, synthetic server responses.
Run: python tests/browser_smoke.py (requires playwright + Chromium on the test host).
No browser dependencies are included in the application image.
"""
import json, os, sys, pathlib
from playwright.sync_api import sync_playwright
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from test_http import HTTPTests

ROOT = pathlib.Path(__file__).resolve().parents[1] / 'static'
CORE = ROOT.parent / 'core/static'
ROLES = ('admin', 'manager', 'finance', 'instructor', 'viewer')


# Collect real API responses for a synthetic role to replay through the browser transport.
def fixture(case, role):
    cookie, _ = case.login(role)
    paths = ['/api/session', '/api/state', '/api/help']
    if role == 'admin':
        paths += ['/api/users','/api/diagnostics/notifications','/api/diagnostics/reports']
    if role in ('admin', 'manager'):
        paths += ['/api/audit?', '/api/import']
    return {path: case.call(path, cookie=cookie)[1] for path in paths}


# Load static files and API responses with Playwright routing, not a live browser-to-server connection.
def boot(browser, responses, mobile=False):
    ctx = browser.new_context(viewport={'width': 390 if mobile else 1280, 'height': 844 if mobile else 900}, has_touch=mobile, is_mobile=mobile)
    page = ctx.new_page()
    errors = []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.set_content('<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body><div id="root"></div><dialog id="modal"></dialog><div id="toast" role="status"></div></body></html>')
    page.add_style_tag(content=(CORE / 'style.css').read_text())
    page.add_style_tag(content=(ROOT / 'domain.css').read_text())
    # Use real API fixture responses over a deterministic browser-side transport.
    # about:blank may not expose randomUUID; it is not needed for a real secure origin.
    page.add_script_tag(content='''window.__fixture = ''' + json.dumps(responses) + ''';
      window.__writes=[];window.__requests=[];
      window.fetch=async (path,options)=>{
        window.__requests.push({path,headers:options?.headers});
        const captureId='a'.repeat(32);
        if(path==='/api/diagnostics/start'){window.__writes.push(JSON.parse(options.body));return {ok:true,status:200,json:async()=>({id:captureId,expires_in:900})}}
        if(path==='/api/diagnostics/finish'){window.__writes.push(JSON.parse(options.body));return {ok:true,status:200,json:async()=>({id:captureId,submitted:true})}}
        if(options?.method==='POST'){window.__writes.push(JSON.parse(options.body));return {ok:true,json:async()=>path==='/api/import/preview'?{summary:{students_changed:1},warnings:{},applied:false,preview_token:'synthetic-preview'}:path==='/api/import/apply'?{summary:{students_changed:1},warnings:{},applied:true}:{ok:true}}}
        if(path in window.__fixture)return {ok:true,json:async()=>structuredClone(window.__fixture[path])};
        throw Error('Unexpected path '+path);
      };
      if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> '00000000-0000-4000-8000-000000000001'});
    ''')
    for folder,file in [(CORE,'ui-defaults.js'),(ROOT,'ui-config.js'),(ROOT,'product-guide.js'),(CORE,'guide.js'),(CORE,'diagnostics.js'),(CORE,'core.js'),(ROOT,'app.js')]:
        page.add_script_tag(content=(folder / file).read_text())
    page.evaluate('boot()')
    page.locator('.shell').wait_for()
    return ctx, page, errors


# Open a named view through the same navigation controls as an operator.
def navigate(page, name):
    page.locator(f'.nav [data-nav="{name}"]').click()
    page.locator('.guide-context').wait_for()


# Verify contextual-help interactions and geometry with actual DOM events.
def check_popup(page, key, action='hover'):
    q=page.locator(f'button[data-guide="{key}"]').first
    if action=='hover': q.hover()
    elif action=='tap': q.tap()
    else: q.focus()
    popup=page.locator('.guide-popup')
    popup.wait_for(state='visible')
    assert popup.inner_text().strip()
    bounds=popup.bounding_box(); viewport=page.viewport_size
    assert bounds['x']>=0 and bounds['y']>=0 and bounds['x']+bounds['width']<=viewport['width']+1
    assert bounds['y']+bounds['height']<=viewport['height']+1
    assert q.get_attribute('aria-describedby')
    return q


# Run optional desktop/mobile smoke checks using fictional data only.
def main():
    case=HTTPTests(); case.setUp()
    try:
        fixtures={role:fixture(case,role) for role in ROLES}
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or ('/usr/bin/chromium' if pathlib.Path('/usr/bin/chromium').is_file() else None), headless=True, args=['--no-sandbox'])
            try:
                for role in ROLES:
                    ctx,page,errors=boot(browser,fixtures[role]);assert page.locator('.guide-start').is_visible()
                    assert page.locator('.guide-task').count()>=3
                    assert page.locator('[data-diag-action=start]').count()==1
                    assert page.locator('.nav [data-nav=diagnostics]').count()==int(role=='admin')
                    assert page.locator('#logout + #aboutLink').count()==1
                    assert fixtures[role]['/api/session']['product_version'] in page.locator('#aboutLink').inner_text()
                    page.locator('#aboutLink').click();assert page.locator('h1').inner_text()=='About'
                    assert fixtures[role]['/api/session']['core_version'] in page.locator('.about-details').inner_text()
                    assert page.locator('#season').count()==0
                    page.get_by_role('button',name='Back to overview').click();assert page.locator('.guide-start').is_visible()
                    check_popup(page,'global.season','focus');page.keyboard.press('Escape');assert not page.locator('.guide-popup').count()
                    navigate(page,'calendar');
                    if role=='instructor':
                        assert 'Group schedule' in page.locator('h1').inner_text()
                        assert not page.locator('[data-guide="status.paid"]').count()
                    else: check_popup(page,'status.due');page.keyboard.press('Escape')
                    navigate(page,'attendance');check_popup(page,'status.excused');page.keyboard.press('Escape')
                    navigate(page,'help');page.locator('.matrix').wait_for();assert page.locator('.matrix th.currentrole').inner_text().lower()==role
                    if role=='admin':
                        navigate(page,'payments');page.locator('[data-edit="payments"]').first.click();page.locator('#recordForm').wait_for()
                        check_popup(page,'payments.coverage_mode','focus');page.keyboard.press('Escape');assert page.locator('dialog').evaluate('(e)=>e.open')
                        assert page.locator('label[for="field-coverage_mode"]').count()==1
                        page.locator('[name=coverage_mode]').select_option('custom')
                        assert not page.locator('[data-guide="payments.modules"]').is_visible()
                        page.locator('[name=coverage_mode]').select_option('monthly')
                        assert page.locator('[data-guide="payments.modules"]').is_visible()
                        assert not page.locator('[data-guide="payments.lessons"]').is_visible()
                        check_popup(page,'payments.amount');page.locator('[data-close]').click();assert not page.locator('.guide-popup').count()
                        navigate(page,'users');page.locator('[data-useredit]').first.click();check_popup(page,'users.role','focus');page.keyboard.press('Escape');assert page.locator('dialog').evaluate('(e)=>e.open')
                    assert not errors, errors
                    assert page.evaluate('window.__writes.length')==0
                    ctx.close();print('PASS role:',role)
                ctx,page,errors=boot(browser,fixtures['admin']);navigate(page,'imports');assert page.locator('#importValidate').is_disabled();assert page.locator('#importApply').is_disabled()
                page.locator('#importFiles').set_input_files([{'name':'groups.csv','mimeType':'text/csv','buffer':b'example'}]);assert page.locator('#importValidate').is_disabled()
                page.locator('#importFiles').set_input_files([{'name':name+'.csv','mimeType':'text/csv','buffer':b'example'} for name in ('groups','students','enrollments','calendar','payments')]);assert page.locator('#importValidate').is_enabled()
                page.locator('#importValidate').click();page.locator('#importReport h3').first.wait_for();assert 'Validation passed' in page.locator('#importReport').inner_text();assert page.locator('#importApply').is_enabled()
                page.locator('#importFiles').set_input_files([{'name':'example.xlsx','mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':b'example'}]);assert page.locator('#importApply').is_disabled();page.locator('#importValidate').click();page.locator('#importReport h3').first.wait_for()
                page.once('dialog',lambda d:d.accept());page.locator('#importApply').click();page.get_by_text('Import committed successfully.').wait_for();assert 'Import completed' in page.locator('#importReport').inner_text();assert not errors,errors;ctx.close();print('PASS browser import selection, preview, invalidation and confirmation (simulated transport)')

                ctx,page,errors=boot(browser,fixtures['finance']);page.once('dialog',lambda d:d.accept());page.locator('[data-diag-action=start]').click();page.locator('[data-diag-action=finish]').wait_for();navigate(page,'payments');page.locator('[data-edit=payments]').first.click();page.locator('#recordForm').wait_for()
                page.locator('[name=notes]').fill('PRIVATE_UI_SENTINEL');page.locator('[name=amount]').focus();page.locator('dialog [data-diag-action=finish]').click();page.get_by_text('Report submitted ·').wait_for();writes=page.evaluate('window.__writes');submitted=writes[-1];assert submitted['id']=='a'*32;assert any(e['action']=='function' and e.get('function')=='editForm' for e in submitted['events']);assert 'PRIVATE_UI_SENTINEL' not in json.dumps(submitted);assert not errors,errors;ctx.close();print('PASS diagnostic recording and modal submission')
                sample=dict(fixtures['admin']);sample['/api/diagnostics/notifications']={'unread':1,'latest':'a'*32};sample['/api/diagnostics/reports']={'unread':1,'latest':'a'*32,'reports':[{'id':'a'*32,'created':'2026-12-02T09:00:00+00:00','reporter':'finance@example.test','role':'finance','duration_ms':1000,'request_count':2,'error_count':1,'browser_event_count':10,'client_error_count':0,'bytes':1024,'version':'0.2.4','acknowledged':False,'truncated':False}]}
                ctx,page,errors=boot(browser,sample);page.locator('#diagUnread').wait_for(state='visible');navigate(page,'diagnostics');assert page.get_by_text('finance@example.test').is_visible();assert page.locator('a[download]').get_attribute('href').endswith('a'*32);assert page.locator('[data-diag-action=ack]').count()==1;assert not errors,errors;ctx.close();print('PASS admin notification and report dashboard')
                ctx,page,errors=boot(browser,fixtures['admin'],mobile=True)
                q=check_popup(page,'global.season','tap');q.tap();assert not page.locator('.guide-popup').count()
                page.locator('#aboutLink').tap();assert page.locator('h1').inner_text()=='About'
                assert page.locator('.about-details').is_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.get_by_role('button',name='Back to overview').tap();assert page.locator('.guide-start').is_visible()
                assert not errors,errors;ctx.close();print('PASS touch and small viewport')
                # Verify compact financial display and administrator-managed account names.
                named=dict(fixtures['admin']);named['/api/session']=dict(named['/api/session']);named['/api/session']['user']=dict(named['/api/session']['user'],display_name='Example Admin')
                ctx,page,errors=boot(browser,named);assert 'Example Admin' in page.locator('.sidefoot').inner_text();assert '10,000֏' in page.locator('#view').inner_text()
                navigate(page,'payments');assert '10,000֏' in page.locator('#view').inner_text();assert '10,000 AMD' not in page.locator('#view').inner_text()
                navigate(page,'users');page.locator('[data-useredit]:not([data-useredit=""])').first.click();page.locator('[name=first_name]').fill('Example');page.locator('[name=last_name]').fill('Person');page.locator('#userForm button.primary').click();page.locator('#userForm').wait_for(state='hidden');assert page.evaluate('window.__writes.at(-1).first_name')=='Example';assert page.evaluate('window.__writes.at(-1).last_name')=='Person';assert not errors,errors;ctx.close();print('PASS compact currency and account names')
                blank=dict(fixtures['admin']); blank['/api/state']=dict(blank['/api/state']);
                for key in ('seasons','students','groups','enrollments','payments','pauses','attendance','exceptions','coverage'):
                    blank['/api/state'][key]=[]
                blank['/api/state']['schedules']={};blank['/api/state']['payment_coverage']={}
                ctx,page,errors=boot(browser,blank);navigate(page,'payments');assert 'Create a season' in page.locator('.guide-empty').inner_text();assert not errors,errors;ctx.close();print('PASS empty workspace prerequisites')
            finally:browser.close()
    finally:case.tearDown()

if __name__=='__main__':main()
