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
    def test_private_file_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"local";ext.private_write(p,"private")
            self.assertEqual(p.stat().st_mode & 0o777,0o600)
            with self.assertRaises(FileExistsError):ext.private_write(p,"replacement")

if __name__=="__main__":
    unittest.main()
