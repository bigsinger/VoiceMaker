import sys,traceback,ctypes,os
from pathlib import Path
base=Path(__file__).resolve().parents[1]
os.chdir(base)
try:
 with (base/'work.log').open('w',encoding='utf-8') as out:
  sys.stdout=sys.stderr=out
  import server
  server.go()
except Exception:
 (base/'work.log').write_text(traceback.format_exc(),encoding='utf-8')
 if '--headless' not in sys.argv:ctypes.windll.user32.MessageBoxW(0,'无法启动。请完整解压，确认文件夹可写，详细信息见 work.log。','声屿',16)
