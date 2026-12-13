"""Lossless delivery, integrity descriptors and bounded generation retention."""
import hashlib,json,tempfile,unittest
from pathlib import Path
from deferred_site import publish,extract,encode,KEEP_GENERATIONS

class DeliveryTests(unittest.TestCase):
 def test_exact_assets_and_bootstrap(self):
  with tempfile.TemporaryDirectory() as root:
   root=Path(root);source=root/'terminal.html'
   data={'generatedAt':'2026-12-12','demo':True,'quotes':[{'symbol':'X','price':12.5}],
    'history':[{'symbol':'X','date':'2020-01-01','close':1.25},{'symbol':'X','date':'2026-12-01','close':12.5}],
    'company_history':[{'symbol':'X','date':'2020-01-01','close':1.25}],
    'companies':[{'symbol':'SHEL.L','research':{'fcff':25892.65}},{'symbol':'X','research':{'missing':None},'annual':[{'revenue':12,'provenance':{'source':'filing'}}]}],
    'companyProfiles':[{'symbol':'X','research':{'evidence':'exact original'}}],
    'etfTracker':{'funds':[{'symbol':'E','aum':None}],'history':[{'symbol':'E','points':[['2026-01-01',2.5,2.4]]}]}}
   original='<script>window.MT_DATA = '+encode(data).decode()+';</script>'
   source.write_text(original);out=root/'site';cache=root/'cache'
   publish(source,out,cache);boot=extract_boot(out);manifest=boot['_deferred']
   self.assertEqual((out/'terminal-full.html').read_text(),original)
   self.assertEqual(boot['quotes'],data['quotes']);self.assertEqual(boot['companies'][0],data['companies'][0])
   self.assertEqual(len(boot['history']),1);self.assertEqual(boot['company_history'],[])
   self.assertEqual(boot['etfTracker']['funds'],data['etfTracker']['funds'])
   def asset(desc):
    blob=(out/desc['url']).read_bytes();self.assertEqual(len(blob),desc['bytes']);self.assertEqual(hashlib.sha256(blob).hexdigest(),desc['sha256']);return json.loads(blob)
   self.assertEqual(asset(manifest['history']['X'])['rows'],data['history'])
   record=asset(manifest['companies']['X']);self.assertEqual(record['company'],data['companies'][1]);self.assertEqual(record['profile'],data['companyProfiles'][0]);self.assertEqual(record['history'],data['company_history'])
   self.assertEqual(asset(manifest['etfHistory'])['rows'],data['etfTracker']['history'])
   # Cache generations survive publication; obsolete assets are bounded.
   old=manifest['history']['X']['url']
   for version in range(KEEP_GENERATIONS+1):
    data['history'][0]['close']=100+version;source.write_text('<script>window.MT_DATA = '+encode(data).decode()+';</script>');publish(source,out,cache)
    if version==0:self.assertTrue((out/old).exists())
   self.assertFalse((out/old).exists());self.assertEqual(len(json.loads((cache/'generations.json').read_text())),KEEP_GENERATIONS)
   with self.assertRaises(ValueError):extract((out/'index.html').read_text())

def extract_boot(out):
 import re
 html=(out/'index.html').read_text();start=re.search(r'window\.MT_DATA\s*=\s*',html).end();return json.JSONDecoder().raw_decode(html[start:])[0]
if __name__=='__main__':unittest.main()
