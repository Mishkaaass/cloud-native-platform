import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import external_secrets as ext
import operator_console as oc

class ExternalSecretsTests(unittest.TestCase):
    def test_rsa_public_key_encoding(self):
        key={"kty":"RSA","alg":"RS256","n":"gA","e":"AQAB"}
        raw=base64.b64decode("".join(ext.rsa_pem(key).splitlines()[1:-1]))
        self.assertEqual(raw.hex(),"301d300d06092a864886f70d0101010500030c003009020200800203010001")
        with self.assertRaises(ext.lab.LabError):
            ext.rsa_pem(dict(key,kty="EC"))
    def test_policies_and_config(self):
        self.assertIn('capabilities = ["read"]',ext.SYNC_POLICY)
        self.assertNotIn("*",ext.SYNC_POLICY)
        self.assertNotIn("*",ext.OP_POLICY)
        self.assertIn('storage "raft"',ext.CONFIG)
        self.assertIn('log_raw = "false"',ext.CONFIG)
        self.assertNotIn("tls_disable",ext.CONFIG)
        self.assertNotIn("unsafe_allow_api_audit_creation",ext.CONFIG)
    def test_secret_actions_require_explicit_mode(self):
        s={"cluster":"cnlab-0123456789ab","uid":"owned","source":"a"*64,"mode":"helm","sudo":False}
        with mock.patch.object(oc.lab,"scope",return_value=s):
            c=oc.Console()
            self.assertFalse(c.allowed("secret-rotate"))
            with self.assertRaises(ValueError):c.start("secret-rotate")
        with mock.patch.object(oc.lab,"scope",return_value=dict(s,external_secrets=True)):
            self.assertTrue(oc.Console().allowed("secret-rotate"))
    def test_rotation_evidence_is_strict(self):
        q={"from_version":1,"to_version":2,"new_http":200,"old_http":401,"audit_reads":2}
        self.assertEqual(oc.extract_evidence(json.dumps({"secret_rotation":q})),("secret_rotation",q))
        for patch in ({"old_http":200},{"audit_reads":0},{"to_version":3},{"token":"not-allowed"}):
            self.assertIsNone(oc.extract_evidence(json.dumps({"secret_rotation":dict(q,**patch)})))
    def test_audit_projection_and_plaintext_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"data").mkdir()
            q={"type":"response","request":{"operation":"read","path":ext.PATH},"auth":{"policies":["dispatch-sync"]},"response":{"data":"hmac-sha256:test"}}
            (root/"data/audit.jsonl").write_text(json.dumps(q)+"\n"+json.dumps(dict(q,type="request"))+"\n")
            with mock.patch.object(ext,"directory",return_value=root):
                self.assertEqual(ext.audit_reads({},("not-present",)),1)
                with self.assertRaisesRegex(ext.lab.LabError,"Raw credential"):
                    ext.audit_reads({},("hmac-sha256:test",))
    def test_endpoint_rejects_nonlocal_port(self):
        s={"cluster":"cnlab-0123456789ab"}
        info={"State":{"Running":True},"NetworkSettings":{"Networks":{ext.network(s):{"IPAddress":"192.168.16.4"}},"Ports":{"8200/tcp":[{"HostIp":"0.0.0.0","HostPort":"8200"}]}}}
        with mock.patch.object(ext,"inspect",return_value=info):
            with self.assertRaises(ext.lab.LabError):ext.endpoint(s)
    def test_patched_openbao_scans_exact_runtime_id(self):
        s={"repository":"cloud-native-platform-01234567"}
        image="sha256:"+"a"*64
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with mock.patch.object(ext,"image_ref",return_value=ext.BAO) as upstream, \
                 mock.patch.object(ext,"public_registry") as docker, \
                 mock.patch.object(ext.lab,"run") as config_scan, \
                 mock.patch.object(ext,"docker_json",return_value=[{"Id":image}]), \
                 mock.patch.object(ext,"scan_image") as scan:
                self.assertEqual(ext.patched_bao_image(s,True,root),image)
                upstream.assert_called_once_with(ext.BAO,False,root,"bao-base")
                args,kwargs=docker.call_args
                self.assertEqual(args,(root,"build","--pull","--no-cache","-t",s["repository"]+":openbao-patched","-"))
                self.assertTrue(kwargs["stdin"].startswith("FROM "+ext.BAO+"\n"))
                for package in ("busybox","busybox-binsh","ssl_client"):
                    self.assertIn(package+">=1.38.0-r12",kwargs["stdin"])
                self.assertTrue(kwargs["stdin"].endswith("USER 10001:10001\n"))
                config_scan.assert_called_once()
                scan.assert_called_once_with(image,root,"bao-image")
                scan.side_effect=ext.lab.LabError("vulnerable runtime")
                with self.assertRaisesRegex(ext.lab.LabError,"vulnerable runtime"):
                    ext.patched_bao_image(s,True,root)
    def test_public_registry_isolates_auth_on_same_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);endpoint="unix:///var/run/docker.sock"
            with mock.patch.object(ext.lab,"docker_endpoint",return_value=endpoint), mock.patch.object(ext.lab,"hostcmd") as docker:
                ext.public_registry(root,"pull",ext.BAO,timeout=600)
                ext.public_registry(root,"pull",ext.ESO,timeout=600)
                configs=[]
                for call,image in zip(docker.call_args_list,(ext.BAO,ext.ESO),strict=True):
                    args=call.args;config=Path(args[2]);configs.append(config)
                    self.assertEqual(args,("docker","--config",str(config),"--host",endpoint,"pull",image))
                    self.assertEqual(call.kwargs,{"timeout":600})
                    self.assertEqual(config.parent,root)
                    self.assertEqual(config.stat().st_mode & 0o777,0o700)
                    self.assertEqual((config/"config.json").stat().st_mode & 0o777,0o600)
                    self.assertEqual(json.loads((config/"config.json").read_text()),{"auths":{"ghcr.io":{}}})
                self.assertNotEqual(*configs)
            with mock.patch.object(ext.lab,"docker_endpoint",side_effect=ext.lab.LabError("remote refused")),mock.patch.object(ext.lab,"hostcmd") as docker:
                with self.assertRaisesRegex(ext.lab.LabError,"remote refused"):
                    ext.public_registry(root,"pull",ext.BAO)
                docker.assert_not_called()
    def test_image_pull_failure_never_uses_cached_fallback(self):
        with mock.patch.object(ext,"public_registry",side_effect=ext.lab.LabError("denied")) as pull,mock.patch.object(ext,"docker_json") as inspect:
            with self.assertRaisesRegex(ext.lab.LabError,"denied"):
                ext.image_ref(ext.BAO,False,Path("unused"),"bao-base")
            pull.assert_called_once_with(Path("unused"),"pull",ext.BAO,timeout=600)
            inspect.assert_not_called()
            with self.assertRaisesRegex(ext.lab.LabError,"Unreviewed"):
                ext.image_ref("ghcr.io/unreviewed/image:latest",False,Path("unused"),"unknown")
            self.assertEqual(pull.call_count,1)
    def test_rotation_waits_for_actual_data_plane_before_challenge(self):
        s={"cluster":"cnlab-0123456789ab"}
        identity=("service","pod","10.43.0.1","10.42.0.1")
        names=["gateway-a","gateway-b"]
        with mock.patch.object(ext.lab,"kub") as kub,mock.patch.object(ext.lab,"wait_endpoints") as endpoints,mock.patch.object(ext.lab,"inventory_identity",return_value=identity),mock.patch.object(ext,"gateways",return_value=names),mock.patch.object(ext.lab,"job") as job:
            calls=mock.Mock()
            calls.attach_mock(kub,"kub");calls.attach_mock(endpoints,"endpoints");calls.attach_mock(job,"job")
            ext.restart_workloads(s)
            self.assertEqual(calls.mock_calls,[
                mock.call.kub("rollout","restart","deployment/inventory",s=s),
                mock.call.kub("rollout","status","deployment/inventory","--timeout=180s",s=s,timeout=200),
                mock.call.kub("rollout","restart","deployment/gateway-stable",s=s),
                mock.call.kub("rollout","status","deployment/gateway-stable","--timeout=180s",s=s,timeout=200),
                mock.call.endpoints("inventory",exact=1),
                mock.call.endpoints("gateway",minimum=2),
                mock.call.kub("exec","gateway-a","--","/platform","network-control",*identity[2:],s=s,timeout=90),
                mock.call.kub("exec","gateway-b","--","/platform","network-control",*identity[2:],s=s,timeout=90),
                mock.call.job(s,["await-http","http://gateway:8080/api/catalog"],90)])
            job.side_effect=ext.lab.LabError("data plane unavailable")
            with self.assertRaisesRegex(ext.lab.LabError,"data plane unavailable"):ext.restart_workloads(s)
    def test_credential_challenge_every_gateway_and_fail_closed(self):
        s={};value="synthetic-credential-not-to-print";names=["gateway-a","gateway-b"]
        with mock.patch.object(ext,"gateways",return_value=names),mock.patch.object(ext.lab,"kub",return_value=mock.Mock(returncode=0)) as kub:
            ext.auth_probe(s,value,401)
            self.assertEqual(kub.call_args_list,[mock.call("exec","-i",pod,"--","/platform","credential-check","401",s=s,stdin=value,capture=True,quiet=True,check=False,timeout=20) for pod in names])
            kub.reset_mock()
            kub.return_value=mock.Mock(returncode=1,stderr="2026/12/21 11:25:39 credential challenge returned HTTP 200; expected 401\n"+value,stdout=value)
            with self.assertRaisesRegex(ext.lab.LabError,"HTTP 200 instead of 401") as error:ext.auth_probe(s,value,401)
            self.assertNotIn(value,str(error.exception))
            self.assertEqual(kub.call_count,1)
            kub.return_value=mock.Mock(returncode=1,stderr=value,stdout=value)
            with self.assertRaisesRegex(ext.lab.LabError,"execution failed") as error:ext.auth_probe(s,value,200)
            self.assertNotIn(value,str(error.exception))
    def test_runtime_scan_preserves_both_security_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);image="sha256:"+"a"*64;archive=root/"bao-image.tar"
            with mock.patch.object(ext.lab,"hostcmd") as docker, mock.patch.object(ext.lab,"run") as scanner:
                ext.scan_image(image,root,"bao-image")
                docker.assert_called_once_with("docker","save","-o",archive,image,timeout=240)
                self.assertEqual(scanner.call_args_list,[mock.call(["trivy","image","--input",archive,"--scanners","vuln","--severity","CRITICAL","--exit-code","1"],timeout=300),mock.call(["trivy","image","--input",archive,"--scanners","vuln","--severity","HIGH","--ignore-unfixed","--exit-code","1"],timeout=300)])
                scanner.side_effect=ext.lab.LabError("security gate")
                with self.assertRaisesRegex(ext.lab.LabError,"security gate"):
                    ext.scan_image(image,root,"bao-image")
    def test_init_and_unseal_allow_slow_raft_without_relaxing_normal_requests(self):
        bao=ext.Bao.__new__(ext.Bao);bao.port=12345
        response=mock.MagicMock()
        response.__enter__.return_value.status=200
        response.__enter__.return_value.read.return_value=b'{"ok":true}'
        bao.opener=mock.Mock()
        def slow_response(request,timeout):
            if request.full_url.endswith(("/sys/init","/sys/unseal")) and request.get_method()=="POST" and timeout<30:
                raise TimeoutError("private transport detail")
            return response
        bao.opener.open.side_effect=slow_response
        self.assertEqual(bao.post("sys/init",{},timeout=180),{"ok":True})
        self.assertEqual(bao.post("sys/unseal",{},timeout=180),{"ok":True})
        self.assertEqual(bao.get("sys/init"),{"ok":True})
        self.assertEqual([c.kwargs["timeout"] for c in bao.opener.open.call_args_list],[180,180,10])
        with self.assertRaisesRegex(ext.lab.LabError,"POST sys/init: TLS/API unavailable \\(TimeoutError\\)") as error:
            bao.post("sys/init",{"private":"not-to-print"})
        self.assertNotIn("private",str(error.exception))
    def test_initialize_saves_share_before_unseal_without_persisting_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            bao=mock.Mock();bao.root=Path(tmp)
            bao.get.side_effect=lambda path:{"initialized":False} if path=="sys/init" else {"sealed":False}
            def post(path,payload,*,timeout):
                self.assertEqual(timeout,180)
                if path=="sys/init":
                    return {"keys_base64":["test-share"],"root_token":"test-root"}
                self.assertEqual(path,"sys/unseal")
                self.assertEqual((bao.root/"unseal.key").read_text(),"test-share\n")
                self.assertEqual((bao.root/"unseal.key").stat().st_mode & 0o777,0o600)
                return {"sealed":False}
            bao.post.side_effect=post
            self.assertEqual(ext.initialize(bao),"test-root")
            self.assertEqual(bao.post.call_args_list,[
                mock.call("sys/init",{"secret_shares":1,"secret_threshold":1},timeout=180),
                mock.call("sys/unseal",{"key":"test-share"},timeout=180)])
            self.assertEqual([p.name for p in bao.root.iterdir()],["unseal.key"])
    def test_lost_init_response_never_retries_or_unseals(self):
        with tempfile.TemporaryDirectory() as tmp:
            bao=mock.Mock();bao.root=Path(tmp)
            bao.get.side_effect=[{"initialized":False},{"initialized":False},{"initialized":True}]
            bao.post.side_effect=ext.lab.LabError("private transport detail")
            with self.assertRaisesRegex(ext.lab.LabError,"initialized=true. No retry") as error:
                ext.initialize(bao)
            self.assertNotIn("private",str(error.exception))
            bao.post.assert_called_once_with("sys/init",{"secret_shares":1,"secret_threshold":1},timeout=180)
            self.assertEqual(list(bao.root.iterdir()),[])
    def test_initialize_refuses_existing_store(self):
        bao=mock.Mock();bao.get.return_value={"initialized":True}
        with self.assertRaisesRegex(ext.lab.LabError,"Pre-existing external storage refused"):
            ext.initialize(bao)
        bao.post.assert_not_called()
    def test_private_file_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"local";ext.private_write(p,"private")
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
            with self.assertRaises(FileExistsError):ext.private_write(p,"replacement")

if __name__=="__main__":
    unittest.main()
