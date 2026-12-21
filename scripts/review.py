#!/usr/bin/env python3
"""Run the independent reference-machine review. No AWS, GitHub writes or automatic cleanup."""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
LAB=ROOT/'.lab'
REMOTE='https://github.com/Mishkaaass/cloud-native-platform.git'

def run(*args,capture=False,timeout=None):
    print('+ '+' '.join(map(str,args)),flush=True)
    result=subprocess.run([str(x) for x in args],cwd=ROOT,check=True,text=True,
                          stdout=subprocess.PIPE if capture else None,timeout=timeout)
    return result.stdout.strip() if capture else None

def exact_public_main():
    if run('git','status','--porcelain',capture=True):
        raise RuntimeError('Use a clean checkout; tracked/untracked source changes are refused')
    sha=run('git','rev-parse','HEAD',capture=True)
    remote=run('git','ls-remote',REMOTE,'refs/heads/main',capture=True,timeout=60).split()
    if not re.fullmatch(r'[0-9a-f]{40}',sha) or remote!=[sha,'refs/heads/main']:
        raise RuntimeError('Checkout is not the exact current published main commit')
    return sha

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_browser(path,sha,digest):
    data=json.loads(path.read_text())
    if data.get('source_commit')!=sha or data.get('source_digest')!=digest or data.get('restored_baseline') is not True:
        raise RuntimeError('Browser evidence does not identify the reviewed source and restored lab')
    cases=data.get('cases',[])
    expected={('v1',1440,900),('v2',1440,900),('v2',390,844)}
    if len(cases)!=3:
        raise RuntimeError('Expected three actual browser cases')
    for case in cases:
        q=case['quote'];v=case['viewport'];key=(q['release'],v['width'],v['height'])
        if key not in expected:
            raise RuntimeError('Unexpected or duplicate browser case')
        expected.remove(key)
        shipping=700 if q['release']=='v1' else 0
        track='stable' if shipping else 'canary'
        name=f'{q["release"]}-{v["width"]}.png'
        if (q['sku']!='headphones' or q['quantity']!=2 or q['subtotal_cents']!=15800
                or q['shipping_cents']!=shipping or q['total_cents']!=15800+shipping
                or not q['pod'].startswith('gateway-'+track+'-') or case['invalid_http']!=400
                or case['screenshot']!=name or not (path.parent/name).is_file()
                or sha256(path.parent/name)!=case['screenshot_sha256']):
            raise RuntimeError('Browser evidence failed quote or screenshot integrity checks')
    if expected:
        raise RuntimeError('Missing browser cases')
    return data

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--linux-sudo',action='store_true',help='Use sudo only through the owned lab Docker/k3d commands')
    args=p.parse_args()
    os.umask(0o077)
    if platform.system()!='Linux' or platform.machine() not in ('x86_64','amd64') or platform.python_implementation()!='CPython' or sys.version_info[:2] not in ((3,13),(3,14)):
        raise RuntimeError('Release reference review requires Linux x86-64 and CPython 3.13/3.14; other platforms remain supported targets for the core lab')
    if LAB.exists() or LAB.is_symlink():
        raise RuntimeError('Use a fresh clone with no .lab directory. Existing labs are never overwritten.')
    for exe in ('git','docker','google-chrome','openssl'):
        if not shutil.which(exe):
            raise RuntimeError('Missing prerequisite: '+exe)
    sha=exact_public_main()
    py=sys.executable
    flag=['--linux-sudo'] if args.linux_sudo else []
    run('google-chrome','--version')
    if flag:run('sudo','-v')
    run(py,'scripts/tools.py')
    run(py,'-m','venv',LAB/'browser-venv')
    browser_py=LAB/'browser-venv/bin/python'
    run(browser_py,'-m','pip','install','--require-hashes','--only-binary=:all:','-r','requirements-browser.txt')
    run(browser_py,'-m','pip','check')
    run(py,'scripts/lab.py',*flag,'doctor')
    # The hosted workflow owns image vulnerability scanning; this independent
    # reference review exercises real deployment and runtime behavior locally.
    run(py,'scripts/lab.py',*flag,'up','--external-secrets')
    run(browser_py,'scripts/verify-browser.py',*flag,'--system-chrome')
    run(browser_py,'scripts/verify-console.py',*flag,'--system-chrome')
    state=json.loads((LAB/'state.json').read_text())
    evidence=list((LAB/'browser-evidence').glob('run-*/browser-acceptance.json'))
    if len(evidence)!=1:raise RuntimeError('Expected one browser evidence record from this fresh review')
    data=verify_browser(evidence[0],sha,state['source'])
    cps=list((LAB/'console-evidence').glob('run-*/console-acceptance.json'))
    if len(cps)!=1:raise RuntimeError('Expected one successful console receipt')
    cp=cps[0];console=json.loads(cp.read_text())
    expected=['secret-verify','secret-rotate','check','recovery','scale','canary','rollback','check']
    if console.get('source_commit')!=sha or console.get('source_digest')!=state['source'] or console.get('external_secrets') is not True or [o['action'] for o in console['operations']]!=expected or any(o['exit_code']!=0 for o in console['operations']):
        raise RuntimeError('External secret/operator acceptance incomplete')
    rotation=console['operations'][1]['evidence']['secret_rotation']
    if rotation['old_http']!=401 or rotation['new_http']!=200 or rotation['to_version']!=rotation['from_version']+1 or rotation['audit_reads']<1:
        raise RuntimeError('Rotation evidence invalid')
    wanted={'overview.png','network.png','external-secrets.png','secret-rotation.png','releases.png','scale-out.png','workshop.png','mobile.png'}
    if {p['name'] for p in console['screenshots']}!=wanted or len(console['screenshots'])!=len(wanted):raise RuntimeError('Missing or unexpected console capture')
    for p in console['screenshots']:
        if sha256(cp.parent/p['name'])!=p['sha256']:raise RuntimeError('Console screenshot hash mismatch')
    if exact_public_main()!=sha:raise RuntimeError('Public main changed during review')
    result={'source_commit':sha,'source_digest':state['source'],'platform':'linux-amd64',
            'python':platform.python_version(),'browser_version':data['browser_version'],
            'helm_acceptance':'passed','browser_acceptance':'passed','external_secrets_acceptance':'passed',
            'console_evidence':str(cp.relative_to(ROOT)),'console_evidence_sha256':sha256(cp),
            'browser_evidence':str(evidence[0].relative_to(ROOT)),
            'browser_evidence_sha256':sha256(evidence[0]),
            'aws_provisioned':False}
    with (LAB/'reference-review.json').open('x') as out:json.dump(result,out,indent=2);out.write('\n')
    print('PASS: exact-source independent reference review; .lab/reference-review.json')
    print('The owned lab is intentionally retained for exploration. No release has been published.')
    print('Open: python3 scripts/lab.py '+(' --linux-sudo' if flag else '')+' open')
    print('Cleanup only when finished: python3 scripts/lab.py '+(' --linux-sudo' if flag else '')+' down --yes')

if __name__=='__main__':
    try:main()
    except (RuntimeError,ValueError,KeyError,OSError,subprocess.SubprocessError) as exc:
        print('REVIEW BLOCKED:',exc,file=sys.stderr)
        sys.exit(1)
