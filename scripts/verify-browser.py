#!/usr/bin/env python3
"""Real browser acceptance against the owned Helm cluster. No response mocking."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import lab
from playwright.sync_api import expect, sync_playwright


@contextmanager
def tunnel(state, service):
    if service not in ('gateway-stable', 'gateway-canary'):
        raise lab.LabError('Unexpected browser target')
    # Ask kubectl for an ephemeral port, avoiding a check/bind race.
    command = [lab.tool('kubectl'), '--kubeconfig', str(lab.KUBE), '--context',
               'k3d-'+state['cluster'], '-n', lab.NS, 'port-forward',
               '--address', '127.0.0.1', 'svc/'+service, ':8080']
    with tempfile.TemporaryDirectory(prefix='dispatch-tunnel-') as tmp:
        log = Path(tmp)/'tunnel.log'
        with log.open('wb') as stream:
            proc = subprocess.Popen(command, cwd=lab.ROOT, stdout=stream, stderr=subprocess.STDOUT)
            try:
                deadline = time.monotonic()+30
                while time.monotonic()<deadline:
                    if proc.poll() is not None:
                        raise lab.LabError('kubectl port-forward exited: '+log.read_text(errors='replace')[-800:])
                    match = re.search(r'Forwarding from 127\.0\.0\.1:([0-9]+) -> 8080', log.read_text(errors='replace'))
                    if match:
                        yield 'http://127.0.0.1:'+match.group(1)
                        return
                    time.sleep(.2)
                raise lab.LabError('Timed out starting loopback port-forward')
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)


def live_pods(state, track, version):
    pods = lab.obj('get','pods','-l','app.kubernetes.io/name=dispatch,role=gateway,track='+track)['items']
    names = {p['metadata']['name'] for p in pods if lab.pod_ready(p)
             and p['spec']['containers'][0]['image']==lab.image(state,version)}
    if not names:
        raise lab.LabError('No ready Pod of the expected source-derived release')
    return names


def review_page(browser, base, version, names, viewport, image):
    context = browser.new_context(viewport=viewport, locale='en-US', service_workers='block')
    try:
        page = context.new_page()
        errors, external = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda request: external.append(request.url)
                if request.url.startswith(('http://','https://')) and not request.url.startswith(base+'/') else None)
        response = page.goto(base+'/', wait_until='domcontentloaded', timeout=30000)
        assert response is not None and response.status==200, 'Expected real page from gateway'
        assert response.headers.get('cache-control')=='no-store'
        assert "frame-ancestors 'none'" in response.headers.get('content-security-policy','')
        expect(page.locator('#connection')).to_have_text('LIVE', timeout=20000)
        expect(page.locator('.product')).to_have_count(3)
        expect(page.locator('#release')).to_have_text(version)
        expect(page.locator('#quote')).to_be_enabled()
        page.get_by_role('button', name=re.compile('Wireless headphones')).click()
        quantity = page.locator('#qty')
        button = page.get_by_role('button', name='Get live quote', exact=True)

        def submit(value, status):
            quantity.fill(str(value))
            with page.expect_response(lambda r:r.url==base+'/api/quote' and r.request.method=='POST', timeout=20000) as received:
                button.click()
            actual = received.value
            assert actual.status==status, f'Expected HTTP {status}, got {actual.status}'
            assert actual.request.post_data_json=={'sku':'headphones','quantity':value}
            expect(button).to_be_enabled()
            return actual.json()

        def verify_quote():
            quote=submit(2,200)
            shipping=700 if version=='v1' else 0
            assert quote['sku']=='headphones' and quote['quantity']==2
            assert quote['release']==version and quote['pod'] in names
            assert quote['subtotal_cents']==15800 and quote['shipping_cents']==shipping
            assert quote['total_cents']==15800+shipping
            expect(page.locator('#subtotal')).to_have_text('$158.00')
            expect(page.locator('#shipping')).to_have_text('$7.00' if shipping else '$0.00')
            expect(page.locator('#total')).to_have_text('$165.00' if shipping else '$158.00')
            expect(page.locator('#pod')).to_have_text(quote['pod'])
            expect(page.locator('#release')).to_have_text(version)
            expect(page.locator('#message')).to_have_text('Real response received.')
            return quote

        verify_quote()
        invalid=submit(11,400)
        assert 'quantity must be 1-10' in invalid['error']
        expect(page.locator('#message')).to_contain_text('quantity must be 1-10')
        expect(page.locator('#total')).to_have_text('—')
        expect(page.locator('#subtotal')).to_have_text('—')
        expect(page.locator('#shipping')).to_have_text('—')
        quote=verify_quote()
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Horizontal overflow'
        assert not errors, 'JavaScript errors: '+repr(errors)
        assert not external, 'Unexpected external HTTP requests'
        page.screenshot(path=str(image), full_page=True, animations='disabled')
        print(f'PASS: {version} {viewport["width"]}px actual quote, rejected invalid request, recovered UI',flush=True)
        return {'viewport':viewport,'quote':quote,'invalid_http':400,'screenshot':image.name,
                'screenshot_sha256':hashlib.sha256(image.read_bytes()).hexdigest()}
    finally:
        context.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--linux-sudo',action='store_true')
    parser.add_argument('--system-chrome',action='store_true',help='Use installed Google Chrome instead of Playwright-managed Chromium')
    args=parser.parse_args()
    lab.SUDO=args.linux_sudo
    if lab.SUDO and sys.platform!='linux':
        raise lab.LabError('--linux-sudo is Linux only')
    state=lab.scope()
    if state['mode']!='helm':
        raise lab.LabError('Browser release review requires a separate Helm lab')
    # Store only synthetic screenshot/quote evidence. Never copy kubeconfig or Secret data.
    directory=lab.LAB/'browser-evidence'
    directory.mkdir(mode=0o700,exist_ok=True)
    evidence=Path(tempfile.mkdtemp(prefix='run-',dir=directory))
    result={'source_commit':lab.run(['git','rev-parse','HEAD'],capture=True,quiet=True).stdout.strip(),
            'source_digest':state['source'],'cases':[]}
    try:
        lab.upgrade(state,'v1',True,False)
        lab.wait_endpoints('gateway-stable',minimum=2,exact=2)
        lab.wait_endpoints('gateway-canary',exact=1)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,channel='chrome' if args.system_chrome else None)
            try:
                result['browser_version']=browser.version
                for track,version,viewports in [
                    ('stable','v1',[{'width':1440,'height':900}]),
                    ('canary','v2',[{'width':1440,'height':900},{'width':390,'height':844}])]:
                    names=live_pods(state,track,version)
                    with tunnel(state,'gateway-'+track) as base:
                        for viewport in viewports:
                            filename=f'{version}-{viewport["width"]}.png'
                            result['cases'].append(review_page(browser,base,version,names,viewport,evidence/filename))
            finally:
                browser.close()
    finally:
        lab.scope()
        lab.upgrade(state)
        lab.wait_endpoints('gateway',minimum=2)
        lab.job(state,['await-http','http://gateway:8080/api/catalog'],90)
    result['restored_baseline']=True
    (evidence/'browser-acceptance.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS: complete browser release acceptance; screenshots and evidence: '+str(evidence),flush=True)


if __name__=='__main__':
    os.umask(0o077)
    main()
