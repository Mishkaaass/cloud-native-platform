"""Actual independent localhost processes; no Kubernetes or external services required."""
import json
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]

def http(base,path,body=None):
    req=urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=3) as r:return r.status,r.read()
    except urllib.error.HTTPError as e:return e.code,e.read()

@unittest.skipUnless(shutil.which('go'),'Go compiler required for independent process tests')
class ProcessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.tmp.cleanup)
        cls.bins={}
        for v in ('v1','v2','broken'):
            path=Path(cls.tmp.name)/v;subprocess.run(['go','build','-ldflags','-X main.release='+v,'-o',str(path),'./cmd/platform'],cwd=ROOT,check=True,timeout=120);cls.bins[v]=path
    def setUp(self):self.token=secrets.token_urlsafe(48)
    def start(self,v,role,inventory=None,token=None):
        addr='127.0.0.1:'+str(port());env=dict(os.environ,LISTEN_ADDR=addr,INVENTORY_TOKEN=token or self.token,POD_NAME='process-'+v)
        if inventory:env['INVENTORY_URL']=inventory
        p=subprocess.Popen([str(self.bins[v]),role],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def cleanup():
            if p.poll() is None:p.terminate()
            try:p.wait(timeout=7)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        self.addCleanup(cleanup)
        base='http://'+addr
        for _ in range(50):
            if p.poll() is not None:self.fail('service exited')
            try:
                if http(base,'/healthz')[0]==200:return base,p
            except OSError:pass
            time.sleep(.1)
        self.fail('service did not start')
    def test_actual_quotes_and_readiness(self):
        inv,_=self.start('v1','inventory');one,_=self.start('v1','gateway',inv);two,_=self.start('v2','gateway',inv);bad,_=self.start('broken','gateway',inv)
        self.assertEqual(http(inv,'/internal/catalog')[0],401)
        self.assertEqual(http(one,'/api/catalog')[0],200)
        q1=json.loads(http(one,'/api/quote',{'sku':'headphones','quantity':2})[1]);q2=json.loads(http(two,'/api/quote',{'sku':'headphones','quantity':2})[1]);self.assertEqual(q1['total_cents'],16500);self.assertEqual(q2['total_cents'],15800);self.assertEqual(q2['release'],'v2')
        self.assertEqual(http(bad,'/readyz')[0],503);self.assertEqual(http(bad,'/healthz')[0],200)
        self.assertIn(b'Get live quote',http(one,'/')[1])
    def test_dependency_outage_and_wrong_token(self):
        inv,p=self.start('v1','inventory');gate,_=self.start('v1','gateway',inv);wrong,_=self.start('v1','gateway',inv,secrets.token_urlsafe(48))
        self.assertEqual(http(wrong,'/api/catalog')[0],503);p.terminate();p.wait(timeout=7);self.assertEqual(http(gate,'/api/catalog')[0],503);self.assertEqual(http(gate,'/healthz')[0],200)

if __name__=='__main__':unittest.main()
