from pathlib import Path
import zipfile,hashlib,sys
P=Path('声屿工作台')
z=Path('声屿工作台-1.1-Windows-x64-离线绿色版.zip')
with zipfile.ZipFile(z) as f:
 names=f.namelist()
 assert len(set(n.lower() for n in names))==len(names)
 assert not [s for s in names if '/本机数据/' in s or '/作品/' in s.rstrip('/') or '/work/' in s or s.endswith(('.log','.src','.tmp'))]
 entries=[s for s in names if s.startswith('声屿工作台/models/')]
 sums={row.split()[1]:row.split()[0] for row in f.read('声屿工作台/models.sha256').decode('utf-8').splitlines()}
 assert len(entries)==len(sums)==10
 assert f.read('声屿工作台/ui/bridge.js')==b'window.localEngine=null;'
 for s in ('tools/选取目录.exe','core/records.py','core/engine.py','ui/studio.js','licenses/NOTICE','licenses/Higgs-LICENSE.txt','教程/从一段人声到一期播客.md','工作台.html','启动声屿.exe'):
  assert (P/s).read_bytes()==f.read('声屿工作台/'+s)
 for item in f.infolist():
  if item.is_dir():continue
  with f.open(item) as src:
   h=hashlib.sha256()
   while buf:=src.read(8*1024*1024):h.update(buf)
  if item.filename in entries:
   assert h.hexdigest()==sums[Path(item.filename).name]
   print('Verified',Path(item.filename).name,flush=True)
  else:
   with Path(item.filename).open('rb') as orig:assert hashlib.file_digest(orig,'sha256').hexdigest()==h.hexdigest(),item.filename
 print('Contents verified',len(names),z.stat().st_size,sum(i.file_size for i in f.infolist()),flush=True)
