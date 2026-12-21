'use strict';
const $=id=>document.getElementById(id);
const session=location.hash.slice(1);
const headings={overview:'Overview',workloads:'Live workloads',network:'Network & identity',vault:'External secrets',delivery:'Release & GitOps',workshop:'Guided experiments',cloud:'Cloud design'};
const guides=[
  {
    "action": "check",
    "title": "Verify network isolation",
    "why": "Network access and application authorization are different controls.",
    "steps": [
      "Inspect the ready inventory Service and Pod endpoints.",
      "Send unauthenticated requests from an authorized gateway; expect HTTP 401.",
      "Run restricted probes and verify TCP access is denied while the catalog stays reachable."
    ],
    "expected": "The gateway still serves real catalog responses; direct restricted TCP connections fail on the tested nodes.",
    "impact": "Read-only observations plus short-lived local probe Jobs.",
    "lesson": "The network policy blocked the restricted path without breaking legitimate traffic."
  },
  {
    "action": "secret-verify",
    "title": "Verify external identity",
    "why": "A workload should not need broad rights or a long-lived vault token.",
    "steps": [
      "Check encryption-at-rest bootstrap evidence and the external store.",
      "Test scoped service-account JWT, RBAC, incorrect identities and forbidden access.",
      "Verify audited read and real catalog access."
    ],
    "expected": "Scoped access succeeds, unauthorized JWTs and reads/writes are rejected, and the audit evidence is present.",
    "impact": "Uses only the owned external-secret lab; no secret value is displayed.",
    "lesson": "The external identity boundary and audited least-privilege access were verified."
  },
  {
    "action": "secret-rotate",
    "title": "Rotate a live credential",
    "why": "A synchronized Secret is not enough when applications consume credentials through environment variables.",
    "steps": [
      "Update the external KV version using a compare-and-set write.",
      "Wait for ESO synchronization; restart inventory and stable gateways.",
      "Verify the new data plane; challenge every ready stable gateway with the new and old credential."
    ],
    "expected": "New credential: HTTP 200. Old credential: HTTP 401. External version advances once and audited reads increase.",
    "impact": "Brief service interruption is possible; finish canary first. If interrupted, use reconciliation, not another rotation.",
    "lesson": "The real external credential changed, the new value works, and the old one is rejected."
  },
  {
    "action": "recovery",
    "title": "Recover a workload",
    "why": "Deployments reconcile actual Pods to the desired replica count.",
    "steps": [
      "Record the owned gateway Pod identity.",
      "Delete one gateway Pod and wait for a replacement UID.",
      "Verify readiness, endpoints and successful Service traffic."
    ],
    "expected": "A new Pod UID appears and the application continues to serve requests.",
    "impact": "Deletes one owned disposable gateway Pod; the Deployment replaces it.",
    "lesson": "Kubernetes recovered the workload by creating a replacement Pod."
  },
  {
    "action": "scale",
    "title": "Scale under CPU load",
    "why": "Autoscaling responds to measured CPU utilization relative to resource requests.",
    "steps": [
      "Generate bounded HTTP work inside the cluster.",
      "Observe HPA metrics, desired replicas and real scale-out.",
      "Stop the load; wait for automatic scale-in."
    ],
    "expected": "More than two ready replicas during load; two ready replicas after scale-in. Actual request counts are recorded.",
    "impact": "Uses local CPU for several minutes; scale-in includes stabilization time.",
    "lesson": "Measured demand caused real scale-out and the autoscaler returned to baseline."
  },
  {
    "action": "canary",
    "title": "Measure and promote a release",
    "why": "A staged release reduces risk before promoting a new version.",
    "steps": [
      "Start two stable v1 Pods and one canary v2 Pod with HPA paused.",
      "Sample 90 actual Service requests and count releases.",
      "Promote v2, verify traffic, then restore v1 and HPA."
    ],
    "expected": "Both releases serve requests during canary; v2 serves the promotion sample; baseline is restored.",
    "impact": "Changes only the owned Helm release; the observed ratio is not a configured exact weight.",
    "lesson": "Real traffic reached both releases, promotion was verified, and the baseline was restored."
  },
  {
    "action": "rollback",
    "title": "Recover a failed release",
    "why": "A running container is not always ready to receive traffic.",
    "steps": [
      "Deploy the deliberately broken image.",
      "Observe HTTP 503 readiness and verify healthy v1 still serves traffic.",
      "Require the failed Helm revision and atomic rollback."
    ],
    "expected": "Unready Pods do not take over Service traffic; the restored stable release serves successfully.",
    "impact": "Intentional failed deployment in the disposable Helm lab.",
    "lesson": "The readiness gate protected healthy traffic and Helm recovered the release."
  },
  {
    "action": "gitops-drill",
    "title": "Repair configuration drift",
    "why": "GitOps controllers reconcile the running cluster to the declared Git revision.",
    "steps": [
      "Verify the exact published revision and healthy application.",
      "Temporarily change the owned Service selector.",
      "Watch Argo CD restore the selector and verify traffic."
    ],
    "expected": "The selector returns to the desired Git state and catalog traffic succeeds.",
    "impact": "Requires a separate GitOps-owned lab; not available in Helm mode.",
    "lesson": "Argo CD repaired real drift and restored a working Service."
  },
  {
    "action": "secret-reconcile",
    "title": "Resume an interrupted rotation",
    "why": "Recover to the current external credential instead of rotating again.",
    "steps": [
      "Read the current scoped external version.",
      "Wait for ESO; restart owned workloads and verify data-plane readiness.",
      "Verify current credential access and catalog traffic."
    ],
    "expected": "Current external credential returns HTTP 200 and normal catalog access succeeds.",
    "impact": "Recovery action only. Brief service interruption is possible.",
    "lesson": "The current external credential was reconciled successfully."
  }
];
const missions=guides.filter(g=>g.action!=='secret-reconcile');
const byAction=new Map(guides.map(g=>[g.action,g]));
let pendingAction=null,expanded=new Set(),initializedMissions=false;
let snapshot=null,ops=null,history=[],busy=false,failed=false,opPoll=false,livePoll=false;
function node(tag,text,klass){const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text??'—');if(klass)e.className=klass;return e}
function clear(id){const e=$(id);e.replaceChildren();return e}
function set(id,value){$(id).textContent=value??'—'}
function fact(parent,key,value){const e=node('div',undefined,'fact');e.append(node('span',key),node('strong',value));parent.append(e)}
function row(parent,values){const tr=node('tr');for(const v of values){const td=node('td');if(v instanceof Node)td.append(v);else td.textContent=v??'—';tr.append(td)}parent.append(tr)}
function alert(message){const e=$('banner');e.hidden=!message;e.textContent=message||''}
async function api(path,options={}){
 const r=await fetch(path,{cache:'no-store',...options,headers:{'X-Lab-Session':session,...options.headers}});
 const data=await r.json();if(!r.ok)throw new Error(data.error||'HTTP '+r.status);return data;
}
function switchPage(page){
 if(!headings[page])return;
 for(const v of document.querySelectorAll('[data-view]'))v.hidden=v.dataset.view!==page;
 for(const b of document.querySelectorAll('[data-page]')){const active=b.dataset.page===page;b.classList.toggle('active',active);b.setAttribute('aria-current',active?'page':'false')}
 set('page-title',headings[page]);window.scrollTo(0,0);if(page==='overview')draw();
}
function canRun(action){return Boolean(snapshot&&!failed&&!busy&&ops?.current?.status!=='running'&&ops?.allowed?.includes(action))}
function actions(){
 for(const b of document.querySelectorAll('[data-run]'))b.disabled=!canRun(b.dataset.run);
 $('confirm-run').disabled=!canRun(pendingAction);
}
function latestResult(action){return [...(ops?.results||[])].reverse().find(x=>x.action===action)}
function missionProgress(){
 const available=missions.filter(g=>ops?.allowed?.includes(g.action)),done=available.filter(g=>{const r=latestResult(g.action);return r?.status==='passed'&&r.exit_code===0});
 const next=available.find(g=>!done.includes(g));
 const progress=ops?done.length+' of '+available.length+' experiments verified':'Waiting for session';
 const detail=ops?(next?'Recommended next: '+next.title:'All available experiments verified in this session.'):'The recommended path adapts to your lab mode.';
 set('mission-progress',progress);set('overview-progress',progress);set('mission-next',detail);set('overview-next',detail);
 set('workshop-mode',snapshot?.mode==='gitops'?'GitOps lab':snapshot?.external_secrets?.enabled?'External-secret lab':'Core lab');
 return next;
}
function renderMissions(){
 const next=missionProgress();
 if(ops&&!initializedMissions){initializedMissions=true;if(next)expanded.add(next.action)}
 const list=clear('missions');
 missions.forEach((g,i)=>{
  const result=latestResult(g.action),allowed=ops?.allowed?.includes(g.action);
  const running=ops?.current?.action===g.action&&ops.current.status==='running';
  const d=node('details',undefined,'mission'+(!allowed?' unavailable':''));
  d.open=expanded.has(g.action);d.addEventListener('toggle',()=>{if(d.open)expanded.add(g.action);else expanded.delete(g.action)});
  const summary=node('summary'),body=node('div',undefined,'mission-heading'),status=node('span',running?'RUNNING':result?'Last result: '+result.status.toUpperCase():ops&&!allowed?'Not in this lab':'Not started','mission-status'+(running?' warn':result?.status==='passed'?' good':result?.status==='failed'?' bad':''));
  body.append(node('strong',g.title),node('small',g.why));summary.append(node('span',String(i+1).padStart(2,'0'),'mission-num'),body,status);d.append(summary);
  const content=node('div',undefined,'mission-content');content.append(node('h4','What will happen'));
  const steps=node('ol');g.steps.forEach(step=>steps.append(node('li',step)));content.append(steps);
  const expected=node('div',undefined,'expected-box');expected.append(node('strong','Expected result'),node('p',g.expected));content.append(expected,node('p',g.impact,'impact'));
  if(result?.status==='passed'&&result.exit_code===0)content.append(node('p',g.lesson,'lesson'));
  const button=node('button',running?'Experiment running':result?'Run again':'Run experiment','primary');button.dataset.run=g.action;content.append(button);d.append(content);list.append(d);
 });actions();
}
function openExperiment(action){
 const g=byAction.get(action);if(!g||!canRun(action))return;
 pendingAction=action;set('dialog-title',g.title);set('dialog-why',g.why);set('dialog-expected',g.expected);set('dialog-impact',g.impact);
 const steps=clear('dialog-steps');g.steps.forEach(step=>steps.append(node('li',step)));
 actions();$('experiment-dialog').showModal();
}
function renderSnapshot(s){
 snapshot=s;failed=false;set('mode',s.mode.toUpperCase()+' MODE');set('connection','LIVE');$('connection').className='chip live';alert('');
 set('cluster',s.cluster);set('observed','Observed '+new Date(s.observed_at).toLocaleTimeString());
 const gateway=s.pods.filter(p=>p.role==='gateway'),inventory=s.pods.filter(p=>p.role==='inventory');
 set('k-nodes',s.nodes.filter(n=>n.ready).length+' / '+s.nodes.length);
 set('k-pods',gateway.filter(p=>p.ready).length+' / '+gateway.length);
 set('k-cpu',s.hpa?.cpu==null?'Unavailable':s.hpa.cpu+'%');set('k-target',s.hpa?'Target '+(s.hpa.target??'—')+'% of CPU request':'HPA not present');
 set('k-inventory',inventory.some(p=>p.ready)?'Ready':'Not ready');missionProgress();
 for(const [id,name] of [['top-gateway','gateway'],['top-inventory','inventory']]){
  const svc=s.services.find(x=>x.name===name);set(id,svc?svc.endpoints.length+' ready endpoints · '+svc.ip:'Service absent');
 }
 const top=clear('top-pods');
 gateway.forEach(p=>{const d=node('div',undefined,'pod-node'+(p.ready?'':' unready'));d.append(node('span',String(p.track||'gateway').toUpperCase()),node('strong',p.name),node('small',p.ready?'Ready':'Not ready'),node('small',p.image.split(':').pop()));top.append(d)});
 if(!gateway.length)top.append(node('p','No observed gateway Pods.'));
 set('replicas',s.hpa?.desired??'—');set('hpa-status',s.hpa?'HPA PRESENT':'HPA ABSENT');
 const hd=clear('hpa-details');
 if(s.hpa){fact(hd,'Replica bounds',s.hpa.min+' – '+s.hpa.max);fact(hd,'Current / desired',(s.hpa.current??'—')+' / '+(s.hpa.desired??'—'));for(const c of s.hpa.conditions)fact(hd,c.type,c.status+' · '+c.reason)}
 else fact(hd,'Autoscaler','Not present in observed release');
 if(!history.length||history.at(-1).time!==s.observed_at){history.push({time:s.observed_at,cpu:s.hpa?.cpu??null,target:s.hpa?.target??null});history=history.slice(-60)}draw();
 const ev=clear('events');for(const e of s.events){const d=node('div',undefined,'event'),text=node('div');text.append(node('strong',e.reason+' · '+e.object,e.type==='Warning'?'warn':''),node('p',e.message));d.append(node('time',new Date(e.time).toLocaleTimeString()),text);ev.append(d)}if(!s.events.length)ev.append(node('p','No matching recent events.'));
 const n=clear('nodes');s.nodes.forEach(x=>row(n,[x.name,node('span',x.ready?'Ready':'Not ready',x.ready?'good':'bad'),x.version,x.cpu,x.memory]));
 const dep=clear('deployments');s.deployments.forEach(x=>row(dep,[x.name,x.desired,x.ready,x.available,x.updated]));
 const pp=clear('pods');gateway.concat(inventory).forEach(x=>{const label=node('div');label.append(node('strong',x.name),node('small',x.image.split(':').pop()),node('small','UID: '+x.uid));row(pp,[label,node('span',x.ready?'Ready':x.phase,x.ready?'good':'warn'),x.node,x.ip,x.restarts])});
 const sv=clear('services');s.services.forEach(x=>{const d=node('div');d.append(node('h4',x.name),node('p',x.type+' · '+x.ip),node('p',x.endpoints.length?'Ready: '+x.endpoints.join(', '):'No ready endpoints',x.endpoints.length?'good':'warn'));sv.append(d)});
 const pol=clear('policies');s.policies.forEach(x=>fact(pol,x.name,(Object.entries(x.selector).map(([k,v])=>k+'='+v).join(', ')||'all Pods')+' · '+x.types.join('/')+' · '+x.ingress+' ingress, '+x.egress+' egress rules'));
 const sec=clear('secrets');s.secret_refs.forEach(x=>fact(sec,x.workload+' / '+x.variable,x.name+' : '+x.key+' (reference only)'));
 const vault=s.external_secrets||{},vf=clear('vault-facts');
 set('vault-state',vault.enabled?'External source enabled · live ESO status':'Not enabled in this lab. Start a fresh Helm checkout with --external-secrets.');
 if(vault.enabled){fact(vf,'Provider',vault.provider);fact(vf,'Authentication',vault.authentication);fact(vf,'SecretStore Ready',vault.store_ready);fact(vf,'ExternalSecret Ready',vault.sync_ready);fact(vf,'Last sync',vault.refresh_time||'Unavailable')}
 const delivery=clear('delivery-state');if(s.mode==='helm'){set('delivery-title','Helm release history');(s.helm||[]).slice().reverse().forEach(x=>fact(delivery,'Revision '+x.revision+' · '+x.status,x.description));set('delivery-note','Helm owns this workload. GitOps is a separate cluster mode.')}
 else {set('delivery-title','Argo CD application status');for(const [k,v] of Object.entries(s.argo||{}))fact(delivery,k,v);set('delivery-note','Argo CD owns desired state; manual release drills are disabled.')}
 actions();
}
function draw(){
 const canvas=$('chart'),ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
 ctx.clearRect(0,0,w,h);const data=history.filter(x=>x.cpu!==null),max=Math.max(100,...data.map(x=>x.cpu),...history.map(x=>x.target||0))*1.12;
 const x=i=>48+i*(w-67)/Math.max(1,history.length-1),y=v=>h-28-v/max*(h-48);
 ctx.font='15px system-ui';ctx.textAlign='right';
 for(let i=0;i<=4;i++){const v=max*i/4;ctx.strokeStyle='#e0e7ee';ctx.beginPath();ctx.moveTo(48,y(v));ctx.lineTo(w-15,y(v));ctx.stroke();ctx.fillStyle='#64748b';ctx.fillText(Math.round(v)+'%',42,y(v)+4)}
 function series(key,color){ctx.strokeStyle=color;ctx.lineWidth=3;ctx.beginPath();let open=false;history.forEach((s,i)=>{const v=s[key];if(v===null){open=false;return}if(open)ctx.lineTo(x(i),y(v));else ctx.moveTo(x(i),y(v));open=true});ctx.stroke();history.forEach((s,i)=>{if(s[key]===null)return;ctx.fillStyle=color;ctx.beginPath();ctx.arc(x(i),y(s[key]),2.5,0,Math.PI*2);ctx.fill()})}
 series('target','#c47a19');series('cpu','#157d70');if(!data.length){ctx.textAlign='center';ctx.fillStyle='#64748b';ctx.fillText('Waiting for real CPU metrics',w/2,h/2)}
}
function renderOperations(data){
 const prior=JSON.stringify([ops?.allowed,ops?.results,ops?.current?.status]);ops=data;const current=data.current;const rf=clear('rotation-facts'),rotation=data.evidence?.secret_rotation;if(rotation){fact(rf,'External version',rotation.from_version+' → '+rotation.to_version);fact(rf,'New / old credential','HTTP '+rotation.new_http+' / '+rotation.old_http);fact(rf,'New audited reads',rotation.audit_reads)}$('op-status').dataset.operationId=current?.id||'';$('jump-operation').hidden=!current;$('jump-operation').textContent=current?current.action.toUpperCase()+' · '+current.status.toUpperCase():'OPERATION';set('op-title',current?.title||'Ready for an experiment');set('op-status',current?.status.toUpperCase()||'IDLE');$('op-status').className='tag '+(current?.status==='passed'?'good':current?.status==='failed'?'bad':'');
 set('op-help',current?(current.status==='running'?'Running on the owned cluster. Keep the console open.':'Completed '+(current.finished?new Date(current.finished).toLocaleTimeString():'')):'Choose a guided experiment. The real local process will appear here.');
 set('op-command',current?.command?'$ '+current.command:'No command started');
 const seconds=current?Math.max(0,Math.floor((Date.parse(current.finished||new Date().toISOString())-Date.parse(current.started))/1000)):null;
 set('op-elapsed',Number.isFinite(seconds)?Math.floor(seconds/60)+'m '+seconds%60+'s':'—');
 const verdict=$('op-verdict'),g=byAction.get(current?.action);
 verdict.className='verdict'+(current?.status==='passed'&&current.exit_code===0?' good':current?.status==='failed'?' bad':'');
 verdict.textContent=!current?'No result yet. Completion requires a successful real process exit.':current.status==='running'?'In progress — read the actual output. Success has not been established.':current.status==='passed'&&current.exit_code===0?'Verified (exit 0). '+(g?.lesson||'The real operation completed successfully.'):'Not verified (exit '+(current.exit_code??'unknown')+'). Inspect the output before retrying.';
 const log=$('op-log'),atBottom=log.scrollHeight-log.scrollTop-log.clientHeight<35;log.textContent=data.logs.join('\n')||'No operation output yet.';if(atBottom)log.scrollTop=log.scrollHeight;
 const evidence=clear('op-evidence');
 if(rotation){const d=node('div',undefined,'evidence-card');d.append(node('span','VERIFIED CREDENTIAL CHALLENGE'),node('strong','HTTP '+rotation.new_http+' / '+rotation.old_http),node('small','New / old credential · audited reads +'+rotation.audit_reads));evidence.append(d)}
 const load=data.evidence?.load;
 if(load){const d=node('div',undefined,'evidence-card');d.append(node('span','REAL HTTP LOAD'),node('strong',load.completed.toLocaleString()+' completed'),node('small',load.failed.toLocaleString()+' failed'));evidence.append(d)}
 for(const sample of (data.evidence?.samples||[]).slice(-3)){
  const d=node('div',undefined,'evidence-card'),bar=document.createElementNS('http://www.w3.org/2000/svg','svg');
  bar.setAttribute('viewBox','0 0 100 8');bar.setAttribute('class','sample-bar');bar.setAttribute('role','img');bar.setAttribute('aria-label',JSON.stringify(sample.releases));
  let offset=0;for(const [release,count] of Object.entries(sample.releases).sort()){
   const segment=document.createElementNS('http://www.w3.org/2000/svg','rect'),width=count/sample.requests*100;
   segment.setAttribute('x',String(offset));segment.setAttribute('y','0');segment.setAttribute('width',String(width));segment.setAttribute('height','8');segment.setAttribute('class','sample-'+release);bar.append(segment);offset+=width;
  }
  d.append(node('span','MEASURED SERVICE RESPONSES'),node('strong',sample.requests+' requests'),bar,node('small',Object.entries(sample.releases).map(([v,n])=>v+': '+(n/sample.requests*100).toFixed(1)+'%').join(' · ')));evidence.append(d);
 }
 if(prior!==JSON.stringify([ops?.allowed,ops?.results,ops?.current?.status]))renderMissions();actions();
}
async function refresh(){
 if(livePoll)return;livePoll=true;
 try{renderSnapshot(await api('/api/snapshot'))}catch(e){failed=true;set('connection','STALE / OFFLINE');$('connection').className='chip warn';alert(e.message+' · Last observed values are stale.');actions()}finally{livePoll=false}
}
async function refreshOps(){
 if(opPoll)return;opPoll=true;try{renderOperations(await api('/api/operations'))}catch(e){alert(e.message);actions()}finally{opPoll=false}
}
document.addEventListener('click',e=>{
 const nav=e.target.closest('[data-page],[data-go]');if(nav){switchPage(nav.dataset.page||nav.dataset.go);return}
 const button=e.target.closest('[data-run]');if(!button||button.disabled)return;
 openExperiment(button.dataset.run);
});
$('cancel-run').addEventListener('click',()=>$('experiment-dialog').close());
$('experiment-dialog').addEventListener('close',()=>{pendingAction=null;actions()});
$('confirm-run').addEventListener('click',async()=>{
 const action=pendingAction;if(!canRun(action))return;
 busy=true;actions();$('experiment-dialog').close();
 try{
  await api('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action})});
  await refreshOps();
  if(window.innerWidth<1240)$('operation-panel').scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});
 }catch(err){alert(err.message)}finally{busy=false;actions()}
});
$('jump-operation').addEventListener('click',()=>$('operation-panel').scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'}));
renderMissions();if(!session){alert('Open the private session URL printed by the console launcher.');set('connection','NO SESSION')}else{refresh();refreshOps();setInterval(refresh,5000);setInterval(refreshOps,2000)}
