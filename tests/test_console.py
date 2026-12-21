import http.client
import json
import shlex
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import operator_console as oc

class ProjectionTests(unittest.TestCase):
    def test_secret_values_are_not_projected(self):
        deployment={'kind':'Deployment','metadata':{'name':'gateway-stable','labels':{'app.kubernetes.io/name':'dispatch'}},
            'spec':{'replicas':2,'template':{'spec':{'containers':[{'env':[{'name':'VALUE','value':'synthetic-private-value'},
                {'name':'TOKEN','valueFrom':{'secretKeyRef':{'name':'inventory-credentials','key':'token'}}}]}]}}}}
        out=oc.status_summary({'items':[deployment,{'kind':'Secret','data':{'token':'synthetic-secret-value'}}]}, {}, {}, 'helm',None,[],None)
        serialized=json.dumps(out)
        self.assertNotIn('synthetic-private-value',serialized)
        self.assertNotIn('synthetic-secret-value',serialized)
        self.assertEqual(out['secret_refs'],[{'workload':'gateway-stable','variable':'TOKEN','name':'inventory-credentials','key':'token'}])
        self.assertIsNone(out['hpa'])
    def test_hpa_metrics_can_be_missing_null_or_zero(self):
        hpa={"kind":"HorizontalPodAutoscaler","metadata":{"name":"gateway-stable"},"spec":{"metrics":[{"resource":{"name":"cpu","target":{"averageUtilization":50}}}],"minReplicas":2,"maxReplicas":5}}
        for status,expected in (({},None),({"currentMetrics":None,"conditions":None},None),({"currentMetrics":[]},None),({"currentMetrics":[{"resource":{"name":"cpu","current":{"averageUtilization":0}}}]},0),({"currentMetrics":[{"resource":{"name":"cpu","current":{"averageUtilization":77}}}]},77)):
            with self.subTest(status=status):
                data=oc.status_summary({"items":[dict(hpa,status=status)]},{},{},"helm",None,[],None)
                self.assertEqual(data["hpa"]["cpu"],expected)
                self.assertEqual(data["hpa"]["target"],50)
    def test_evidence_is_exact(self):
        self.assertEqual(oc.extract_evidence('completed=3892 failed=12\n'),('load',{'completed':3892,'failed':12}))
        self.assertEqual(oc.extract_evidence('{"requests":3,"releases":{"v1":2,"v2":1},"pods":{"a":2,"b":1}}')[1]['requests'],3)
        for bad in ('{"requests":3,"releases":{"v1":2},"pods":{"a":2}}','PASS: arbitrary string','{"requests":1,"releases":{"fake":1},"pods":{"a":1}}'):
            self.assertIsNone(oc.extract_evidence(bad))
    def test_allowlist_mode_and_single_operation(self):
        state={'cluster':'cnlab-0123456789ab','uid':'owned','source':'a'*64,'mode':'gitops','sudo':False}
        with mock.patch.object(oc.lab,'scope',return_value=state):
            c=oc.Console()
            for action in ('rollback','canary','../../bin/sh','down','apply'):
                with self.assertRaises(ValueError):c.start(action)
            c.operation={'status':'running'}
            with self.assertRaises(RuntimeError):c.start('check')
    def test_terminal_command_matches_fixed_process_argv(self):
        for sudo in (False,True):
            state={'cluster':'cnlab-0123456789ab','uid':'owned','source':'a'*64,'mode':'helm','sudo':sudo}
            with mock.patch.object(oc.lab,'scope',return_value=state),mock.patch.object(oc.threading,'Thread') as worker:
                c=oc.Console()
                operation=c.start('check')
                expected=[sys.executable,str(ROOT/'scripts/lab.py'),*(['--linux-sudo'] if sudo else []),'check']
                self.assertEqual(operation['command'],shlex.join(expected))
                self.assertEqual(worker.call_args.kwargs['args'],(expected,))
                self.assertEqual(c.operations()['current']['command'],operation['command'])
                for bad in ('down','check; ls','secret-rotate'):
                    with self.assertRaises(ValueError):c.command_for(bad)
    def test_terminal_result_requires_exact_operation_and_exit_code(self):
        data={'current':{'id':'one','action':'check','status':'passed','exit_code':0}}
        self.assertIs(oc.require_operation_passed(data,'one','check'),data)
        for fields in ({'status':'failed','exit_code':1},{'status':'running','exit_code':None},
                       {'exit_code':1},{'id':'other'},{'action':'scale'}):
            changed={'current':dict(data['current'],**fields)}
            with self.assertRaises(oc.LabErrorForReview):
                oc.require_operation_passed(changed,'one','check')
        with self.assertRaisesRegex(oc.LabErrorForReview,'status=failed exit_code=1'):
            oc.require_operation_passed({'current':dict(data['current'],status='failed',exit_code=1)},'one','check')
    def test_ownership_changes_fail(self):
        state={'cluster':'cnlab-0123456789ab','uid':'owned','source':'a'*64,'mode':'helm','sudo':False}
        with mock.patch.object(oc.lab,'scope',side_effect=[state,dict(state,uid='different')]):
            c=oc.Console()
            with self.assertRaisesRegex(oc.lab.LabError,'ownership changed'):c.scope()

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.console=mock.Mock()
        self.console.token='synthetic-test-session'
        self.console.snapshot.return_value={'pods':[]}
        self.console.start.return_value={'status':'running'}
        self.server=oc.make_server(self.console)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join,5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
    def request(self,method,path,body=None,headers=None):
        c=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        try:
            c.request(method,path,body=body,headers=headers or {})
            r=c.getresponse();r.read();return r.status,dict(r.getheaders())
        finally:c.close()
    def test_host_token_origin_and_bounded_body(self):
        token={'X-Lab-Session':self.console.token}
        exact=dict(token,Origin=self.server.origin,**{'Content-Type':'application/json'})
        body='{"action":"check"}'
        self.assertEqual(self.request('GET','/api/snapshot')[0],403)
        self.assertEqual(self.request('GET','/api/snapshot',headers=dict(token,Host='evil.example'))[0],403)
        self.assertEqual(self.request('GET','/api/snapshot',headers=token)[0],200)
        self.assertEqual(self.request('POST','/api/run',body,token)[0],403)
        self.assertEqual(self.request('POST','/api/run',body,dict(exact,Origin='http://evil.example'))[0],403)
        self.assertEqual(self.request('POST','/api/run','{"action":"check","args":["down"]}',exact)[0],400)
        self.assertEqual(self.request('POST','/api/run','x'*257,exact)[0],400)
        self.console.start.assert_not_called()
        self.assertEqual(self.request('POST','/api/run',body,exact)[0],202)
        self.console.start.assert_called_once_with('check')
        status,headers=self.request('GET','/')
        self.assertEqual(status,200)
        self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy'])
        self.assertEqual(headers['Cache-Control'],'no-store')
        self.assertNotIn('Access-Control-Allow-Origin',headers)

if __name__=='__main__':unittest.main()
