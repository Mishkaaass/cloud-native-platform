'use strict';
const $=id=>document.getElementById(id);
const session=location.hash.slice(1);
const headings={overview:'Platform overview',workloads:'Workload inventory',network:'Network & secrets',vault:'External secrets',delivery:'Release & GitOps',workshop:'Operator workshop',cloud:'Cloud foundation'};
const missions=[['check','Prove network isolation','Predict which paths will reach inventory and why HTTP 401 differs from a TCP denial.'],['secret-verify','Prove external secret identity','Observe scoped JWT, RBAC, bootstrap encryption and audit.'],['secret-rotate','Rotate the inventory credential','Predict why ESO sync is not enough for environment variables; prove rejection of the old token.'],['recovery','Recover a workload','Predict how a Deployment reacts when one Pod is deleted.'],['scale','Scale under CPU load','Predict desired replicas when utilization exceeds the HPA target.'],['canary','Promote a real release','Predict the approximate distribution from two stable and one candidate endpoint.'],['rollback','Recover a failed release','Predict why a running but unready container must not receive Service traffic.'],['gitops-drill','Repair configuration drift','Predict how Argo CD reconciles a changed Service selector.']];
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
function actions(){
 const allowed=new Set(ops?.allowed||[]);
 for(const b of document.querySelectorAll('[data-run]')){b.disabled=!snapshot||failed||busy||ops?.current?.status==='running'||!allowed.has(b.dataset.run)}
}
function renderMissions(){
 const list=clear('missions');
 missions.forEach(([action,title,desc],i)=>{
  const d=node('div',undefined,'mission'),body=node('div'),button=node('button','Run experiment','primary');
  button.dataset.run=action;const result=[...(ops?.results||[])].reverse().find(x=>x.action===action);
  body.append(node('h4',title),node('p',desc),node('small',result?'Last result: '+result.status.toUpperCase():'Not run in this session',result?.status==='passed'?'good':result?.status==='failed'?'bad':''));
  d.append(node('div',String(i+1).padStart(2,'0'),'mission-num'),body,button);list.append(d);
 });actions();
}
function renderSnapshot(s){
 snapshot=s;failed=false;set('mode',s.mode.toUpperCase()+' MODE');set('connection','LIVE');$('connection').className='chip live';alert('');
 set('cluster',s.cluster);set('observed','Observed '+new Date(s.observed_at).toLocaleTimeString());
 const gateway=s.pods.filter(p=>p.role==='gateway'),inventory=s.pods.filter(p=>p.role==='inventory');
 set('k-nodes',s.nodes.filter(n=>n.ready).length+' / '+s.nodes.length);
 set('k-pods',gateway.filter(p=>p.ready).length+' / '+gateway.length);
 set('k-cpu',s.hpa?.cpu==null?'Unavailable':s.hpa.cpu+'%');set('k-target',s.hpa?'Target '+(s.hpa.target??'—')+'% of CPU request':'HPA not present');
 set('k-inventory',inventory.some(p=>p.ready)?'Ready':'Not ready');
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
 for(let i=0;i<=4;i++){const v=max*i/4;ctx.strokeStyle='#243747';ctx.beginPath();ctx.moveTo(48,y(v));ctx.lineTo(w-15,y(v));ctx.stroke();ctx.fillStyle='#93a9bc';ctx.fillText(Math.round(v)+'%',42,y(v)+4)}
 function series(key,color){ctx.strokeStyle=color;ctx.lineWidth=3;ctx.beginPath();let open=false;history.forEach((s,i)=>{const v=s[key];if(v===null){open=false;return}if(open)ctx.lineTo(x(i),y(v));else ctx.moveTo(x(i),y(v));open=true});ctx.stroke();history.forEach((s,i)=>{if(s[key]===null)return;ctx.fillStyle=color;ctx.beginPath();ctx.arc(x(i),y(s[key]),2.5,0,Math.PI*2);ctx.fill()})}
 series('target','#ffc575');series('cpu','#5de3c0');if(!data.length){ctx.textAlign='center';ctx.fillStyle='#93a9bc';ctx.fillText('Waiting for real CPU metrics',w/2,h/2)}
}
function renderOperations(data){
 const prior=JSON.stringify([ops?.allowed,ops?.results,ops?.current?.status]);ops=data;const current=data.current;const rf=clear('rotation-facts'),rotation=data.evidence?.secret_rotation;if(rotation){fact(rf,'External version',rotation.from_version+' → '+rotation.to_version);fact(rf,'New / old credential','HTTP '+rotation.new_http+' / '+rotation.old_http);fact(rf,'New audited reads',rotation.audit_reads)}$('op-status').dataset.operationId=current?.id||'';$('jump-operation').hidden=!current;$('jump-operation').textContent=current?current.action.toUpperCase()+' · '+current.status.toUpperCase():'OPERATION';set('op-title',current?.title||'Operator session');set('op-status',current?.status.toUpperCase()||'IDLE');$('op-status').className='tag '+(current?.status==='passed'?'good':current?.status==='failed'?'bad':'');
 set('op-help',current?(current.started+' · '+(current.finished||'Running real commands; keep the console open')):'Select an experiment. Commands run on this owned local lab only.');
 const log=$('op-log'),atBottom=log.scrollHeight-log.scrollTop-log.clientHeight<35;log.textContent=data.logs.join('\n')||'No operation output yet.';if(atBottom)log.scrollTop=log.scrollHeight;
 const evidence=clear('op-evidence');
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
document.addEventListener('click',async e=>{
 const nav=e.target.closest('[data-page]');if(nav){switchPage(nav.dataset.page);return}
 const button=e.target.closest('[data-run]');if(!button||button.disabled)return;
 const action=button.dataset.run;
 if(!window.confirm('Run "'+action+'" against this owned local cluster? The operation makes the documented changes and may take several minutes.'))return;
 busy=true;actions();
 try{await api('/api/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action})});await refreshOps();$('operation-panel').scrollIntoView({block:'start',behavior:'smooth'})}catch(err){alert(err.message)}finally{busy=false;actions()}
});
$('jump-operation').addEventListener('click',()=>$('operation-panel').scrollIntoView({block:'start',behavior:'smooth'}));
renderMissions();if(!session){alert('Open the private session URL printed by the console launcher.');set('connection','NO SESSION')}else{refresh();refreshOps();setInterval(refresh,5000);setInterval(refreshOps,2000)}
