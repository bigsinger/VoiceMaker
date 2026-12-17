import sys,os,sysconfig,shutil,subprocess,hashlib
from pathlib import Path
P=Path.cwd()/'声屿工作台'
W=P.parent/'.voice-studio'
rt=P/'runtime'
site=W/'.venv/Lib/site-packages'
base=Path(sys.base_prefix)
def cp(src,dest):
 if src.is_dir():shutil.copytree(src,dest/src.name,ignore=shutil.ignore_patterns('__pycache__','*.pyc','tests','*.lib'),dirs_exist_ok=True)
 else:shutil.copyfile(src,dest/src.name)
for f in ['pythonw.exe','python.exe','python311.dll','python3.dll','LICENSE.txt','vcruntime140.dll','vcruntime140_1.dll','DLLs']:cp(base/f,rt)
(rt/'Lib').mkdir(exist_ok=True)
for x in (base/'Lib').iterdir():
 if x.name not in ['site-packages','test','ensurepip','tkinter','idlelib','__pycache__','venv','turtledemo','distutils','lib2to3']:cp(x,rt/'Lib')
for f in site.iterdir():
 if f.name.startswith(('numpy','sherpa_onnx','pypinyin','typing_extensions')) and f.suffix!='.whl':cp(f,rt/'Lib')
(rt/'python311._pth').write_text('.\nLib\nDLLs\n../core\n',encoding='ascii')
for f in (W/'resources/bin').glob('*.dll'):
 if f.name.startswith(('msvcp','vcomp')):cp(f,rt)
shutil.copytree(W/'resources/bin',P/'tools/omni',ignore=shutil.ignore_patterns('tts-server*'),dirs_exist_ok=True)
shutil.copytree(W/'cosyvoice3/native',P/'tools/audio',dirs_exist_ok=True)
cp(Path(shutil.which('ffmpeg')).resolve(),P/'tools')
for m in [W/'model.int8.onnx',W/'tokens.txt',*W.glob('omnivoice-*.gguf'),*(W/'compare-models').glob('voxcpm*.gguf'),*(W/'compare-models').glob('qwen3*gguf')]:
 print(m.name,m.stat().st_size,flush=True);cp(m,P/'models')
print('Copied')
