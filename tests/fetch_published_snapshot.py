"""Recover the full, hash-verified production snapshot for archived regression.
Understands both legacy embedded pages and the lossless split delivery.
"""
import hashlib,json,os,re,sys
from pathlib import Path
from urllib.request import urlopen
repository=os.environ.get('SNAPSHOT_REPOSITORY','rs88pvyhzz-code/market-terminal-3')
owner,repo=repository.split('/',1);base=f'https://{owner}.github.io/{repo}/'
def read(url):
 with urlopen(url,timeout=90) as response:blob=response.read(100_000_001)
 if len(blob)>100_000_000:raise ValueError('Published snapshot exceeds size limit')
 return blob
content=read(base);html=content.decode('utf-8');m=re.search(r'window\.MT_DATA\s*=\s*',html)
data=json.JSONDecoder().raw_decode(html[m.end():])[0]
if data.get('_deferred'):
 descriptor=data['_deferred']['snapshot']
 if descriptor['url']!='terminal-full.html':raise ValueError('Unexpected recovery URL')
 content=read(base+descriptor['url'])
 if hashlib.sha256(content).hexdigest()!=descriptor['sha256']:raise ValueError('Snapshot changed during recovery; rerun verification')
destination=Path(sys.argv[1]);destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(content)
print('Recovered complete production snapshot:',len(content),'bytes')
