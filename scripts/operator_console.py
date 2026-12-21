#!/usr/bin/env python3
"""Local operator console. Uses only the existing owned lab and fixed drills."""
import argparse
import fcntl
import hmac
import json
import os
import re
import secrets
import shlex
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import lab

ASSETS=lab.ROOT/'console'
DRILLS={
    'check':('Verify network & identity',('helm','gitops')),
    'recovery':('Replace one gateway Pod',('helm',)),
    'scale':('Generate bounded CPU load',('helm',)),
    'canary':('Sample and promote v2',('helm',)),
    'rollback':('Test broken release & rollback',('helm',)),
    'gitops-drill':('Repair GitOps selector drift',('gitops',)),
    'secret-verify':('Prove external secret identity and RBAC',('helm',)),
    'secret-rotate':('Rotate external inventory credential',('helm',)),
    'secret-reconcile':('Resume current external credential',('helm',)),
}
STATIC={'/':('index.html','text/html; charset=utf-8'),
        '/app.js':('app.js','text/javascript; charset=utf-8'),
        '/style.css':('style.css','text/css; charset=utf-8')}
CSP="default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"

def utc():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def resource_json(*args,namespace=lab.NS):
    return json.loads(lab.kub(*args,'-o','json',namespace=namespace,capture=True,quiet=True,timeout=20).stdout)

def status_summary(resources,nodes,events,mode,revision,history,argo):
    """Project only explicit non-secret fields. Never serialize raw API objects."""
    items=resources.get('items',[])
    def kind(k):return [x for x in items if x.get('kind')==k]
    pods=[]
    for p in kind('Pod'):
        m=p['metadata'];labels=m.get('labels',{});s=p.get('status',{})
        if labels.get('app.kubernetes.io/name')!='dispatch':continue
        containers=s.get('containerStatuses') or []
        pods.append({'name':m['name'],'uid':m['uid'],'role':labels.get('role'),'track':labels.get('track'),
                     'node':p['spec'].get('nodeName'),'ip':s.get('podIP'),'phase':s.get('phase','Unknown'),
                     'ready':lab.pod_ready(p),'restarts':sum(x.get('restartCount',0) for x in containers),
                     'image':p['spec']['containers'][0].get('image',''),'created':m.get('creationTimestamp')})
    deploy=[]
    refs=set()
    for d in kind('Deployment'):
        m=d['metadata'];s=d.get('status',{});spec=d['spec']
        if m.get('labels',{}).get('app.kubernetes.io/name')!='dispatch':continue
        deploy.append({'name':m['name'],'desired':spec.get('replicas',1),'ready':s.get('readyReplicas',0),
                       'available':s.get('availableReplicas',0),'updated':s.get('updatedReplicas',0)})
        for container in spec['template']['spec'].get('containers',[]):
            for env in container.get('env',[]):
                ref=env.get('valueFrom',{}).get('secretKeyRef')
                if ref:refs.add((m['name'],env['name'],ref['name'],ref['key']))
    endpoints={}
    for sl in kind('EndpointSlice'):
        service=sl['metadata'].get('labels',{}).get('kubernetes.io/service-name')
        if service:
            endpoints.setdefault(service,set()).update(e.get('targetRef',{}).get('name','') for e in (sl.get('endpoints') or []) if e.get('conditions',{}).get('ready') is True and e.get('conditions',{}).get('terminating') is not True)
    services=[{'name':s['metadata']['name'],'ip':s['spec'].get('clusterIP'),'type':s['spec'].get('type'),
               'selector':s['spec'].get('selector',{}),'endpoints':sorted(endpoints.get(s['metadata']['name'],set())-{''})}
              for s in kind('Service')]
    autoscaler=next((x for x in kind('HorizontalPodAutoscaler') if x['metadata']['name']=='gateway-stable'),None)
    hpa=None
    if autoscaler:
        spec=autoscaler['spec'];st=autoscaler.get('status',{})
        cpu=next((m.get('resource',{}).get('current',{}).get('averageUtilization') for m in (st.get('currentMetrics') or []) if m.get('resource',{}).get('name')=='cpu'),None)
        target=next((m.get('resource',{}).get('target',{}).get('averageUtilization') for m in (spec.get('metrics') or []) if m.get('resource',{}).get('name')=='cpu'),None)
        hpa={'cpu':cpu,'target':target,'min':spec.get('minReplicas'),'max':spec.get('maxReplicas'),
             'desired':st.get('desiredReplicas'),'current':st.get('currentReplicas'),
             'conditions':[{'type':x.get('type'),'status':x.get('status'),'reason':x.get('reason')} for x in (st.get('conditions') or [])]}
    policies=[{'name':p['metadata']['name'],'selector':p['spec'].get('podSelector',{}).get('matchLabels',{}),
               'types':p['spec'].get('policyTypes',[]),'ingress':len(p['spec'].get('ingress') or []),
               'egress':len(p['spec'].get('egress') or [])} for p in kind('NetworkPolicy')]
    node_rows=[{'name':n['metadata']['name'],'ready':any(c.get('type')=='Ready' and c.get('status')=='True' for c in (n.get('status',{}).get('conditions') or [])),
                'version':n.get('status',{}).get('nodeInfo',{}).get('kubeletVersion'),
                'cpu':n.get('status',{}).get('allocatable',{}).get('cpu'),
                'memory':n.get('status',{}).get('allocatable',{}).get('memory')} for n in nodes.get('items',[])]
    event_rows=[]
    for e in events.get('items',[]):
        involved=e.get('involvedObject',{})
        name=involved.get('name','')
        if not name.startswith(('gateway','inventory','drill-','platform')):continue
        event_rows.append({'time':e.get('lastTimestamp') or e.get('eventTime') or e['metadata'].get('creationTimestamp',''),
                           'type':e.get('type'),'reason':e.get('reason'),'object':name,
                           'message':str(e.get('message',''))[:500]})
    return {'observed_at':utc(),'mode':mode,'revision':revision,'nodes':sorted(node_rows,key=lambda x:x['name']),
            'pods':sorted(pods,key=lambda x:x['name']),'deployments':sorted(deploy,key=lambda x:x['name']),
            'services':sorted(services,key=lambda x:x['name']),'hpa':hpa,'policies':sorted(policies,key=lambda x:x['name']),
            'secret_refs':[dict(zip(('workload','variable','name','key'),x)) for x in sorted(refs)],
            'events':sorted(event_rows,key=lambda x:x['time'],reverse=True)[:35],
            'helm':history,'argo':argo}

def extract_evidence(line):
    """Use only actual structured probe output, not a predicted distribution."""
    m=re.fullmatch(r'completed=(\d+) failed=(\d+)',line.strip())
    if m:return 'load',{'completed':int(m.group(1)),'failed':int(m.group(2))}
    if not line.startswith('{'):return None
    try:
        data=json.loads(line)
        if 'secret_rotation' in data:
            q=data['secret_rotation']
            keys={'from_version','to_version','new_http','old_http','audit_reads'}
            if isinstance(q,dict) and set(q)==keys and all(type(q[k]) is int for k in keys) and q['from_version']>=1 and q['to_version']==q['from_version']+1 and q['new_http']==200 and q['old_http']==401 and q['audit_reads']>0:
                return 'secret_rotation',q
            return None
        releases=data['releases'];pods=data['pods'];n=data['requests']
        if type(n) is not int or not 1<=n<=200 or not isinstance(releases,dict) or not isinstance(pods,dict):
            return None
        if not releases or set(releases)-{'v1','v2','broken'} or not pods:return None
        if any(type(v) is not int or v<=0 for v in [*releases.values(),*pods.values()]):return None
        if sum(releases.values())!=n or sum(pods.values())!=n:return None
        return 'samples',{'requests':n,'releases':releases,'pods':pods}
    except (ValueError,KeyError,TypeError):return None

def require_operation_passed(data, ident, action):
    """Require the exact submitted operation and its real terminal result."""
    current=data.get('current') or {}
    if current.get('id')!=ident or current.get('action')!=action:
        raise LabErrorForReview('Operation identity mismatch: '+action)
    if current.get('status')!='passed' or current.get('exit_code')!=0:
        raise LabErrorForReview(f"{action} ended with status={current.get('status')} exit_code={current.get('exit_code')}")
    return data


class LabErrorForReview(RuntimeError):
    """A failed browser-driven review; never a successful acceptance."""

class Console:
    def __init__(self):
        self.owned=lab.scope()
        self.token=secrets.token_urlsafe(32)
        self.guard=threading.Lock()
        self.snapshot_guard=threading.Lock()
        self.cached=None
        self.cached_at=0
        self.operation=None
        self.worker=None
        self.logs=deque(maxlen=250)
        self.results=[]
        self.evidence={}
        self.closing=False

    def scope(self):
        s=lab.scope()
        if any(s.get(k)!=self.owned.get(k) for k in ('cluster','uid','source','mode','sudo','external_secrets')):
            raise lab.LabError('Console ownership changed; restart console')
        return s

    def snapshot(self):
        with self.snapshot_guard:
            if self.cached is not None and time.monotonic()-self.cached_at<2:
                return self.cached
            s=self.scope()
            resources=resource_json('get','deployments,pods,services,hpa,networkpolicy,endpointslices')
            nodes=resource_json('get','nodes')
            events=resource_json('get','events')
            history=None;argo=None
            if s['mode']=='helm':
                raw=json.loads(lab.helm('history','platform','-o','json',capture=True,quiet=True,timeout=20).stdout)
                history=[{k:x.get(k) for k in ('revision','updated','status','chart','description')} for x in raw[-12:]]
            else:
                a=resource_json('get','application','platform',namespace='argocd')
                st=a.get('status',{})
                argo={'sync':st.get('sync',{}).get('status'),'health':st.get('health',{}).get('status'),
                      'revision':st.get('sync',{}).get('revision'),'target':s.get('revision')}
            data=status_summary(resources,nodes,events,s['mode'],s.get('revision'),history,argo)
            data['cluster']=s['cluster']
            data['external_secrets']={'enabled':bool(s.get('external_secrets'))}
            if s.get('external_secrets'):
                external=resource_json('get','externalsecret','inventory-credentials')
                store=resource_json('get','secretstore','dispatch-bao')
                def ready(o):
                    return next((c.get('status') for c in (o.get('status',{}).get('conditions') or []) if c.get('type')=='Ready'),'Unknown')
                # No Secret objects or raw CRs enter the console snapshot.
                data['external_secrets'].update(store_ready=ready(store),sync_ready=ready(external),
                    refresh_time=external.get('status',{}).get('refreshTime'),provider='OpenBao / KV v2',
                    authentication='Bound service account JWT')
            self.cached=data;self.cached_at=time.monotonic()
            return data

    def allowed(self,action):
        return action in DRILLS and self.owned['mode'] in DRILLS[action][1] and (not action.startswith('secret-') or self.owned.get('external_secrets') is True)

    def operations(self):
        with self.guard:
            return {'current':dict(self.operation) if self.operation else None,
                    'logs':list(self.logs),'results':[dict(x) for x in self.results],'evidence':json.loads(json.dumps(self.evidence)),
                    'allowed':[k for k in DRILLS if self.allowed(k)]}

    def command_for(self,action):
        if not self.allowed(action):raise ValueError('Operation is not allowed in this ownership mode')
        return [sys.executable,str(lab.ROOT/'scripts/lab.py'),*(['--linux-sudo'] if self.owned['sudo'] else []),action]

    def start(self,action):
        if not self.allowed(action):
            raise ValueError('Operation is not allowed in this ownership mode')
        with self.guard:
            if self.closing or (self.operation and self.operation['status']=='running'):
                raise RuntimeError('An operation is already running or console is closing')
            self.scope()
            self.logs.clear()
            self.evidence={}
            command=self.command_for(action)
            self.operation={'id':secrets.token_hex(6),'action':action,'title':DRILLS[action][0],
                            'command':shlex.join(command),'status':'running','started':utc(),'finished':None,'exit_code':None}
            self.worker=threading.Thread(target=self.execute,args=(command,),name='owned-lab-drill')
            self.worker.start()
            return dict(self.operation)

    def execute(self,command):
        rc=1
        try:
            self.scope()
            env=dict(os.environ,PYTHONUNBUFFERED='1')
            # Fixed argv, inherited local user privileges, no shell or browser-supplied arguments.
            with subprocess.Popen(command,cwd=lab.ROOT,env=env,stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT,text=True,errors='replace',start_new_session=True) as proc:
                for line in proc.stdout:
                    with self.guard:
                        self.logs.append(line.rstrip()[:1800])
                        observed=extract_evidence(line)
                        if observed:
                            key,value=observed
                            if key=='samples':
                                self.evidence.setdefault('samples',[]).append(value)
                                self.evidence['samples']=self.evidence['samples'][-12:]
                            else:self.evidence[key]=value
                rc=proc.wait()
            if rc==0:self.scope()
        except Exception as e:
            rc=1
            with self.guard:self.logs.append('Operation blocked: '+str(e)[:1000])
        finally:
            with self.guard:
                self.operation.update(status='passed' if rc==0 else 'failed',finished=utc(),exit_code=rc)
                self.results.append(dict(self.operation))
                self.results=self.results[-30:]

    def close(self):
        with self.guard:self.closing=True;worker=self.worker
        if worker and worker.is_alive():
            print('Console closed to new requests. Finishing the existing guarded drill before exit.',flush=True)
            worker.join()

class Handler(BaseHTTPRequestHandler):
    server_version='DispatchConsole/1'
    sys_version=''
    def setup(self):
        self.request.settimeout(15)
        super().setup()
    def log_message(self,*args):pass
    def send(self,status,payload,content='application/json; charset=utf-8'):
        if isinstance(payload,dict):payload=json.dumps(payload,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',content)
        self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',CSP)
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.end_headers()
        try:self.wfile.write(payload)
        except (BrokenPipeError,ConnectionResetError):pass
    def permitted(self,auth=True,mutation=False):
        if self.headers.get('Host')!=self.server.host or self.client_address[0]!='127.0.0.1':
            self.send(403,{'error':'Loopback host required'});return False
        if self.headers.get('Origin') not in (None,self.server.origin):
            self.send(403,{'error':'Foreign origin refused'});return False
        if mutation and (self.headers.get('Origin')!=self.server.origin or self.headers.get('Transfer-Encoding')):
            self.send(403,{'error':'Exact origin required'});return False
        if auth and not hmac.compare_digest(self.headers.get('X-Lab-Session','').encode(),self.server.console.token.encode()):
            self.send(403,{'error':'Local session required'});return False
        return True
    def do_GET(self):
        if self.path in STATIC:
            if not self.permitted(auth=False):return
            name,kind=STATIC[self.path]
            self.send(200,(ASSETS/name).read_bytes(),kind);return
        if not self.permitted():return
        try:
            if self.path=='/api/snapshot':self.send(200,self.server.console.snapshot())
            elif self.path=='/api/operations':self.send(200,self.server.console.operations())
            else:self.send(404,{'error':'Unknown route'})
        except (lab.LabError,ValueError,KeyError,OSError,subprocess.SubprocessError) as e:
            self.send(503,{'error':'Live cluster unavailable: '+str(e)[:350]})
    def do_POST(self):
        if not self.permitted(mutation=True):return
        if self.path!='/api/run':
            self.send(404,{'error':'Unknown route'});return
        try:
            size=int(self.headers.get('Content-Length','0'))
            if self.headers.get_content_type()!='application/json' or not 1<=size<=256:
                self.send(400,{'error':'Expected bounded JSON request'});return
            body=json.loads(self.rfile.read(size))
            if not isinstance(body,dict) or set(body)!={'action'} or not isinstance(body['action'],str):
                self.send(400,{'error':'Expected one fixed operation name'});return
            self.send(202,self.server.console.start(body['action']))
        except ValueError as e:self.send(400,{'error':str(e)})
        except (RuntimeError,OSError,subprocess.SubprocessError) as e:self.send(409,{'error':str(e)[:350]})

def make_server(console,port=0):
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.console=console
    server.host='127.0.0.1:'+str(server.server_port)
    server.origin='http://'+server.host
    return server

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--linux-sudo',action='store_true')
    p.add_argument('--port',type=int,default=0,help='0 selects a free loopback port')
    a=p.parse_args()
    if not 0<=a.port<=65535:p.error('port must be 0-65535')
    if a.linux_sudo and sys.platform!='linux':p.error('--linux-sudo is Linux only')
    lab.SUDO=a.linux_sudo;os.umask(0o077)
    console=Console()
    # One console per checkout, released automatically on process exit.
    with (lab.LAB/'console.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise lab.LabError('A console already owns this checkout')
        with make_server(console,a.port) as server:
            print('Open the private local console (keep this terminal open):',flush=True)
            print(server.origin+'/#'+console.token,flush=True)
            print('Use the console or CLI, not both for mutating drills.',flush=True)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
            finally:console.close()

if __name__=='__main__':
    try:main()
    except (lab.LabError,OSError,ValueError,subprocess.SubprocessError) as e:
        print('CONSOLE BLOCKED:',e,file=sys.stderr);sys.exit(1)
