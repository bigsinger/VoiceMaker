from pathlib import Path
import zipfile,hashlib,os,time,re
Z=Path('声屿工作台-Windows-x64-离线绿色版.zip')
target=Path('声屿开发/独立解压验证')
target.mkdir()
out=target/'声屿工作台'
with zipfile.ZipFile(Z) as z:
 files=z.namelist()
 assert len(files)==len(set(files))
 assert not any('/work/' in f or '/作品/' in f.rstrip('/') or '/..' in f or not f.startswith('声屿工作台/') for f in files)
 sums={a.split()[1]:a.split()[0] for a in z.read('声屿工作台/models.sha256').decode('utf8').splitlines()}
 n=0
 for a in z.infolist():
  f=target/a.filename
  if a.is_dir():f.mkdir(exist_ok=True,parents=True);continue
  f.parent.mkdir(exist_ok=True,parents=True)
  with z.open(a) as src,f.open('xb') as dst:
   h=hashlib.sha256()
   while buf:=src.read(4*1024*1024):
    h.update(buf);dst.write(buf)
  if f.name in sums:
   assert h.hexdigest()==sums[f.name];n+=1;print(n,f.name,flush=True)
  elif a.file_size<10000000:assert h.hexdigest()==hashlib.sha256(Path(a.filename).read_bytes()).hexdigest()
 assert n==8
 assert (out/'ui/bridge.js').read_text()=='window.localEngine=null;'
 print('zip OK',Z.stat().st_size,len(files),sum(a.file_size for a in z.infolist()),flush=True)
