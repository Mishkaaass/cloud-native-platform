"""External OpenBao + ESO for the owned local lab; no host DNS or AWS changes."""
import base64
import hmac
import ipaddress
import json
import os
import re
import secrets
import ssl
import tempfile
import urllib.error
import urllib.request

import lab
from pathlib import Path
from tools import checked, download

BAO = "ghcr.io/openbao/openbao@sha256:6e7c059d654591ae0bc342e9d86d7f8e8c63ecc3353d1b7ea9087da302969908"
ESO = "ghcr.io/external-secrets/external-secrets:v3.0.0"
CHART_URL = "https://github.com/external-secrets/external-secrets/releases/download/helm-chart-3.0.0/external-secrets-3.0.0.tgz"
CHART_SHA = "94fd12937d82a2c26b809b1bf4b1d1425f89ee10d9e9ff420d45891f3cbed56a"
ESO_NS, ESO_SA, READER = "external-secrets", "eso-sync", "bao-reader"
AUDIENCE, ROLE = "dispatch-bao", "dispatch-reader"
PATH, TARGET = "kv/data/dispatch/inventory", "inventory-credentials"
SERVICE = "bao.external-secrets.svc"
SYNC_POLICY = 'path "kv/data/dispatch/inventory" { capabilities = ["read"] }'
OP_POLICY = 'path "kv/data/dispatch/inventory" { capabilities = ["read", "create", "update"] }'
CONFIG = '''ui = false
disable_mlock = true
api_addr = "https://bao.external-secrets.svc:8200"
cluster_addr = "https://127.0.0.1:8201"
storage "raft" {
  path = "/data/raft"
  node_id = "dispatch-local"
}
listener "tcp" {
  address = "0.0.0.0:8200"
  cluster_address = "127.0.0.1:8201"
  tls_cert_file = "/config/server.crt"
  tls_key_file = "/config/server.key"
  tls_min_version = "tls12"
}
audit "file" "dispatch" {
  description = "Local lab HMAC audit"
  options {
    file_path = "/data/audit.jsonl"
    mode = "0600"
    log_raw = "false"
  }
}
'''

def directory(s):
    if not re.fullmatch(r"cnlab-[0-9a-f]{12}",s["cluster"]):
        raise lab.LabError("Invalid external store owner")
    return lab.LAB/"external-secrets"/s["cluster"]

def name(s):
    return s["cluster"]+"-bao"

def network(s):
    return "k3d-"+s["cluster"]

def private_write(path,value):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as out:
        out.write(value)

def der(tag,data):
    n=len(data)
    size=bytes([n]) if n<128 else bytes([0x80|((n.bit_length()+7)//8)])+n.to_bytes((n.bit_length()+7)//8,"big")
    return bytes([tag])+size+data

def rsa_pem(jwk):
    """Only public K3s RSA signing keys, encoded as SubjectPublicKeyInfo."""
    if jwk.get("kty")!="RSA" or jwk.get("alg","RS256")!="RS256":
        raise lab.LabError("Expected local RS256 public key")
    def integer(v):
        raw=base64.urlsafe_b64decode(v+"="*(-len(v)%4)).lstrip(b"\x00")
        if not raw:raise lab.LabError("Invalid RSA integer")
        return der(2,(b"\x00" if raw[0]&0x80 else b"")+raw)
    rsa=der(0x30,integer(jwk["n"])+integer(jwk["e"]))
    alg=bytes.fromhex("300d06092a864886f70d0101010500")
    enc=base64.b64encode(der(0x30,alg+der(3,b"\x00"+rsa))).decode()
    return "-----BEGIN PUBLIC KEY-----\n"+"\n".join(enc[i:i+64] for i in range(0,len(enc),64))+"\n-----END PUBLIC KEY-----\n"

def docker_json(*args):
    return json.loads(lab.hostcmd("docker",*args,capture=True,quiet=True,timeout=25).stdout)

def inspect(s):
    items=docker_json("container","inspect",name(s))
    if len(items)!=1 or items[0]["Name"]!="/"+name(s) or items[0]["Config"]["Labels"].get("io.dispatch.lab.uid")!=s["uid"]:
        raise lab.LabError("External store owner mismatch")
    return items[0]

def endpoint(s):
    d=inspect(s)
    nets=d["NetworkSettings"]["Networks"]
    binding=d["NetworkSettings"]["Ports"].get("8200/tcp") or []
    if not d["State"]["Running"] or set(nets)!={network(s)} or len(binding)!=1 or binding[0]["HostIp"]!="127.0.0.1":
        raise lab.LabError("External store is stopped or outside owned network")
    ip=str(ipaddress.IPv4Address(nets[network(s)]["IPAddress"]))
    port=int(binding[0]["HostPort"])
    if not 1<=port<=65535:raise lab.LabError("Invalid local port")
    return ip,port

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class Bao:
    def __init__(self,s,bootstrap=False):
        self.root=directory(s)
        if bootstrap:
            self.ip,self.port=endpoint(s)
            private_write(self.root/"endpoint.json",json.dumps({"uid":s["uid"],"ip":self.ip,"port":self.port}))
        else:
            # No privileged Docker call from a browser-triggered detached child.
            # The unique CA and owned EndpointSlice bind the private HTTPS API.
            ep=json.loads((self.root/"endpoint.json").read_text())
            if ep["uid"]!=s["uid"]:raise lab.LabError("External endpoint owner mismatch")
            self.ip=str(ipaddress.IPv4Address(ep["ip"]))
            self.port=int(ep["port"])
            sl=lab.obj("get","endpointslice","bao-external",s=s,namespace=ESO_NS)
            if not 1<=self.port<=65535 or [x["addresses"] for x in sl["endpoints"]]!=[[self.ip]]:
                raise lab.LabError("External endpoint changed; refuse credentials")
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=str(self.root/"config/ca.crt"))))
    def call(self,path,method="GET",payload=None,token=None,allowed=(200,204),*,timeout=10):
        if not re.fullmatch(r"[a-zA-Z0-9/_-]+",path):raise lab.LabError("Invalid API path")
        headers={"Content-Type":"application/json"}
        if token:headers["X-Vault-Token"]=token
        req=urllib.request.Request(f"https://127.0.0.1:{self.port}/v1/{path}",
            data=None if payload is None else json.dumps(payload).encode(),headers=headers,method=method)
        try:
            with self.opener.open(req,timeout=timeout) as response:
                status=response.status;body=response.read(1024*1024+1)
        except urllib.error.HTTPError as exc:
            status=exc.code;exc.close();body=b""
        except (urllib.error.URLError,TimeoutError,OSError) as exc:
            reason=exc.reason if isinstance(exc,urllib.error.URLError) else exc
            # Report the operation and exception class, never raw response, token or URL error detail.
            raise lab.LabError(f"External store {method} {path}: TLS/API unavailable ({type(reason).__name__})") from None
        if status not in allowed or len(body)>1024*1024:
            raise lab.LabError(f"External store {method} {path}: HTTP {status}")
        # Never expose raw responses or request bodies in error output.
        try:return status,json.loads(body) if body else {}
        except ValueError:raise lab.LabError("Invalid external store response") from None
    def get(self,path,token=None):return self.call(path,token=token)[1]
    def post(self,path,payload,token=None,*,timeout=10):return self.call(path,"POST",payload,token,timeout=timeout)[1]

def certificate(root):
    c=root/"config";c.mkdir(mode=0o700)
    private_write(c/"ca.cnf","[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=ca\n[dn]\nCN=Dispatch local CA\n[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\n")
    private_write(c/"leaf.cnf","[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN=bao.external-secrets.svc\n[leaf]\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:bao.external-secrets.svc,DNS:bao.external-secrets.svc.cluster.local,IP:127.0.0.1\n")
    def openssl(*args):lab.run(["openssl",*args],capture=True,quiet=True,timeout=45)
    openssl("req","-x509","-newkey","rsa:3072","-nodes","-sha256","-days","7","-config",c/"ca.cnf","-keyout",c/"ca.key","-out",c/"ca.crt")
    openssl("req","-new","-newkey","rsa:2048","-nodes","-config",c/"leaf.cnf","-keyout",c/"server.key","-out",c/"server.csr")
    openssl("x509","-req","-in",c/"server.csr","-CA",c/"ca.crt","-CAkey",c/"ca.key","-CAcreateserial","-days","7","-sha256","-extfile",c/"leaf.cnf","-extensions","leaf","-out",c/"server.crt")
    (c/"ca.key").unlink()
    private_write(c/"bao.hcl",CONFIG)

def public_registry(root,*args,**kw):
    """Use anonymous public GHCR access, on the already selected local engine.

    A new private config per operation avoids stale host auth and credential
    helpers. Buildx may write files as root, so retain this ignored lab-local
    directory rather than deleting files with elevated privileges.
    """
    endpoint=lab.docker_endpoint()
    config=tempfile.mkdtemp(prefix="public-registry-",dir=root)
    private_write(Path(config)/"config.json",json.dumps({"auths":{"ghcr.io":{}}}))
    return lab.hostcmd("docker","--config",config,"--host",endpoint,*args,**kw)

def image_ref(image,scan,root,label):
    if image not in (BAO,ESO):raise lab.LabError("Unreviewed public registry image")
    public_registry(root,"pull",image,timeout=600)
    d=docker_json("image","inspect",image)[0]
    repo=image.split("@")[0].rsplit(":",1)[0]
    matches=[x for x in d.get("RepoDigests",[]) if re.fullmatch(re.escape(repo)+r"@sha256:[0-9a-f]{64}",x)]
    if len(matches)!=1:raise lab.LabError("Unable to resolve reviewed upstream image digest")
    resolved=matches[0]
    if "@" in image and resolved!=image:raise lab.LabError("OpenBao image digest mismatch")
    if scan:scan_image(resolved,root,label)
    return resolved

def scan_image(image,root,label):
    """Scan the exact runtime image; failures never fall back to an unscanned image."""
    archive=root/(label+".tar")
    try:
        lab.hostcmd("docker","save","-o",archive,image,timeout=240)
        lab.run(["trivy","image","--input",archive,"--scanners","vuln","--severity","CRITICAL","--exit-code","1"],timeout=300)
        lab.run(["trivy","image","--input",archive,"--scanners","vuln","--severity","HIGH","--ignore-unfixed","--exit-code","1"],timeout=300)
    finally:archive.unlink(missing_ok=True)

def patched_bao_image(s,scan,root):
    """Patch the pinned upstream Alpine userland, not the OpenBao binary."""
    base=image_ref(BAO,False,root,"bao-base")
    recipe=lab.ROOT/"images/openbao/Dockerfile"
    dockerfile=recipe.read_text()
    if not dockerfile.startswith("FROM "+base+"\n"):
        raise lab.LabError("OpenBao patch recipe base does not match reviewed digest")
    if scan:
        lab.run(["trivy","config","--severity","HIGH,CRITICAL","--exit-code","1",recipe],timeout=300)
    tag=s["repository"]+":openbao-patched"
    # Text-only build context: no repository, .lab data, certificates or tokens.
    # Fresh signed Alpine packages; no cache reuse, no upstream fallback.
    public_registry(root,"build","--pull","--no-cache","-t",tag,"-",stdin=dockerfile,timeout=600)
    details=docker_json("image","inspect",tag)
    if len(details)!=1 or not re.fullmatch(r"sha256:[0-9a-f]{64}",details[0].get("Id","")):
        raise lab.LabError("Unable to identify patched OpenBao image")
    image=details[0]["Id"]
    if scan:scan_image(image,root,"bao-image")
    return image

def obj(kind,n,s,ns=lab.NS):return lab.obj("get",kind,n,s=s,namespace=ns)

def manifest(kind,api,n,ns,**fields):
    return {"apiVersion":api,"kind":kind,"metadata":{"name":n,"namespace":ns},**fields}

def condition(o):
    return next((c.get("status") for c in o.get("status",{}).get("conditions",[]) if c.get("type")=="Ready"),None)

def sync_value(s,expected):
    def matched():
        ext=obj("externalsecret",TARGET,s)
        if condition(ext)!="True":return False
        target=obj("secret",TARGET,s)
        if not any(o.get("uid")==ext["metadata"]["uid"] and o.get("kind")=="ExternalSecret" and o.get("controller") is True for o in target["metadata"].get("ownerReferences",[])):
            return False
        return hmac.compare_digest(base64.b64decode(target["data"]["token"],validate=True).decode(),expected)
    lab.wait("ESO Ready and owned target matches external version",matched,180,2)

def token_request(s,sa=READER,audience=AUDIENCE):
    value=lab.kub("create","token",sa,"--audience="+audience,"--duration=10m",s=s,capture=True,quiet=True).stdout.strip()
    if len(value)>16384 or value.count(".")!=2:raise lab.LabError("Unexpected TokenRequest result")
    return value

def jwt_login(bao,s,sa=READER,audience=AUDIENCE,allowed=(200,)):
    status,data=bao.call("auth/jwt/login","POST",{"role":ROLE,"jwt":token_request(s,sa,audience)},allowed=allowed)
    if status==200:
        a=data["auth"]
        if set(a["policies"])-{"default","dispatch-sync"} or "dispatch-sync" not in a["policies"] or not 0<a["lease_duration"]<=600:
            raise lab.LabError("Unexpected JWT policy or lease")
        return a["client_token"]

def initialize(bao):
    lab.wait("OpenBao HTTPS initialization",lambda:type(bao.get("sys/init").get("initialized")) is bool,90,2)
    if bao.get("sys/init")["initialized"] is not False:
        raise lab.LabError("Pre-existing external storage refused")
    # Raft initialization can commit before the HTTP response is delivered.
    # On slower machines it needs more than the normal 10-second API timeout.
    # Never retry this one-shot request or persist the bootstrap root token.
    print("Initializing OpenBao Raft (one request; extended 180s response timeout)",flush=True)
    try:
        init=bao.post("sys/init",{"secret_shares":1,"secret_threshold":1},timeout=180)
        key,admin=init["keys_base64"][0],init["root_token"]
        if not isinstance(key,str) or not key or not isinstance(admin,str) or not admin:
            raise ValueError("Incomplete init response")
    except (lab.LabError,KeyError,IndexError,TypeError,ValueError):
        status="unknown"
        try:
            initialized=bao.get("sys/init").get("initialized")
            if type(initialized) is bool:status=str(initialized).lower()
        except (lab.LabError,TypeError,ValueError,AttributeError):
            pass
        raise lab.LabError("OpenBao initialization response unavailable or incomplete; initialized="+status+
                           ". No retry: preserve the owned failed lab for diagnosis; a fresh owned lab is required if the response was lost.") from None
    # Persist the sole unseal share before attempting another mutation.
    private_write(bao.root/"unseal.key",key+"\n")
    bao.post("sys/unseal",{"key":key},timeout=180)
    lab.wait("OpenBao active and unsealed",lambda:bao.get("sys/health").get("sealed") is False,90,2)
    return admin

def configure(s,bao):
    admin=initialize(bao)
    lab.wait("declarative audit device active",lambda:"dispatch/" in bao.get("sys/audit",admin),60,2)
    bao.post("sys/mounts/kv",{"type":"kv","options":{"version":"2"}},admin)
    bao.post("sys/policies/acl/dispatch-sync",{"policy":SYNC_POLICY},admin)
    bao.post("sys/policies/acl/dispatch-operator",{"policy":OP_POLICY},admin)
    bao.post("sys/auth/jwt",{"type":"jwt"},admin)
    discovery=json.loads(lab.kub("get","--raw","/.well-known/openid-configuration",s=s,capture=True,quiet=True).stdout)
    keys=json.loads(lab.kub("get","--raw","/openid/v1/jwks",s=s,capture=True,quiet=True).stdout)["keys"]
    if not keys or not discovery.get("issuer","").startswith("https://"):raise lab.LabError("Expected local HTTPS issuer")
    bao.post("auth/jwt/config",{"bound_issuer":discovery["issuer"],"jwt_validation_pubkeys":[rsa_pem(k) for k in keys],"jwt_supported_algs":["RS256"]},admin)
    bao.post("auth/jwt/role/"+ROLE,{"role_type":"jwt","user_claim":"sub","bound_subject":"system:serviceaccount:"+lab.NS+":"+READER,"bound_audiences":[AUDIENCE],"token_policies":["dispatch-sync"],"token_ttl":"5m","token_max_ttl":"10m","token_explicit_max_ttl":"10m"},admin)
    first=secrets.token_urlsafe(48)
    bao.post(PATH,{"data":{"token":first}},admin)
    limited=bao.post("auth/token/create-orphan",{"policies":["dispatch-operator"],"ttl":"24h","explicit_max_ttl":"24h","renewable":False,"no_default_policy":True},admin)["auth"]
    if set(limited["policies"])!={"dispatch-operator"} or not 0<limited["lease_duration"]<=86400:raise lab.LabError("Unexpected operator token")
    private_write(bao.root/"operator.token",limited["client_token"]+"\n")
    bao.post("auth/token/revoke-self",{},admin)
    bao.call(PATH,token=admin,allowed=(403,))
    print("PASS: external OpenBao TLS, Raft, audit and revoked bootstrap root",flush=True)
    return first

def install_eso(s,bao,eso_image):
    ns=ESO_NS
    lab.apply(lab.namespace(ns,True),s=s)
    lab.apply(manifest("Service","v1","bao",ns,spec={"ports":[{"name":"https","port":8200,"targetPort":8200}]}),s=s,namespace=ns)
    lab.apply({"apiVersion":"discovery.k8s.io/v1","kind":"EndpointSlice","metadata":{"name":"bao-external","namespace":ns,"labels":{"kubernetes.io/service-name":"bao","endpointslice.kubernetes.io/managed-by":"dispatch.local"}},"addressType":"IPv4","ports":[{"name":"https","port":8200,"protocol":"TCP"}],"endpoints":[{"addresses":[bao.ip],"conditions":{"ready":True}}]},s=s,namespace=ns)
    chart=bao.root/"external-secrets.tgz"
    chart.write_bytes(checked(download(CHART_URL,2*1024*1024),CHART_SHA))
    tag="v3.0.0@"+eso_image.split("@",1)[1]
    image={"repository":"ghcr.io/external-secrets/external-secrets","tag":tag,"pullPolicy":"IfNotPresent"}
    resources={"requests":{"cpu":"50m","memory":"96Mi"},"limits":{"cpu":"500m","memory":"384Mi"}}
    values={"fullnameOverride":"eso","scopedNamespace":lab.NS,"scopedRBAC":True,
      "processClusterExternalSecret":False,"processClusterStore":False,"processClusterGenerator":False,"processClusterPushSecret":False,"processPushSecret":False,
      "crds":{"createClusterExternalSecret":False,"createClusterSecretStore":False,"createClusterGenerator":False,"createClusterPushSecret":False,"createPushSecret":False},
      "rbac":{"serviceAccountTokenCreate":False,"aggregateToView":False,"aggregateToEdit":False,"aggregateToAdmin":False},
      "serviceAccount":{"create":True,"name":ESO_SA},"image":image,"resources":resources,
      "webhook":{"image":image,"resources":resources},"certController":{"image":image,"resources":resources}}
    v=bao.root/"eso-values.json";v.write_text(json.dumps(values))
    lab.run([lab.tool("helm"),"--kubeconfig",lab.KUBE,"--kube-context","k3d-"+s["cluster"],"-n",ns,"upgrade","--install","eso",chart,"-f",v,"--wait","--atomic","--timeout","300s"],timeout=360)
    for d in ("eso","eso-webhook","eso-cert-controller"):
        lab.kub("rollout","status","deployment/"+d,"--timeout=180s",s=s,namespace=ns,timeout=200)
    lab.apply(manifest("ServiceAccount","v1",READER,lab.NS,automountServiceAccountToken=False),s=s)
    lab.apply(manifest("Role","rbac.authorization.k8s.io/v1","eso-token-request",lab.NS,rules=[{"apiGroups":[""],"resources":["serviceaccounts/token"],"resourceNames":[READER],"verbs":["create"]}]),s=s)
    lab.apply(manifest("RoleBinding","rbac.authorization.k8s.io/v1","eso-token-request",lab.NS,subjects=[{"kind":"ServiceAccount","name":ESO_SA,"namespace":ns}],roleRef={"apiGroup":"rbac.authorization.k8s.io","kind":"Role","name":"eso-token-request"}),s=s)
    vault={"server":"https://"+SERVICE+":8200","path":"kv","version":"v2","caBundle":base64.b64encode((bao.root/"config/ca.crt").read_bytes()).decode(),"auth":{"jwt":{"path":"jwt","role":ROLE,"kubernetesServiceAccountToken":{"serviceAccountRef":{"name":READER},"audiences":[AUDIENCE],"expirationSeconds":600}}}}
    lab.apply(manifest("SecretStore","external-secrets.io/v1","dispatch-bao",lab.NS,spec={"provider":{"vault":vault}}),s=s)
    lab.wait("namespaced SecretStore Ready",lambda:condition(obj("secretstore","dispatch-bao",s))=="True",180,2)
    spec={"refreshInterval":"10s","secretStoreRef":{"name":"dispatch-bao","kind":"SecretStore"},"target":{"name":TARGET,"creationPolicy":"Owner","deletionPolicy":"Retain"},"data":[{"secretKey":"token","remoteRef":{"key":"dispatch/inventory","property":"token"}}]}
    lab.apply(manifest("ExternalSecret","external-secrets.io/v1",TARGET,lab.NS,spec=spec),s=s)

def bootstrap(s,scan):
    lab.scope()
    if not s.get("external_secrets") or s["mode"]!="helm" or os.getuid()==0:raise lab.LabError("Requires new non-root owned Helm lab")
    root=directory(s);root.mkdir(mode=0o700,parents=True,exist_ok=False)
    (root/"data").mkdir(mode=0o700);(root/"data/raft").mkdir(mode=0o700)
    certificate(root)
    text=lab.hostcmd("docker","exec","k3d-"+s["cluster"]+"-server-0","k3s","secrets-encrypt","status",capture=True,quiet=True,timeout=30).stdout
    if not re.search(r"Encryption Status:\s*Enabled\b",text):raise lab.LabError("K3s Secret encryption not enabled")
    private_write(root/"encryption.json",json.dumps({"uid":s["uid"],"enabled_at_bootstrap":True}))
    print("PASS: K3s reports Secret encryption at rest enabled",flush=True)
    bao_image=patched_bao_image(s,scan,root);eso_image=image_ref(ESO,scan,root,"eso-image")
    private_write(root/"images.json",json.dumps({"openbao_upstream":BAO,"openbao_runtime_id":bao_image,"eso":eso_image,"chart_sha256":CHART_SHA},indent=2))
    lab.hostcmd("docker","run","--detach","--name",name(s),"--label","io.dispatch.lab.uid="+s["uid"],
       "--network",network(s),"--publish","127.0.0.1::8200","--user",f"{os.getuid()}:{os.getgid()}",
       "--read-only","--tmpfs","/tmp:rw,nosuid,nodev,noexec,size=64m","--cap-drop","ALL","--security-opt","no-new-privileges",
       "--memory","768m","--cpus","1.5","--pids-limit","128","--ulimit","core=0",
       "--mount",f"type=bind,src={root/'config'},dst=/config,readonly","--mount",f"type=bind,src={root/'data'},dst=/data",
       "--entrypoint","/usr/bin/bao",bao_image,"server","-config=/config/bao.hcl",timeout=60)
    bao=Bao(s,bootstrap=True);expected=configure(s,bao)
    install_eso(s,bao,eso_image);sync_value(s,expected)
    print("PASS: real ESO created workload credential from external OpenBao",flush=True)

def can_i(s,sa,ns,verb,resource,target_ns):
    p=lab.kub("auth","can-i",verb,resource,"--as=system:serviceaccount:"+ns+":"+sa,
        "--as-group=system:serviceaccounts","--as-group=system:serviceaccounts:"+ns,"--as-group=system:authenticated",
        s=s,namespace=target_ns,capture=True,quiet=True,check=False)
    answer=p.stdout.strip()
    if (p.returncode,answer) not in ((0,"yes"),(1,"no")):raise lab.LabError("RBAC decision unavailable")
    return answer=="yes"

def audit_reads(s,forbidden=()):
    p=directory(s)/"data/audit.jsonl"
    with p.open("rb") as stream:raw=stream.read(16*1024*1024+1)
    if len(raw)>16*1024*1024:raise lab.LabError("Local audit exceeds bounded review size")
    if any(v.encode() in raw for v in forbidden if v):raise lab.LabError("Raw credential in audit")
    rows=0
    for line in raw.splitlines(keepends=True):
        if not line.endswith(b"\n"):continue
        d=json.loads(line);a=d.get("auth") or {};req=d.get("request") or {}
        policies=set(a.get("policies") or [])|set(a.get("token_policies") or [])
        if d.get("type")=="response" and req.get("operation")=="read" and req.get("path")==PATH and "dispatch-sync" in policies and not d.get("error"):
            rows+=1
    return rows

def remote(bao):
    token=(bao.root/"operator.token").read_text().strip()
    if not token:raise lab.LabError("Missing private scoped operator credential")
    result=bao.get(PATH,token)["data"]
    return token,result["data"]["token"],result["metadata"]["version"]

def owned():
    s=lab.scope()
    if not s.get("external_secrets") or s["mode"]!="helm":raise lab.LabError("Start a fresh Helm lab with --external-secrets")
    return s

def verify():
    s=owned();bao=Bao(s);_,value,version=remote(bao);sync_value(s,value)
    if json.loads((bao.root/"encryption.json").read_text())!={"uid":s["uid"],"enabled_at_bootstrap":True}:
        raise lab.LabError("Missing owned bootstrap encryption status")
    for sa in ("gateway","inventory","lab-probe",READER):
        for verb in ("get","list","watch"):
            if can_i(s,sa,lab.NS,verb,"secrets",lab.NS):raise lab.LabError("Workload identity can read Secret objects")
    if not can_i(s,ESO_SA,ESO_NS,"get","secrets",lab.NS) or can_i(s,ESO_SA,ESO_NS,"get","secrets","kube-system"):
        raise lab.LabError("ESO namespace RBAC failed")
    jwt_login(bao,s,"lab-probe",allowed=(400,403))
    jwt_login(bao,s,READER,"wrong-dispatch-audience",allowed=(400,403))
    scoped=jwt_login(bao,s)
    if bao.get(PATH,scoped)["data"]["data"]["token"]!=value:raise lab.LabError("Scoped JWT returned unexpected credential")
    bao.call("kv/data/dispatch/unrelated",token=scoped,allowed=(403,))
    bao.call(PATH,"POST",{},scoped,allowed=(403,))
    bao.post("auth/token/revoke-self",{},scoped)
    count=audit_reads(s,(value,))
    if count<1:raise lab.LabError("No actual scoped audit read")
    lab.check()
    print(f"PASS: external secret boundary; version={version}; audited scoped reads={count}; wrong subject/audience and unauthorized reads/writes denied",flush=True)

def gateways(s):
    pods=lab.obj("get","pods","-l","app.kubernetes.io/name=dispatch,role=gateway,track=stable",s=s)["items"]
    ready=sorted(p["metadata"]["name"] for p in pods if lab.pod_ready(p))
    if len(ready)<2:raise lab.LabError("Expected at least two ready owned stable gateways")
    return ready

def auth_probe(s,value,expected):
    if expected not in (200,401):raise lab.LabError("Invalid credential challenge expectation")
    names=gateways(s)
    for pod in names:
        # Never print captured stdout/stderr or stdin. Only project fixed error
        # categories and numeric HTTP statuses emitted by the reviewed binary.
        result=lab.kub("exec","-i",pod,"--","/platform","credential-check",str(expected),s=s,stdin=value,capture=True,quiet=True,check=False,timeout=20)
        if result.returncode:
            error=result.stderr or ""
            match=re.search(r"(?m)^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2} credential challenge returned HTTP ([1-5][0-9]{2}); expected ([1-5][0-9]{2})$",error)
            if match:
                detail=f"HTTP {match.group(1)} instead of {expected}"
            elif re.search(r"(?m)^\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2} credential challenge transport failed$",error):
                detail="credential challenge transport failed"
            else:detail="credential challenge execution failed"
            raise lab.LabError(f"{pod}: {detail} (exit {result.returncode}); no raw output or credential recorded")
        print(f"PASS: {pod} inventory credential challenge returned HTTP {expected}",flush=True)
    if gateways(s)!=names:raise lab.LabError("Stable gateways changed during credential challenge")

def restart_workloads(s):
    for n in ("inventory","gateway-stable"):
        lab.kub("rollout","restart","deployment/"+n,s=s)
        lab.kub("rollout","status","deployment/"+n,"--timeout=180s",s=s,timeout=200)
    lab.wait_endpoints("inventory",exact=1);lab.wait_endpoints("gateway",minimum=2)
    # Deployment readiness and EndpointSlices are control-plane signals; the
    # new Pod's Service routes and policy rules may still be converging.
    # Establish real unauthenticated HTTP 401 controls on both addresses from
    # each replacement gateway, then require three consecutive live catalog
    # HTTP 200 responses through the gateway Service before testing credentials.
    identity=lab.inventory_identity();names=gateways(s)
    for pod in names:
        lab.kub("exec",pod,"--","/platform","network-control",*identity[2:],s=s,timeout=90)
    lab.job(s,["await-http","http://gateway:8080/api/catalog"],90)
    if lab.inventory_identity()!=identity or gateways(s)!=names:
        raise lab.LabError("Workload identity changed during post-rotation readiness")
    print("PASS: replacement gateway data plane ready for strict credential challenges",flush=True)

def rotate():
    s=owned();bao=Bao(s);token,old,version=remote(bao)
    if any(p["metadata"]["name"]=="gateway-canary" for p in lab.obj("get","deployments",s=s)["items"]):
        raise lab.LabError("Finish canary before rotation")
    sync_value(s,old);lab.check();auth_probe(s,old,200)
    before=audit_reads(s,(old,));new=secrets.token_urlsafe(48)
    print("Rotating external KV version; brief maintenance possible",flush=True)
    try:
        result=bao.post(PATH,{"options":{"cas":version},"data":{"token":new}},token)
        if result["data"]["version"]!=version+1:raise lab.LabError("Unexpected external KV version")
        sync_value(s,new);restart_workloads(s);auth_probe(s,new,200);auth_probe(s,old,401);lab.check()
        after=audit_reads(s,(old,new))
        if after<=before:raise lab.LabError("No new audited read after rotation")
    except Exception:
        print("Rotation incomplete; run secret-reconcile to converge on CURRENT external version. No credentials printed.",flush=True)
        raise
    print(f"PASS: external secret rotated v{version} -> v{version+1}; ESO synced; new HTTP 200; old HTTP 401; audit reads +{after-before}",flush=True)
    print(json.dumps({"secret_rotation":{"from_version":version,"to_version":version+1,"new_http":200,"old_http":401,"audit_reads":after-before}}),flush=True)

def reconcile():
    s=owned();bao=Bao(s);_,value,version=remote(bao)
    if any(p["metadata"]["name"]=="gateway-canary" for p in lab.obj("get","deployments",s=s)["items"]):
        raise lab.LabError("Finish canary before reconciliation")
    sync_value(s,value);restart_workloads(s);auth_probe(s,value,200);lab.check()
    print(f"PASS: reconciled current external credential version {version}",flush=True)

def remove(s):
    # Called only after explicit down --yes and local ownership validation.
    names=lab.hostcmd("docker","container","ls","-a","--filter","label=io.dispatch.lab.uid="+s["uid"],"--format","{{.Names}}",capture=True,quiet=True).stdout.splitlines()
    if names:
        if names!=[name(s)]:raise lab.LabError("Unexpected external container; cleanup refused")
        inspect(s);lab.hostcmd("docker","container","rm","-f",name(s),timeout=60)
    for p in (directory(s)/"operator.token",directory(s)/"unseal.key",directory(s)/"config/server.key",directory(s)/"config/ca.key"):
        if p.is_file():p.unlink()
    print("Owned external store removed; encrypted data and audit retained, local unlock credentials removed")
