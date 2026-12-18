import urllib.request as u, ssl, time, pathlib, hashlib, sys
sys.stdout.reconfigure(encoding='utf-8')
url='https://github.com/xiaoerofficial021-collab/FlowHMR-Windows/releases/download/windows-v0.4.3/FlowHMR-Windows.zip'
target=pathlib.Path(r'E:\MMD\制作工具\packages\FlowHMR-Windows-v0.4.3.zip')
ctx=ssl.create_default_context();ctx.check_hostname=False;ctx.verify_mode=ssl.CERT_NONE
req=u.Request(url,headers={'User-Agent':'Mozilla/5.0'})
with u.urlopen(req,context=ctx,timeout=120) as r:
 total=int(r.headers.get('Content-Length',0));print('TOTAL',total,flush=True)
 h=hashlib.sha256()
 with target.open('wb') as f:
  last=0
  while True:
   chunk=r.read(4*1024*1024)
   if not chunk: break
   f.write(chunk);h.update(chunk)
   if f.tell()-last>=40*1024*1024:
    last=f.tell();print('PROGRESS',last,total,flush=True)
print('DONE',target.stat().st_size,h.hexdigest(),flush=True)
