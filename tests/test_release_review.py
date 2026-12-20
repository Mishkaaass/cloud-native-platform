import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from review import verify_browser

class ReleaseEvidenceTests(unittest.TestCase):
    def test_browser_receipt_integrity(self):
        data=json.loads((ROOT/'docs/evidence/browser-acceptance-50684388158.json').read_text())
        sha=data['source_commit'];digest=data['source_digest']
        # Synthetic fixture bytes test validation only; never presented as screenshots.
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'receipt.json'
            for case in data['cases']:
                b=case['screenshot'].encode()
                (p.parent/case['screenshot']).write_bytes(b)
                case['screenshot_sha256']=hashlib.sha256(b).hexdigest()
            p.write_text(json.dumps(data))
            self.assertEqual(verify_browser(p,sha,digest),data)
            for mutation in ('wrong-source','missing-case','wrong-price','missing-restore','duplicate-case'):
                bad=copy.deepcopy(data)
                if mutation=='wrong-source':bad['source_commit']='0'*40
                if mutation=='missing-case':bad['cases'].pop()
                if mutation=='wrong-price':bad['cases'][0]['quote']['total_cents']=0
                if mutation=='missing-restore':bad['restored_baseline']=False
                if mutation=='duplicate-case':bad['cases'][1]=bad['cases'][0]
                p.write_text(json.dumps(bad))
                with self.assertRaises(RuntimeError):verify_browser(p,sha,digest)
            p.write_text(json.dumps(data))
            (p.parent/'v1-1440.png').write_bytes(b'changed')
            with self.assertRaises(RuntimeError):verify_browser(p,sha,digest)

if __name__=='__main__':unittest.main()
