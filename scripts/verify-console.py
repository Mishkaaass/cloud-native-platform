#!/usr/bin/env python3
"""Browser -> authenticated operator -> real Kubernetes drills; no mocks."""
import argparse
import hashlib
import http.client
import json
import os
import re
import shlex
import tempfile
import threading
from pathlib import Path

import lab
import operator_console as oc
from playwright.sync_api import expect, sync_playwright

def request(server,method,path,body=None,headers=None):
    c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=15)
    try:
        c.request(method,path,body=body,headers=headers or {})
        r=c.getresponse()
        return r.status,r.read()
    finally:c.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--linux-sudo',action='store_true')
    p.add_argument('--system-chrome',action='store_true')
    args=p.parse_args();lab.SUDO=args.linux_sudo;os.umask(0o077)
    console=oc.Console()
    mode=console.owned['mode']
    out=lab.LAB/'console-evidence';out.mkdir(mode=0o700,exist_ok=True)
    evidence=Path(tempfile.mkdtemp(prefix='run-',dir=out))
    result={'source_commit':lab.run(['git','rev-parse','HEAD'],capture=True,quiet=True).stdout.strip(),
            'source_digest':console.owned['source'],'mode':mode,'external_secrets':bool(console.owned.get('external_secrets')),'operations':[],'screenshots':[]}
    def screenshot(page,name):
        path=evidence/name
        page.screenshot(path=str(path),full_page=True,animations='disabled')
        result['screenshots'].append({'name':name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    with oc.make_server(console) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        token={'X-Lab-Session':console.token}
        exact=dict(token,Origin=server.origin,**{'Content-Type':'application/json'})
        body='{"action":"check"}'
        try:
            assert request(server,'GET','/api/snapshot')[0]==403
            assert request(server,'GET','/api/snapshot',headers=dict(token,Host='evil.example'))[0]==403
            assert request(server,'POST','/api/run',body,dict(exact,Origin='http://evil.example'))[0]==403
            assert request(server,'POST','/api/run','{"action":"down"}',exact)[0]==400
            assert console.operations()['current'] is None
            print('PASS: console rejects missing session, foreign Host/Origin and non-allowlisted action',flush=True)
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True,channel='chrome' if args.system_chrome else None)
                try:
                    page=browser.new_page(viewport={'width':1440,'height':1000},service_workers='block')
                    errors=[];external=[]
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.on('request',lambda req:external.append(req.url.split('#')[0]) if req.url.startswith(('http://','https://')) and not req.url.startswith(server.origin+'/') else None)
                    response=page.goto(server.origin+'/#'+console.token,wait_until='domcontentloaded',timeout=30000)
                    assert response and response.status==200
                    assert "frame-ancestors 'none'" in response.headers.get('content-security-policy','')
                    expect(page.locator('#connection')).to_have_text('LIVE',timeout=60000)
                    expect(page.locator('#k-nodes')).to_have_text('2 / 2')
                    expect(page.locator('#k-pods')).to_have_text('2 / 2',timeout=60000)
                    expect(page.locator('#k-inventory')).to_have_text('Ready')
                    assert page.locator('#top-pods .pod-node').count()==2
                    expect(page.locator('footer')).to_contain_text('Developed by Moshe Bogo')
                    expect(page.locator('.rail-credit')).to_be_visible()
                    expect(page.locator('.rail-credit')).to_have_text('Developed by Moshe Bogo')
                    expect(page.locator('.brand-name')).to_have_text('cloud-native-platform')
                    expect(page).to_have_title('cloud-native-platform')
                    expect(page.locator('#op-command')).to_have_text('No command started')
                    expect(page.locator('#overview-progress')).to_contain_text('experiments verified',timeout=60000)
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                    screenshot(page,'overview.png')
                    page.locator('[data-go="workshop"]').first.click()
                    expect(page.locator('#missions')).to_contain_text('Verify network isolation')
                    expect(page.locator('#missions details[open]')).to_have_count(1)
                    page.locator('#missions details[open] [data-run="check"]').click()
                    expect(page.locator('#experiment-dialog')).to_be_visible()
                    expect(page.locator('#dialog-expected')).to_contain_text('TCP connections fail')
                    page.locator('#cancel-run').click()
                    expect(page.locator('#experiment-dialog')).not_to_be_visible()
                    assert console.operations()['current'] is None
                    page.locator('[data-page="workloads"]').click()
                    actual=console.snapshot()
                    for pod in actual['pods']:expect(page.locator('#pods')).to_contain_text(pod['name'])
                    expect(page.locator('#nodes tr')).to_have_count(2)
                    page.locator('[data-page="network"]').click()
                    expect(page.locator('#policies')).to_contain_text('default-deny')
                    expect(page.locator('#secrets')).to_contain_text('inventory-credentials')
                    assert len(actual['secret_refs'])>=2
                    screenshot(page,'network.png')
                    page.locator('[data-page="vault"]').click()
                    if console.owned.get('external_secrets'):
                        expect(page.locator('#vault-facts')).to_contain_text('OpenBao / KV v2')
                        expect(page.locator('#vault-facts')).to_contain_text('True')
                        expect(page.locator('section[data-view="vault"] [data-run="secret-rotate"]')).to_be_enabled(timeout=60000)
                    else:
                        expect(page.locator('section[data-view="vault"] [data-run="secret-rotate"]')).to_be_disabled()
                    screenshot(page,'external-secrets.png')
                    page.locator('[data-page="delivery"]').click()
                    if mode=='helm':
                        expect(page.locator('#delivery-title')).to_have_text('Helm release history')
                        expect(page.locator('section[data-view="delivery"] [data-run="gitops-drill"]')).to_be_disabled()
                    else:
                        expect(page.locator('#delivery-title')).to_have_text('Argo CD application status')
                        expect(page.locator('#delivery-state')).to_contain_text(console.owned['revision'])
                        expect(page.locator('section[data-view="delivery"] [data-run="canary"]')).to_be_disabled()
                    screenshot(page,'releases.png')
                    page.locator('[data-page="cloud"]').click()
                    expect(page.locator('section[data-view="cloud"]')).to_contain_text('AWS not deployed')
                    print('PASS: real inventory, network, secret references, ownership and cloud boundary',flush=True)
                    def run(action,view):
                        page.locator('[data-page="'+view+'"]').click()
                        button=page.locator('section[data-view="'+view+'"] [data-run="'+action+'"]')
                        expect(button).to_be_enabled(timeout=60000)
                        button.click()
                        expect(page.locator('#experiment-dialog')).to_be_visible()
                        expect(page.locator('#dialog-expected')).not_to_be_empty()
                        with page.expect_response(lambda r:r.url==server.origin+'/api/run' and r.request.method=='POST',timeout=30000) as submitted:
                            page.locator('#confirm-run').click()
                        reply=submitted.value
                        assert reply.status==202,action
                        payload=reply.json();ident=payload['id']
                        expected_argv=[oc.sys.executable,str(lab.ROOT/'scripts/lab.py'),*(['--linux-sudo'] if console.owned['sudo'] else []),action]
                        assert payload['command']==shlex.join(expected_argv)
                        expect(page.locator('#op-command')).to_have_text('$ '+payload['command'],timeout=30000)
                        expect(page.locator('#op-status')).to_have_attribute('data-operation-id',ident,timeout=30000)
                        if action=='scale':
                            # Wake on either real scale-out OR a terminal result; never
                            # wait for a measurement that a failed drill cannot produce.
                            page.wait_for_function("""id => {
                                const status = document.getElementById('op-status');
                                const pods = document.getElementById('k-pods');
                                return status.dataset.operationId === id &&
                                    (['FAILED','PASSED'].includes(status.textContent) ||
                                    /^[3-5] \/ [3-5]$/.test(pods.textContent));
                            }""",arg=ident,timeout=240000)
                            if page.locator('#op-status').inner_text()=='FAILED':
                                oc.require_operation_passed(console.operations(),ident,action)
                            expect(page.locator('#k-pods')).to_have_text(re.compile(r'^[3-5] / [3-5]$'),timeout=1000)
                            page.locator('[data-page="overview"]').click()
                            screenshot(page,'scale-out.png')
                        # FAILED is terminal, not a reason to wait out the success timeout.
                        expect(page.locator('#op-status')).to_have_text(re.compile(r'^(PASSED|FAILED)$'),timeout=660000)
                        final=oc.require_operation_passed(console.operations(),ident,action)
                        expect(page.locator('#op-verdict')).to_contain_text('Verified (exit 0)')
                        expect(page.locator('#op-log')).not_to_have_text('No operation output yet.')
                        logs='\n'.join(final['logs'])
                        expected={'check':'PASS: authenticated catalog','recovery':'PASS: Deployment replaced',
                                  'scale':'PASS: automatic scale-in','canary':'PASS: promoted real v2',
                                  'rollback':'PASS: real readiness failure','gitops-drill':'PASS: Argo CD self-healed',
                                  'secret-verify':'PASS: external secret boundary','secret-rotate':'PASS: external secret rotated'}[action]
                        assert expected in logs,action
                        if action=='scale':assert final['evidence']['load']['completed']>0
                        if action=='canary':assert any(set(s['releases'])=={'v1','v2'} for s in final['evidence']['samples'])
                        if action=='secret-rotate':
                            rotation=final['evidence']['secret_rotation']
                            assert rotation['old_http']==401 and rotation['new_http']==200 and rotation['to_version']==rotation['from_version']+1 and rotation['audit_reads']>0
                            expect(page.locator('#rotation-facts')).to_contain_text('HTTP 200 / 401')
                            screenshot(page,'secret-rotation.png')
                        result['operations'].append({'action':action,'exit_code':0,'evidence':final['evidence']})
                        print('PASS: browser initiated actual '+action+' experiment',flush=True)
                    sequence=[('check','network'),('recovery','workloads'),('scale','overview'),('canary','delivery'),('rollback','delivery'),('check','network')] if mode=='helm' else [('gitops-drill','delivery')]
                    if console.owned.get('external_secrets'):sequence=[('secret-verify','vault'),('secret-rotate','vault')]+sequence
                    for action,view in sequence:run(action,view)
                    page.locator('[data-page="workshop"]').click()
                    expect(page.locator('#missions')).to_contain_text('Last result: PASSED')
                    expected_count=7 if console.owned.get('external_secrets') else 1 if mode=='gitops' else 5
                    # GitOps also supports the separate read-only check mission, not run in its acceptance sequence.
                    expect(page.locator('#mission-progress')).to_have_text('1 of 2 experiments verified' if mode=='gitops' else f'{expected_count} of {expected_count} experiments verified')
                    screenshot(page,'workshop.png')
                    page.set_viewport_size({'width':390,'height':844})
                    page.locator('[data-page="overview"]').click()
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                    expect(page.locator('#connection')).to_have_text('LIVE',timeout=60000)
                    expect(page.locator('footer')).to_contain_text('Developed by Moshe Bogo')
                    expect(page.locator('.rail-credit')).to_be_visible()
                    expect(page.locator('.rail-credit')).to_have_text('Developed by Moshe Bogo')
                    expect(page.locator('.brand-name')).to_have_text('cloud-native-platform')
                    expect(page).to_have_title('cloud-native-platform')
                    page.locator('[data-page="workshop"]').click()
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                    page.locator('[data-page="overview"]').click()
                    screenshot(page,'mobile.png')
                    assert not errors,errors
                    assert not external,external
                    result['browser_version']=browser.version
                finally:browser.close()
        except Exception as exc:
            # Kept in the local ignored evidence directory. The CI release
            # artifact allowlist does not include failure reports.
            failure=console.operations()
            report={'source_commit':result['source_commit'],'mode':mode,
                    'operation':failure['current'],'logs':failure['logs']}
            path=evidence/'failure.json'
            path.write_text(json.dumps(report,indent=2)+'\n')
            print('FAILED: browser-driven review: '+type(exc).__name__,flush=True)
            print('Operation: '+json.dumps(failure['current']),flush=True)
            for line in failure['logs'][-80:]:
                print(line,flush=True)
            print('Local failure diagnostics: '+str(path),flush=True)
            raise
        finally:
            server.shutdown();thread.join(10);console.close()
    lab.scope()
    (evidence/'console-acceptance.json').write_text(json.dumps(result,indent=2)+'\n')
    if mode=='helm':print('PASS: complete Helm lab acceptance through authenticated live operator console',flush=True)
    else:print('PASS: exact GitOps drift reconciliation through authenticated live operator console',flush=True)

if __name__=='__main__':main()
