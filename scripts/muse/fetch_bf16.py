"""Download OpenUncensored BF16 checkpoint by revision. No tokens or executable model code."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from hashlib import sha1,sha256
from time import sleep,time
from math import prod
from struct import unpack
from collections import Counter
import json,os,threading,sys
D=Path(__file__).resolve().parent
R=Path(os.environ.get("MUSE_BF16","C:/AI/MODELS/sources/Muse-Glimmer-1.5-30B-OpenUncensored-BF16"))
manifest=json.loads((D/'bf16-manifest.json').read_text('utf-8-sig'))
assert manifest['repo']=='OpenUncensored/Muse-Glimmer-1.5-30B-Uncensored' and manifest['sha']=='efcdce88c6f18667ce7e03fc3b03a910c06586ef'
URL='https://huggingface.co/{repo}/resolve/{sha}/'.format(**manifest)
io_lock=threading.Lock()
hash_lock=threading.Semaphore(2)
clock=time()
def report(*args):
 with io_lock:print(round(time()-clock),*args,flush=True)
def verify(item,path):
 size=item['size']
 if path.stat().st_size!=size:raise ValueError('size mismatch: '+path.name)
 h=sha256()
 hg=sha1(f'blob {size}\0'.encode()) if 'lfs' not in item else None
 with hash_lock,path.open('rb') as f:
  for block in iter(lambda:f.read(4<<20),b''):
   h.update(block)
   if hg:hg.update(block)
 digest=h.hexdigest()
 if hg and hg.hexdigest()!=item['blobId']:raise ValueError('git blob mismatch: '+path.name)
 if not hg and digest!=item['lfs']['sha256']:raise ValueError('sha256 mismatch: '+path.name)
 return digest
def fetch(item):
 name=item['rfilename']
 if Path(name).name!=name or name in ('','.','..'):raise ValueError('unexpected name')
 dst=R/name
 part=R/(name+'.partial')
 total=item['size']
 if not dst.exists():
  report('start',name)
  for trial in range(45):
   offset=part.stat().st_size if part.exists() else 0
   if offset==total:break
   if offset>total:raise ValueError('size '+name)
   try:
    headers={'Range':f'bytes={offset}-{total-1}'} if offset else {}
    with urlopen(Request(URL+name,headers=headers),timeout=90) as response:
     if response.status==206:
      if response.headers['Content-Range']!=f'bytes {offset}-{total-1}/{total}':raise ValueError('range mismatch')
     elif offset or response.status!=200:raise ValueError('range ignored')
     if response.headers.get('Content-Length') and int(response.headers['Content-Length'])!=total-offset:raise ValueError('range length')
     with part.open('ab') as f:
      last=offset
      while offset<total:
       data=response.read(min(1<<20,total-offset))
       if not data:break
       f.write(data);offset+=len(data)
       if offset-last>=512<<20:report('progress',name,offset,total);last=offset
      f.flush();os.fsync(f.fileno())
    if offset==total:break
   except Exception as exc:
    report('retry',name,trial+1,offset,type(exc).__name__,getattr(exc,'code',''))
    sleep(min(60,2+trial*3))
  digest=verify(item,part)
  part.rename(dst)
 else:digest=verify(item,dst)
 report('verified',name,digest)
 return name,digest
def inspect():
 weights=json.loads((R/'model.safetensors.index.json').read_text('utf8'))
 got={};types=Counter();payload=0
 for i in range(1,13):
  f=R/f'model-{i:05d}-of-00012.safetensors'
  with f.open('rb') as stream:
   length=unpack('<Q',stream.read(8))[0]
   if length>16<<20:raise ValueError('invalid header')
   table=json.loads(stream.read(length));table.pop('__metadata__',None)
  cursor=0
  for k,v in sorted(table.items(),key=lambda x:x[1]['data_offsets'][0]):
   if k in got:raise ValueError('duplicate '+k)
   got[k]=f.name
   start,end=v['data_offsets']
   if start!=cursor or end-start!={'BF16':2,'F32':4,'F16':2,'I64':8}[v['dtype']]*prod(v['shape']):raise ValueError(k)
   types[v['dtype']]+=1;cursor=end
  if cursor+length+8!=f.stat().st_size:raise ValueError('shard EOF')
  payload+=cursor
 if got!=weights['weight_map']:raise ValueError('index mismatch')
 if payload!=weights['metadata']['total_size']:raise ValueError('size mismatch')
 return dict(payload=payload,tensors=len(got),types=types,shards=12)
if __name__=='__main__':
 R.mkdir(exist_ok=True,parents=True)
 items=manifest['files']
 def order(item):
  name=item['rfilename']
  if name in ['model.safetensors.index.json','config.json','tokenizer_config.json','LICENSE']:return 0
  if name.startswith(('model-00001','model-00002','model-00012')):return 1
  if not name.startswith('model-'):return 2
  return 3
 with ThreadPoolExecutor(6) as pool:
  tasks=[pool.submit(fetch,item) for item in sorted(items,key=order)]
  result=dict(task.result() for task in as_completed(tasks))
 summary=inspect()
 report('complete',summary)
 (R/'verified.json').write_text(json.dumps(dict(revision=manifest['sha'],sha256=dict(sorted(result.items())),**summary),indent=2)+'\n','utf8')
