from pathlib import Path
import sys,zipfile,hashlib
P=Path.cwd()/'声屿工作台'
Z=P.parent/'声屿工作台-1.1-Windows-x64-离线绿色版.zip'
if 'init' in sys.argv:
 manifest={}
 for name in ('higgs-audio-v3-tts-4b-q8_0.gguf','3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx'):
  if not (P/'models'/name).exists():
   print('copy',name,flush=True)
   with (P.parent/'.voice-studio/compare-models'/name).open('rb') as a,(P/'models'/name).open('xb') as b:
    while t:=a.read(8*1024*1024):b.write(t)
 with zipfile.ZipFile(Z,'x',allowZip64=True) as z:
  for f in sorted((P/'models').glob('*')):
   print(f.name,flush=True)
   h=hashlib.sha256()
   with f.open('rb') as src,z.open('声屿工作台/models/'+f.name,'w',force_zip64=True) as dest:
    while t:=src.read(4*1024*1024):h.update(t);dest.write(t)
   manifest[f.name]=h.hexdigest()
 assert manifest['higgs-audio-v3-tts-4b-q8_0.gguf']=='cfa5cc01adcd199dfcf1baf0f610aa474cda83418fd1802aa6defa82d956a0e4'
 (P/'models.sha256').write_text('\n'.join(v+'  '+k for k,v in manifest.items()),encoding='utf8')
else:
 with zipfile.ZipFile(Z,'a',allowZip64=True) as z:
  seen=set(z.namelist())
  assert len(seen)==10
  for f in sorted(P.rglob('*')):
   rel=f.relative_to(P)
   if rel.parts[0] in ('作品','work','models','本机数据') or '__pycache__' in rel.parts or f.suffix in ('.log','.pyc','.tmp') or not f.is_file():continue
   if f.name=='bridge.js':assert len(f.read_bytes())<45
   z.write(f,'声屿工作台/'+rel.as_posix(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=1)
  z.mkdir('声屿工作台/作品/')
  print('total',len(z.namelist()))
print(Z.stat().st_size)