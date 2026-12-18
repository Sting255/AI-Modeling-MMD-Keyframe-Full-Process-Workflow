from zipfile import ZipFile
from pathlib import Path
import sys
sys.stdout.reconfigure(encoding='utf-8')
source=Path(r'E:\MMD\制作工具\packages\FlowHMR-Windows-v0.4.3.zip')
target=Path(r'E:\MMD\制作工具')
with ZipFile(source) as z:
 bad=z.testzip();print('ZIP_TEST',bad,flush=True)
 for i,info in enumerate(z.infolist(),1):
  z.extract(info,target)
  if i%2000==0:print('EXTRACTED',i,'/',len(z.infolist()),flush=True)
print('EXTRACT_COMPLETE',target/'FlowHMR'/'FlowHMR.exe')
