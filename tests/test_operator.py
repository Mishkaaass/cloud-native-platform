import hashlib
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import lab
import tools

class OperatorTests(unittest.TestCase):
    def setUp(self):
        self.s={'cluster':'cnlab-0123456789ab','source':'a'*64,'repository':'cloud-native-platform-01234567','mode':'helm','sudo':False,'uid':'owned'}
    def test_image_identity(self):
        self.assertEqual(lab.image(self.s,'v2'),'cloud-native-platform-01234567:v2-'+'a'*16)
        self.assertEqual(lab.values(self.s,'v2',True,False)['stable']['tag'],'v2-'+'a'*16)
        self.assertFalse(lab.values(self.s,'v2',True,False)['hpa']['enabled'])
        self.assertEqual(lab.values(self.s)['image']['pullPolicy'],'Never')
    def test_check_digest(self):
        self.assertEqual(tools.checked(b'ok',hashlib.sha256(b'ok').hexdigest()),b'ok')
        with self.assertRaises(ValueError):tools.checked(b'changed',hashlib.sha256(b'ok').hexdigest())
    def test_remote_engine_rejected(self):
        with mock.patch.dict('os.environ',{'DOCKER_HOST':'tcp://example.com:2375'}):
            with self.assertRaises(lab.LabError):lab.local_docker()
    def test_gitops_ownership(self):
        with self.assertRaises(lab.LabError):lab.upgrade(dict(self.s,mode='gitops'))
    def test_down_requires_consent(self):
        with self.assertRaises(lab.LabError):lab.down(False)
    def test_job_has_no_secret_and_no_api_token(self):
        with mock.patch.object(lab,'apply') as apply:
            name=lab.job(self.s,['probe','http://inventory:8080/internal/catalog','timeout'],background=True)
        job=apply.call_args.args[0];pod=job['spec']['template']['spec'];c=pod['containers'][0]
        self.assertTrue(name.startswith('drill-'));self.assertFalse(pod['automountServiceAccountToken']);self.assertNotIn('env',c)
        self.assertEqual(c['imagePullPolicy'],'Never');self.assertEqual(c['securityContext']['capabilities']['drop'],['ALL'])
        self.assertEqual(job['spec']['backoffLimit'],0);self.assertEqual(job['spec']['activeDeadlineSeconds'],100)
    def test_service_endpoint_convergence(self):
        service={'spec':{'selector':{'role':'gateway'}}}
        def pod(uid,ready=True):
            return {'metadata':{'uid':uid},'status':{'phase':'Running','conditions':[{'type':'Ready','status':'True' if ready else 'False'}]}}
        def endpoint(uid,ready=True):
            return {'targetRef':{'kind':'Pod','uid':uid},'conditions':{'ready':ready}}
        pods={'items':[pod('one'),pod('two'),pod('pending',False)]}
        for entries,want in [([endpoint('one')],False),([endpoint('one'),endpoint('old')],False),([endpoint('one'),endpoint('two',False)],False),([endpoint('one'),endpoint('two'),endpoint('pending',False)],True)]:
            slices={'items':[{'ports':[{'name':'http','port':8080,'protocol':'TCP'}],'endpoints':entries}]}
            with mock.patch.object(lab,'obj',side_effect=[service,pods,slices]):
                self.assertEqual(lab.service_endpoints('gateway',minimum=2,exact=2),want)
    def test_cloud_guardrails_are_explicit(self):
        text=(ROOT/'infra/eks/cluster.tf').read_text()
        self.assertRegex(text,r'endpoint_public_access\s*= false')
        self.assertRegex(text,r'http_tokens\s*= "required"')
        self.assertRegex(text,r'image_tag_mutability\s*= "IMMUTABLE"')
        self.assertIn('enableNetworkPolicy = "true"',text)
    def test_chart_does_not_contain_credentials(self):
        text='\n'.join(p.read_text() for p in (ROOT/'charts/platform/templates').glob('*.yaml'))
        self.assertIn('secretKeyRef:',text);self.assertNotIn('kind: Secret',text)
        self.assertIn('automountServiceAccountToken: false',text);self.assertIn('policyTypes: [Ingress, Egress]',text)
    def test_scope_rejects_remote_api(self):
        remote={'clusters':[{'cluster':{'server':'https://production.example:443'}}]}
        with mock.patch.object(lab,'state',return_value=self.s),mock.patch.object(lab,'KUBE') as k,mock.patch.object(lab,'obj',return_value=remote):
            k.is_file.return_value=True
            with self.assertRaisesRegex(lab.LabError,'Non-loopback'):lab.scope()
    def test_scope_rejects_wrong_uid(self):
        with mock.patch.object(lab,'state',return_value=self.s),mock.patch.object(lab,'KUBE') as k,mock.patch.object(lab,'obj',side_effect=[{'clusters':[{'cluster':{'server':'https://127.0.0.1:12345'}}]},{'metadata':{'uid':'different'}}]):
            k.is_file.return_value=True
            with self.assertRaisesRegex(lab.LabError,'identity mismatch'):lab.scope()

if __name__=='__main__':unittest.main()
