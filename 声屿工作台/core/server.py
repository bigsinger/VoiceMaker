from pathlib import Path
import sys,os,threading,time,json,secrets,shutil,http.client,re
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import engine as e
from engine import W,LIB,valid,uid,read,dump,info,Job
ui=Path('ui')
bridge=ui/'bridge.js'
S=secrets.token_hex(24)
last=time.monotonic()
lock=threading.Lock()
job=None
session=set()
closed=False
def active():return job and job.status['state']=='running'
import records as recs
import outputs
def check_sources(ids):
 available=e.VOICES.keys()|session
 if any(key in e.STUDIES for key in ids):available.update(e.study_durations())
 if any(key not in available for key in ids):raise ValueError('素材已过期，请重新导入')
def import_study(obj):
 target=e.study_path(obj['key'])
 source=obj['id']
 if source not in session:raise ValueError('请重新选择素材')
 if target.exists():raise ValueError('样音已存在，请先移除旧片段')
 j=Job({})
 try:
  raw=(W/(source+'.src')).read_bytes()
  x,_=e.speech(j.decode(raw,'highpass=f=65',10))
  if len(x)<1.65*e.S:raise ValueError('有效人声不足 1.65 秒')
  tmp=j.tmp/'sample.wav'
  j.ff(x,['-c:a','pcm_s16le',str(tmp)])
  target.parent.mkdir(exist_ok=True)
  tmp.rename(target)
  return dict(dur=round(len(x)/e.S,2))
 finally:shutil.rmtree(j.tmp,ignore_errors=True)
def request_estimate(obj):
 hw=info();c=e.config(obj,hw)
 lines=e.segments(str(obj.get('text','')),c['limit'])
 if obj.get('mode')=='preview':lines=lines[:1]
 est=recs.estimate(c,lines,int(obj.get('count',1)))
 if c['engine']=='H' and c['device']=='cpu' and hw['free']<13.2:est['warning']='Higgs 4B 预计需要至少 13.2 GiB 空闲内存'
 return est
def similarity(obj):
 key=valid(obj['id']);ids=obj.get('ids',[])
 check_sources(ids)
 other=None
 if ids:
  d=read(recs.find(key)/'记录.json')
  j=Job(dict(ids=ids))
  try:other=j.reference(d['config'],analysis=True)
  finally:shutil.rmtree(j.tmp,ignore_errors=True)
 return recs.analyze(key,other)
class API(BaseHTTPRequestHandler):
 server_version='Shengyu'
 def log_message(self,*args):pass
 def send(self,data,kind='application/json',code=200):
  if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
  self.send_response(code)
  self.send_header('Content-Type',kind)
  self.send_header('Content-Length',str(len(data)))
  self.send_header('Cache-Control','no-store')
  self.send_header('X-Content-Type-Options','nosniff')
  self.send_header('X-Frame-Options','DENY')
  self.send_header('Referrer-Policy','no-referrer')
  if self.headers.get('Origin')=='null':
   self.send_header('Access-Control-Allow-Origin','null')
   self.send_header('Access-Control-Allow-Methods','POST, OPTIONS')
   self.send_header('Access-Control-Allow-Headers','Content-Type, X-Session')
   self.send_header('Access-Control-Allow-Private-Network','true')
  self.end_headers()
  self.wfile.write(data)
 def do_OPTIONS(self):self.send(b'')
 def do_GET(self):
  p=self.path.split('?')[0]
  if self.headers.get('Host')!=host:return self.send({},code=403)
  if p=='/favicon.ico':return self.send(b'',code=204)
  assets={'/':('工作台.html','text/html; charset=utf-8'),'/ui/coast.svg':('ui/coast.svg','image/svg+xml'),'/ui/demo.wav':('ui/demo.wav','audio/wav'),'/ui/studio.js':('ui/studio.js','text/javascript; charset=utf-8'),'/ui/theme.css':('ui/theme.css','text/css; charset=utf-8'),'/ui/guide.js':('ui/guide.js','text/javascript; charset=utf-8')}
  for key in e.VOICES:
   if key!='demo':assets['/ui/voices/'+key+'.wav']=(e.preset_path(key),'audio/wav')
  for script in ['profiles','library']:assets['/ui/'+script+'.js']=('ui/'+script+'.js','text/javascript; charset=utf-8')
  if p not in assets:return self.send({},code=404)
  f,m=assets[p];self.send(Path(f).read_bytes(),m)
 def do_POST(self):
  global last,job,closed
  if (self.headers.get('Host')!=host or self.headers.get('Origin') not in ('null','http://'+host,None) or not secrets.compare_digest(self.headers.get('X-Session',''),S)):
   return self.send(dict(error='连接过期，请从本地启动器重新打开'),code=403)
  last=time.monotonic()
  try:
   n=int(self.headers.get('Content-Length') or 0)
   upload=self.path=='/upload'
   if not 0<=n<=(64*1024*1024 if upload else 200000):raise ValueError('单条素材请控制在 64 MB 以内')
   self.connection.settimeout(90)
   if upload:
    if n<64:raise ValueError('素材过短')
    key=uid();file=W/(key+'.src')
    if shutil.disk_usage(W).free<n+512*1024**2:raise ValueError('磁盘空间不足')
    with file.open('xb') as out:
     while n:
      buf=self.rfile.read(min(n,524288))
      if not buf:raise ValueError('文件传输中断')
      out.write(buf);n-=len(buf)
    session.add(key)
    return self.send({'id':key})
   obj=json.loads(self.rfile.read(n) or '{}')
   if self.path=='/system':return self.send(dict(**info(),**recs.output_info(),studies=e.study_durations(),formats=list(outputs.FORMATS),busy=job.id if active() else None))
   if self.path=='/study':
    key=obj['key']
    if key not in e.study_durations():raise ValueError('请先导入学习样音')
    return self.send(e.study_path(key).read_bytes(),'audio/wav')
   if self.path=='/history':return self.send(recs.history())
   if self.path=='/estimate':return self.send(request_estimate(obj))
   if self.path=='/log':return self.send(recs.log(valid(obj['id'])))
   if self.path=='/analysis':
    key=valid(obj['id'])
    return self.send(dict(hasRef=(recs.REFS/(key+'.json')).exists(),report=recs.read_score(key)))
   if self.path=='/browse':return self.send(dict(path=recs.browse()))
   if self.path=='/setdir':
    with lock:
     if active():raise ValueError('任务执行时不能更改目录')
     return self.send(recs.setdir(obj['path']))
   if self.path=='/similarity':
    with lock:
     if active():raise ValueError('请在生成任务结束后分析')
     return self.send(similarity(obj))
   if self.path=='/read':
    d=recs.find(valid(obj['id']))
    ext=obj['ext']
    if ext not in outputs.FILES or not (d/outputs.FILES[ext]).is_file():raise ValueError('该作品没有相应的导出文件')
    return self.send((d/outputs.FILES[ext]).read_bytes(),outputs.MIME[ext])
   if self.path=='/folder':
    folder=recs.find(valid(obj['id'])) if obj.get('id') else recs.folder()
    if not folder.is_dir():raise ValueError('无法访问此目录')
    if folder.is_dir() and not folder.is_symlink():os.startfile(folder.resolve())
    return self.send({})
   with lock:
    if self.path in ('/importstudy','/removestudy'):
     if active():raise ValueError('任务进行中，请稍后更改学习样音')
     if self.path=='/importstudy':return self.send(import_study(obj))
     e.study_path(obj['key']).unlink(missing_ok=True)
     return self.send({})
    if self.path=='/start':
     if active():raise ValueError('已有任务运行中，请等待或取消')
     check_sources(obj.get('ids',[]))
     job=Job(obj)
     threading.Thread(target=job.launch,daemon=True).start()
     return self.send({'id':job.id})
    if self.path=='/status':
     if not job or obj['id']!=job.id:raise ValueError('任务已结束，请前往作品库')
     return self.send(job.live())
    if self.path=='/keep':
     if not active() or obj['id']!=job.id or not job.status.get('untilTarget'):raise ValueError('没有正在进行的持续优化任务')
     job.keep.set()
     job.status.update(keeping=True)
     return self.send({})
    if self.path=='/cancel':
     if active() and obj['id']==job.id:job.cancel.set()
     return self.send({})
    if self.path=='/drop':
     for key in obj.get('ids',[]):
      if key in session and (not active() or key not in job.o.get('ids',[])):
       (W/(key+'.src')).unlink(missing_ok=True);session.discard(key)
     return self.send({})
    if self.path=='/shutdown':
     if active():raise ValueError('请先等任务完成或取消')
     closed=True
     return self.send({})
   self.send({},code=404)
  except (ConnectionError,TimeoutError):pass
  except Exception as ex:self.send(dict(error=str(ex)[:300]),code=400)
def go():
 global host
 # Reopen the existing instance of this copy only.
 headless='--headless' in sys.argv
 if bridge.exists():
  old=re.fullmatch(r'window\.localEngine=(\{.*\});',bridge.read_text(encoding='utf8').strip())
  if old:
   try:
    conf=json.loads(old[1]);port=int(conf['port']);token=conf['key']
    assert re.fullmatch(r'[0-9a-f]{48}',token)
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=2)
    c.request('POST','/system',body='{}',headers={'X-Session':token})
    if c.getresponse().status==200:
     if not headless:os.startfile('http://127.0.0.1:%d/#%s'%(port,token))
     return
   except Exception:pass
 recs.recover()
 for f in W.glob('*.src'):
  if re.fullmatch(r'\d{8}-\d{6}-[a-f0-9]{8}',f.stem) and not f.is_symlink():f.unlink(missing_ok=True)
 import hashlib
 port=31000+int(hashlib.sha256(str(e.ROOT).lower().encode()).hexdigest()[:4],16)%12000
 try:http=ThreadingHTTPServer(('127.0.0.1',port),API)
 except OSError:http=ThreadingHTTPServer(('127.0.0.1',0),API)
 http.timeout=1
 port=http.server_port;host='127.0.0.1:'+str(port)
 cfg={'port':port,'key':S}
 tmp=ui/'bridge.tmp'
 tmp.write_text('window.localEngine='+json.dumps(cfg)+';',encoding='utf8')
 os.replace(tmp,bridge)
 try:
  if not headless:os.startfile('http://'+host+'/#'+S)
  while not closed:
   http.handle_request()
   if not active() and time.monotonic()-last>180:break
 finally:
  http.server_close()
  for key in list(session):(W/(valid(key)+'.src')).unlink(missing_ok=True)
  if S in bridge.read_text(encoding='utf8'):bridge.write_text('window.localEngine=null;',encoding='utf8')
if __name__=='__main__':go()
