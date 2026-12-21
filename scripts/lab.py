#!/usr/bin/env python3
"""Local-only operator for the isolated Dispatch Kubernetes engineering lab."""
import argparse
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from tools import BIN, K3D, KUBERNETES, HELM, ROOT, download, machine

LAB=ROOT/'.lab'; STATE=LAB/'state.json'; KUBE=LAB/'kubeconfig'; NS='cloud-native'; CHART=ROOT/'charts/platform'
REPO='https://github.com/Mishkaaass/cloud-native-platform.git'
ARGO_COMMIT='803c55c4f03d8800ec228b9c24dd302c23df2ec1'
ARGO_BLOB='18d2e2724a62ad94d864266c862875ffd05a4e30'
K3S='rancher/k3s:'+KUBERNETES+'-k3s1'
SUDO=False

class LabError(RuntimeError): pass

def run(args,*,capture=False,stdin=None,check=True,timeout=300,quiet=False):
    args=[str(a) for a in args]
    if not quiet: print('+ '+' '.join(args),flush=True)
    p=subprocess.run(args,cwd=ROOT,text=True,input=stdin,stdout=subprocess.PIPE if capture else None,stderr=subprocess.PIPE if capture else None,timeout=timeout,check=False)
    if p.returncode and check:
        # Input, which may hold a Kubernetes Secret, is never printed.
        raise LabError(f'{args[0]} returned {p.returncode}'+(f': {p.stderr[-1200:].strip()}' if capture and stdin is None else ''))
    return p

def tool(name):
    p=BIN/name
    if not p.is_file():raise LabError('Run python3 scripts/tools.py first')
    return str(p)

def hostcmd(name,*args,**kw):
    path=shutil.which(name) if name=='docker' else tool(name)
    if not path:raise LabError(f'{name} missing')
    return run((['sudo',path] if SUDO else [path])+list(args),**kw)

def state():
    s=json.loads(STATE.read_text())
    if not re.fullmatch(r'cnlab-[0-9a-f]{12}',s.get('cluster','')) or not re.fullmatch(r'[0-9a-f]{64}',s.get('source','')) or not re.fullmatch(r'cloud-native-platform-[0-9a-f]{8}',s.get('repository','')) or s.get('mode') not in ('helm','gitops'):
        raise LabError('Invalid local ownership state')
    if bool(s.get('sudo'))!=SUDO:raise LabError('Use the same --linux-sudo option as up')
    return s

def save(s):
    tmp=STATE.with_suffix('.new');tmp.write_text(json.dumps(s,indent=2)+'\n');tmp.chmod(0o600);os.replace(tmp,STATE)

def kub(*args,s=None,namespace=NS,**kw):
    s=s or state();return run([tool('kubectl'),'--kubeconfig',KUBE,'--context','k3d-'+s['cluster'],'-n',namespace,*args],**kw)

def helm(*args,**kw):
    s=state();return run([tool('helm'),'--kubeconfig',KUBE,'--kube-context','k3d-'+s['cluster'],'-n',NS,*args],**kw)

def obj(*args,s=None,namespace=NS):
    return json.loads(kub(*args,'-o','json',s=s,namespace=namespace,capture=True,quiet=True).stdout)

def scope(require_source=True):
    s=state()
    if not s.get('uid') or not KUBE.is_file():raise LabError('Cluster ownership not established; refuse to mutate/delete')
    config=obj('config','view','--minify',s=s)
    clusters=config.get('clusters',[])
    if len(clusters)!=1 or not re.fullmatch(r'https://(?:127\.0\.0\.1|localhost):[0-9]+',clusters[0]['cluster']['server']):raise LabError('Non-loopback Kubernetes endpoint refused')
    if obj('get','namespace','kube-system',s=s)['metadata']['uid']!=s['uid']:raise LabError('Cluster identity mismatch')
    if obj('get','configmap','lab-owner',s=s)['data']['cluster']!=s['cluster']:raise LabError('Namespace ownership mismatch')
    if require_source and s['source']!=digest_source():raise LabError('Workload source changed; use a fresh review checkout')
    return s

def wait(desc,fn,seconds=180,interval=3):
    deadline=time.monotonic()+seconds;last=None
    while time.monotonic()<deadline:
        try:
            v=fn()
            if v:return v
        except (LabError,KeyError,ValueError,subprocess.TimeoutExpired) as e:last=str(e)
        time.sleep(interval)
    raise LabError(f'Timed out: {desc}'+(f' ({last})' if last else ''))

def digest_source():
    h=hashlib.sha256()
    for p in [ROOT/'Dockerfile',ROOT/'go.mod',*sorted((ROOT/'cmd').rglob('*'))]:
        if p.is_file():h.update(str(p.relative_to(ROOT)).encode()+b'\0'+p.read_bytes()+b'\0')
    return h.hexdigest()

def image(s,version):return s['repository']+':'+version+'-'+s['source'][:16]

def values(s,version='v1',canary=False,autoscale=True):
    return {'image':{'repository':s['repository'],'pullPolicy':'Never'},'stable':{'tag':version+'-'+s['source'][:16],'replicas':2},'canary':{'enabled':canary,'tag':'v2-'+s['source'][:16],'replicas':1},'inventory':{'tag':'v1-'+s['source'][:16]},'hpa':{'enabled':autoscale}}

def docker_endpoint():
    machine()
    if os.environ.get('DOCKER_HOST') or os.environ.get('DOCKER_CONTEXT'):raise LabError('Unset DOCKER_HOST and DOCKER_CONTEXT; remote engines are refused')
    context=hostcmd('docker','context','show',capture=True,quiet=True).stdout.strip()
    endpoint=json.loads(hostcmd('docker','context','inspect',context,capture=True,quiet=True).stdout)[0]['Endpoints']['docker']['Host']
    if not endpoint.startswith('unix:///'):raise LabError('Only a local Unix Docker socket is supported (WSL2 on Windows)')
    return endpoint

def local_docker():
    docker_endpoint()
    hostcmd('docker','info','--format','{{.OSType}} {{.Architecture}} {{.MemTotal}}')

def doctor():
    local_docker();hostcmd('k3d','version');run([tool('kubectl'),'version','--client']);run([tool('helm'),'version','--short']);print('PASS: local toolchain reachable')

def apply(data,s=None,namespace=NS,secret=False):
    return kub('apply','-f','-',s=s,namespace=namespace,stdin=json.dumps(data),quiet=secret,capture=secret)

def namespace(name,restricted=False):
    labels={'pod-security.kubernetes.io/enforce':'restricted','pod-security.kubernetes.io/audit':'restricted','pod-security.kubernetes.io/warn':'restricted'} if restricted else {}
    return {'apiVersion':'v1','kind':'Namespace','metadata':{'name':name,'labels':labels}}

def upgrade(s,version='v1',canary=False,autoscale=True,timeout='180s',check=True):
    if s['mode']!='helm':raise LabError('Helm cannot mutate a GitOps-owned workload')
    v=LAB/'values.json';v.write_text(json.dumps(values(s,version,canary,autoscale),indent=2))
    return helm('upgrade','--install','platform',CHART,'-f',v,'--atomic','--wait','--timeout',timeout,check=check,timeout=600)

def argo_diagnostics(s):
    # Query only the owned namespace's workload status/events. Do not fetch
    # Secrets, configuration contents, controller logs or credentials.
    owned=scope()
    if owned['cluster']!=s['cluster'] or owned['uid']!=s['uid'] or owned['mode']!='gitops':
        raise LabError('Argo diagnostic ownership mismatch')
    for args in [('get','pods,deploy,statefulset','-o','wide'),
                 ('get','events','--sort-by=.lastTimestamp')]:
        try:kub(*args,s=owned,namespace='argocd',check=False,timeout=30)
        except (LabError,OSError,subprocess.SubprocessError) as exc:
            print('Argo diagnostic unavailable: '+type(exc).__name__,flush=True)

def wait_argo_ready(s):
    for resource in ('deployment/argocd-server','deployment/argocd-repo-server',
                     'deployment/argocd-redis','statefulset/argocd-application-controller'):
        try:kub('rollout','status',resource,'--timeout=300s',s=s,namespace='argocd',timeout=330)
        except (LabError,OSError,subprocess.SubprocessError):
            print('Argo readiness failed for '+resource+'; collecting owned namespace diagnostics',flush=True)
            try:argo_diagnostics(s)
            except (LabError,OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
                print('Argo diagnostic unavailable: '+type(exc).__name__,flush=True)
            raise

def argo_install(s):
    # Commit and Git blob identity, not a mutable branch or curl|sh.
    data=download(f'https://raw.githubusercontent.com/argoproj/argo-cd/{ARGO_COMMIT}/manifests/install.yaml',5*1024*1024)
    gitblob=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    if gitblob!=ARGO_BLOB:raise LabError('Argo CD upstream manifest integrity mismatch')
    manifest=LAB/'argocd-install.yaml';manifest.write_bytes(data)
    apply(namespace('argocd'),s=s)
    kub('apply','--server-side','-f',manifest,s=s,namespace='argocd',timeout=300)
    wait_argo_ready(s)
    project={'apiVersion':'argoproj.io/v1alpha1','kind':'AppProject','metadata':{'name':'dispatch','namespace':'argocd'},'spec':{'sourceRepos':[REPO],'destinations':[{'server':'https://kubernetes.default.svc','namespace':NS}],'clusterResourceWhitelist':[],'namespaceResourceWhitelist':[{'group':g,'kind':k} for g,k in [('apps','Deployment'),('','Service'),('','ServiceAccount'),('autoscaling','HorizontalPodAutoscaler'),('networking.k8s.io','NetworkPolicy')]]}}
    app={'apiVersion':'argoproj.io/v1alpha1','kind':'Application','metadata':{'name':'platform','namespace':'argocd'},'spec':{'project':'dispatch','source':{'repoURL':REPO,'targetRevision':s['revision'],'path':'charts/platform','helm':{'releaseName':'platform','valuesObject':values(s)}},'destination':{'server':'https://kubernetes.default.svc','namespace':NS},'ignoreDifferences':[{'group':'apps','kind':'Deployment','name':'gateway-stable','jsonPointers':['/spec/replicas']}],'syncPolicy':{'automated':{'prune':True,'selfHeal':True,'allowEmpty':False},'syncOptions':['RespectIgnoreDifferences=true'],'retry':{'limit':3,'backoff':{'duration':'5s','factor':2,'maxDuration':'30s'}}}}}
    apply(project,s=s,namespace='argocd');apply(app,s=s,namespace='argocd')
    (LAB/'application.json').write_text(json.dumps(app,indent=2)+'\n')
    def synced():
        status=obj('get','application','platform',s=s,namespace='argocd').get('status',{})
        return status.get('sync',{}).get('status')=='Synced' and status['sync'].get('revision')==s['revision'] and status.get('health',{}).get('status')=='Healthy'
    wait('Argo CD synced exact public commit and Healthy',synced,600,5);print('PASS: Argo CD reconciled exact Git revision')

def up(args):
    doctor()
    if args.external_secrets and (args.mode!='helm' or not shutil.which('openssl') or os.getuid()==0):
        raise LabError('--external-secrets requires a fresh Helm lab, OpenSSL and a non-root user')
    if args.scan and SUDO:raise LabError('--scan is supported with non-sudo Docker')
    if STATE.exists() or KUBE.exists():raise LabError('Existing lab state; use status or down --yes. No automatic replacement.')
    LAB.mkdir(mode=0o700,parents=True,exist_ok=True)
    s={'cluster':'cnlab-'+secrets.token_hex(6),'source':digest_source(),'sudo':SUDO,'mode':args.mode,'repository':'cloud-native-platform-'+secrets.token_hex(4),'external_secrets':args.external_secrets}
    if args.mode=='gitops':
        if run(['git','status','--porcelain'],capture=True).stdout.strip():raise LabError('GitOps requires a clean Git checkout')
        revision=run(['git','rev-parse','HEAD'],capture=True).stdout.strip()
        if not re.fullmatch(r'[0-9a-f]{40}',revision):raise LabError('Invalid Git revision')
        remote=run(['git','ls-remote',REPO,'refs/heads/main'],capture=True,timeout=60).stdout.split()
        if not remote or remote[0]!=revision:raise LabError('GitOps requires the published public main revision')
        s['revision']=revision
    save(s)
    # Images are content-tagged and additionally scoped to this disposable cluster.
    for version in ('v1','v2','broken'):
        tag=image(s,version)
        hostcmd('docker','build','--build-arg','RELEASE='+version,'-t',tag,'.',timeout=1200)
        if args.scan:
            # Run scanner against an actual image archive; works without granting it Docker socket access.
            archive=LAB/(version+'.tar');hostcmd('docker','save','-o',archive,tag,timeout=180)
            run(['trivy','image','--input',archive,'--scanners','vuln','--severity','CRITICAL','--exit-code','1'],timeout=300)
            run(['trivy','image','--input',archive,'--scanners','vuln','--severity','HIGH','--ignore-unfixed','--exit-code','1'],timeout=300)
            archive.unlink()
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    hostcmd('k3d','cluster','create',s['cluster'],'--image',K3S,'--servers','1','--agents','1','--api-port',f'127.0.0.1:{port}','--kubeconfig-update-default=false','--kubeconfig-switch-context=false','--k3s-arg','--disable=traefik,servicelb@server:*','--k3s-arg','--secrets-encryption@server:*','--wait','--timeout','180s',timeout=300)
    config=hostcmd('k3d','kubeconfig','get',s['cluster'],capture=True,quiet=True).stdout
    fd=os.open(KUBE,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as out:out.write(config)
    # Scope is checked even before the first Kubernetes mutation.
    cv=obj('config','view','--minify',s=s)
    if len(cv.get('clusters',[]))!=1 or cv['clusters'][0]['cluster']['server']!=f'https://127.0.0.1:{port}':raise LabError('Unexpected kubeconfig endpoint')
    s['uid']=obj('get','namespace','kube-system',s=s)['metadata']['uid'];save(s)
    apply(namespace(NS,True),s=s)
    apply({'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'lab-owner','namespace':NS},'data':{'cluster':s['cluster']}},s=s)
    scope()
    for system_deployment in ('coredns','metrics-server'):
        try:
            wait('system deployment '+system_deployment,lambda:obj('get','deployment',system_deployment,s=s,namespace='kube-system'),90,2)
            kub('rollout','status','deployment/'+system_deployment,'--timeout=180s',s=s,namespace='kube-system',timeout=200)
        except LabError:
            kub('get','pods','-o','wide',s=s,namespace='kube-system',check=False)
            kub('get','events','--sort-by=.lastTimestamp',s=s,namespace='kube-system',check=False)
            raise LabError('Cluster system dependency unavailable. Check image availability and approved network access; no host settings changed.')
    if s['external_secrets']:
        import external_secrets
        external_secrets.bootstrap(s,args.scan)
    else:
        # Core/GitOps only; external mode never falls back to an internal source.
        kub('create','-f','-',s=s,stdin=json.dumps({'apiVersion':'v1','kind':'Secret','metadata':{'name':'inventory-credentials','namespace':NS},'type':'Opaque','stringData':{'token':secrets.token_urlsafe(48)}}),capture=True,quiet=True)
    hostcmd('k3d','image','import','--cluster',s['cluster'],*[image(s,v) for v in ('v1','v2','broken')],timeout=300)
    if args.mode=='helm':upgrade(s)
    else:argo_install(s)
    wait('at least two ready stable Pods',lambda:ready('gateway-stable')>=2,240)
    wait_endpoints('inventory',exact=1);wait_endpoints('gateway',minimum=2)
    job(s,['await-http','http://gateway:8080/api/catalog'],90)
    kub('get','pods,svc,hpa,networkpolicy','-o','wide');print('\nPASS: local cluster deployed. Run check, then open. AWS was not contacted.')

def ready(name):return obj('get','deployment',name).get('status',{}).get('readyReplicas',0)

def service_endpoints(service,minimum=1,exact=None):
    """Require all ready Service endpoints to match the currently ready selected Pods."""
    spec=obj('get','service',service)['spec']
    selector=spec.get('selector',{})
    if not selector:return False
    labels=','.join(f'{key}={value}' for key,value in sorted(selector.items()))
    pods=obj('get','pods','-l',labels)['items']
    expected={p['metadata']['uid'] for p in pods if not p['metadata'].get('deletionTimestamp') and p.get('status',{}).get('phase')=='Running' and any(c.get('type')=='Ready' and c.get('status')=='True' for c in (p.get('status',{}).get('conditions') or []))}
    slices=obj('get','endpointslices','-l','kubernetes.io/service-name='+service)['items']
    actual=set()
    for sl in slices:
        for e in (sl.get('endpoints') or []):
            conditions=e.get('conditions',{})
            if conditions.get('ready') is not True or conditions.get('terminating') is True:continue
            ref=e.get('targetRef',{})
            if ref.get('kind')!='Pod' or not ref.get('uid') or not any(x.get('name')=='http' and x.get('port')==8080 and x.get('protocol','TCP')=='TCP' for x in (sl.get('ports') or [])):
                return False
            actual.add(ref['uid'])
    return len(expected)>=minimum and (exact is None or len(expected)==exact) and actual==expected

def wait_endpoints(service,minimum=1,exact=None):
    wait(f'{service} EndpointSlices match ready selected Pods',lambda:service_endpoints(service,minimum,exact),120,2)

def job(s,command,timeout=100,background=False,node=None):
    name='drill-'+secrets.token_hex(5)
    data={'apiVersion':'batch/v1','kind':'Job','metadata':{'name':name,'namespace':NS,'labels':{'app.kubernetes.io/name':'dispatch-drill'}},'spec':{'backoffLimit':0,'activeDeadlineSeconds':timeout,'ttlSecondsAfterFinished':600,'template':{'metadata':{'labels':{'role':'probe','app.kubernetes.io/name':'dispatch-drill'}},'spec':{'serviceAccountName':'lab-probe','automountServiceAccountToken':False,'restartPolicy':'Never','securityContext':{'runAsNonRoot':True,'runAsUser':10001,'runAsGroup':10001,'seccompProfile':{'type':'RuntimeDefault'}},'containers':[{'name':'probe','image':image(s,'v1'),'imagePullPolicy':'Never','args':command,'securityContext':{'allowPrivilegeEscalation':False,'readOnlyRootFilesystem':True,'capabilities':{'drop':['ALL']}},'resources':{'requests':{'cpu':'100m','memory':'24Mi'},'limits':{'cpu':'500m','memory':'64Mi'}}}]}}}}
    if node is not None:
        if not re.fullmatch(r'k3d-'+re.escape(s['cluster'])+r'-(?:server|agent)-[0-9]+',node):raise LabError('Probe node is outside the owned cluster')
        hostname=obj('get','node',node,s=s)['metadata']['labels']['kubernetes.io/hostname']
        if hostname!=node:raise LabError('Unexpected node hostname label')
        data['spec']['template']['spec']['nodeSelector']={'kubernetes.io/hostname':hostname}
    apply(data,s=s)
    return name if background else finish_job(name,timeout)

def finish_job(name,timeout):
    def result():
        status=obj('get','job',name).get('status',{});return 'failed' if status.get('failed',0)>0 else 'done' if status.get('succeeded',0)>0 else None
    result=wait(name,result,timeout+30,2)
    logs=kub('logs','job/'+name,capture=True,quiet=True).stdout.strip();print(logs,flush=True)
    if result!='done':raise LabError(f'Job {name} failed')
    return logs

def sample(s,count=40):
    wait_endpoints('gateway',minimum=2)
    return json.loads(job(s,['sample','http://gateway:8080/api/status',str(count)],120))

def pod_ready(p):
    return not p['metadata'].get('deletionTimestamp') and p.get('status',{}).get('phase')=='Running' and any(c.get('type')=='Ready' and c.get('status')=='True' for c in (p.get('status',{}).get('conditions') or []))

def inventory_identity():
    if not service_endpoints('inventory',exact=1):raise LabError('Inventory endpoints not converged')
    svc=obj('get','service','inventory')
    pods=[p for p in obj('get','pods','-l','app.kubernetes.io/name=dispatch,role=inventory')['items'] if pod_ready(p)]
    if len(pods)!=1:raise LabError('Expected one ready inventory Pod')
    pod=pods[0]
    service_ip=svc['spec']['clusterIP'];pod_ip=pod['status']['podIP']
    if ipaddress.ip_address(service_ip) not in ipaddress.ip_network('10.43.0.0/16') or ipaddress.ip_address(pod_ip) not in ipaddress.ip_network('10.42.0.0/16'):
        raise LabError('Inventory addresses outside the local K3s lab CIDRs')
    return (svc['metadata']['uid'],pod['metadata']['uid'],service_ip,pod_ip)

def verify_isolation(s):
    # Use an existing real gateway Pod as the authorized network control.
    # No labels, credentials, permissions, Services or NetworkPolicies are modified.
    identity=inventory_identity()
    service_ip,pod_ip=identity[2:]
    gateways={}
    for p in obj('get','pods','-l','app.kubernetes.io/name=dispatch,role=gateway,track=stable')['items']:
        if pod_ready(p):gateways.setdefault(p['spec']['nodeName'],p['metadata']['name'])
    if not gateways:raise LabError('No ready gateway control')
    for node,gateway in sorted(gateways.items()):
        if inventory_identity()!=identity:raise LabError('Inventory changed before isolation test')
        print('Testing authorized and restricted paths on node:',node,flush=True)
        kub('exec',gateway,'--','/platform','network-control',service_ip,pod_ip,timeout=90)
        job(s,['network-check',service_ip,pod_ip],150,node=node)
        kub('exec',gateway,'--','/platform','network-control',service_ip,pod_ip,timeout=90)
        if inventory_identity()!=identity:raise LabError('Inventory changed during isolation test')
        print('PASS: same-node control before/after confirms live inventory and denied probe TCP',flush=True)

def check():
    s=scope();wait('stable deployment',lambda:ready('gateway-stable')>=2,180)
    wait_endpoints('inventory',exact=1);wait_endpoints('gateway',minimum=2)
    verify_isolation(s)
    report=sample(s);print('PASS: authenticated catalog via gateway, direct inventory network access blocked, live Pod identities:',report)

def recovery():
    s=scope();check();pods=obj('get','pods','-l','role=gateway,track=stable')['items'];victim=next(p for p in pods if p.get('status',{}).get('phase')=='Running');uid=victim['metadata']['uid']
    kub('delete','pod',victim['metadata']['name'],'--wait=false')
    wait('replacement ready with new UID',lambda:ready('gateway-stable')>=2 and uid not in [x['metadata']['uid'] for x in obj('get','pods','-l','role=gateway,track=stable')['items']],180)
    wait_endpoints('gateway',minimum=2)
    job(s,['await-http','http://gateway:8080/api/catalog'],90);print('PASS: Deployment replaced the deleted Pod and gateway recovered')

def scale():
    s=scope()
    if not obj('get','hpa','gateway-stable'):raise LabError('HPA required')
    wait('HPA CPU metrics',lambda:any(m.get('resource',{}).get('current',{}).get('averageUtilization') is not None for m in obj('get','hpa','gateway-stable').get('status',{}).get('currentMetrics',[])),180,5)
    wait('HPA baseline at two ready replicas',lambda:ready('gateway-stable')==2 and obj('get','hpa','gateway-stable').get('status',{}).get('desiredReplicas')==2,180,5)
    name=job(s,['load','http://gateway-stable:8080/api/work','180','12'],220,True)
    try:
        wait('real CPU-driven HPA scale-out',lambda:obj('get','hpa','gateway-stable').get('status',{}).get('desiredReplicas',0)>=3 and ready('gateway-stable')>=3,160,5)
        kub('get','hpa,pods');print('PASS: HPA increased desired and ready replicas from 2 under actual HTTP load')
        output=finish_job(name,220)
        if not re.search(r'completed=[1-9][0-9]*',output):raise LabError('No completed load requests')
    finally:
        # Stop only the job created by this drill, never an arbitrary workload.
        scope();kub('delete','job',name,'--ignore-not-found','--wait=true')
    wait('HPA scales back to two after load ends',lambda:ready('gateway-stable')==2 and obj('get','hpa','gateway-stable').get('status',{}).get('desiredReplicas')==2,240,5);print('PASS: automatic scale-in')

def canary():
    s=scope()
    if s['mode']!='helm':raise LabError('Use a separate Helm lab for manual release drills')
    try:
        upgrade(s,'v1',True,False)
        wait('two stable and one candidate ready',lambda:ready('gateway-stable')==2 and ready('gateway-canary')==1,150)
        wait_endpoints('gateway',minimum=3,exact=3)
        report=sample(s,90)
        if set(report['releases'])!={'v1','v2'}:raise LabError('Both actual versions must receive Service traffic')
        print('PASS: measured approximate canary distribution (not fixed weights)',report)
        upgrade(s,'v2',False,False)
        kub('rollout','status','deployment/gateway-stable','--timeout=120s',timeout=150)
        wait('all stable replicas v2',lambda:ready('gateway-stable')==2,120)
        wait_endpoints('gateway',minimum=2,exact=2)
        if set(sample(s)['releases'])!={'v2'}:raise LabError('Promotion not complete')
        print('PASS: promoted real v2 pricing release')
    finally:scope();upgrade(s)
    wait('restored stable',lambda:ready('gateway-stable')>=2,180);print('PASS: restored v1 and HPA')

def rollback():
    s=scope()
    if s['mode']!='helm':raise LabError('Use a separate Helm lab for manual release drills')
    upgrade(s,'v1',False,False)
    try:
        before=sample(s)
        if set(before['releases'])!={'v1'}:raise LabError('Expected known v1 baseline')
        # Inspect a real unready replacement while Helm waits; do not treat arbitrary failures as rollback evidence.
        v=LAB/'values.json';v.write_text(json.dumps(values(s,'broken',False,False),indent=2))
        command=[tool('helm'),'--kubeconfig',str(KUBE),'--kube-context','k3d-'+s['cluster'],'-n',NS,'upgrade','platform',str(CHART),'-f',str(v),'--atomic','--wait','--timeout','100s']
        p=subprocess.Popen(command,cwd=ROOT)
        try:
            def unready():
                pods=obj('get','pods','-l','role=gateway,track=stable')['items']
                for pod in pods:
                    if pod['spec']['containers'][0]['image']!=image(s,'broken'):continue
                    name=pod['metadata']['name']
                    events=obj('get','events','--field-selector','involvedObject.name='+name)['items']
                    if any(e.get('reason')=='Unhealthy' and '503' in e.get('message','') for e in events):return name
                return None
            bad=wait('actual HTTP 503 readiness probe on bad release',unready,75,2)
            print('PASS: observed failing readiness of',bad)
            if set(sample(s,30)['releases'])!={'v1'}:raise LabError('Bad release received traffic')
            rc=p.wait(timeout=240)
            if rc==0:raise LabError('Broken readiness release was incorrectly accepted')
        finally:
            if p.poll() is None:p.wait(timeout=240)

        history=json.loads(helm('history','platform','-o','json',capture=True).stdout)
        if not any(x.get('status')=='failed' for x in history) or history[-1].get('status')!='deployed':raise LabError('Expected failed revision and successful Helm rollback')
        wait('healthy restored replica count',lambda:ready('gateway-stable')==2,180)
        if set(sample(s,60)['releases'])!={'v1'}:raise LabError('Traffic did not return to v1')
        job(s,['await-http','http://gateway:8080/api/catalog'],90);print('PASS: real readiness failure, Helm atomic rollback and restored traffic')
    finally:scope();upgrade(s)

def gitops_drill():
    s=scope()
    if s['mode']!='gitops':raise LabError('Use up --mode gitops on a clean published checkout')
    check()
    patched=json.loads(kub('patch','service','gateway','--type=merge','-p',json.dumps({'spec':{'selector':{'role':'deliberate-drift'}}}),'-o','json',capture=True).stdout)
    if patched['spec']['selector'].get('role')!='deliberate-drift':raise LabError('Drift was not accepted by API')
    wait('Argo restores Service selector',lambda:obj('get','service','gateway')['spec']['selector'].get('role')=='gateway',180,2)
    check();print('PASS: Argo CD self-healed real live-state drift')

def status():
    s=scope();kub('get','nodes','-o','wide');kub('get','pods,svc,hpa,networkpolicy,endpointslices','-o','wide');kub('get','pods','-o','wide',namespace='kube-system');kub('get','events','--sort-by=.lastTimestamp');kub('logs','-l','app.kubernetes.io/name=dispatch','--prefix=true','--tail=20',check=False);print('Mode:',s['mode'])

def down(yes):
    if not yes:raise LabError('down deletes only this isolated lab; add --yes to authorize')
    s=scope(require_source=False);local_docker()
    if s.get('external_secrets'):
        import external_secrets
        external_secrets.remove(s)
    hostcmd('k3d','cluster','delete',s['cluster'],timeout=300)
    # Keep evidence and host images. Remove only the now-invalid generated credentials/state.
    KUBE.unlink();STATE.unlink();print('Deleted owned cluster; host images and unrelated Docker resources retained')

def main():
    global SUDO
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--linux-sudo',action='store_true',help='sudo only Docker and k3d; same option for every lab command');sub=p.add_subparsers(dest='action',required=True)
    sub.add_parser('doctor');u=sub.add_parser('up');u.add_argument('--mode',choices=['helm','gitops'],default='helm');u.add_argument('--scan',action='store_true');u.add_argument('--external-secrets',action='store_true',help='new Helm lab with external OpenBao and ESO')
    for a in ('check','status','recovery','scale','canary','rollback','gitops-drill','acceptance','secret-verify','secret-rotate','secret-reconcile'):sub.add_parser(a)
    browser=sub.add_parser('open');browser.add_argument('--port',type=int,default=0,help='0 selects a free loopback port; see forwarding output')
    d=sub.add_parser('down');d.add_argument('--yes',action='store_true');args=p.parse_args();SUDO=args.linux_sudo
    if SUDO and sys.platform!='linux':raise LabError('--linux-sudo is Linux only')
    if args.action=='doctor':doctor()
    elif args.action=='up':up(args)
    elif args.action=='down':down(args.yes)
    elif args.action=='open':
        if not 0<=args.port<=65535:raise LabError('Port must be 0-65535')
        scope();print('Use the loopback URL in the forwarding output (Ctrl+C stops only the tunnel)',flush=True);kub('port-forward','--address','127.0.0.1','svc/gateway',f'{args.port if args.port else ""}:8080',timeout=None)
    elif args.action.startswith('secret-'):
        import external_secrets
        {'secret-verify':external_secrets.verify,'secret-rotate':external_secrets.rotate,'secret-reconcile':external_secrets.reconcile}[args.action]()
    elif args.action=='acceptance':
        check();recovery();scale();canary();rollback();check()
        if scope().get('external_secrets'):
            import external_secrets
            external_secrets.verify();external_secrets.rotate()
        print('PASS: complete Helm lab acceptance')
    else: {'check':check,'status':status,'recovery':recovery,'scale':scale,'canary':canary,'rollback':rollback,'gitops-drill':gitops_drill}[args.action]()

if __name__=='__main__':
    sys.modules['lab']=sys.modules[__name__]
    try:main()
    except (LabError,OSError,ValueError,KeyError,subprocess.TimeoutExpired) as e: print(f'ERROR: {e}',file=sys.stderr);sys.exit(1)
