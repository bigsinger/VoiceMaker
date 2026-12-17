"""Machine-local catalog, timing and speaker comparisons for Shengyu."""
from pathlib import Path
from datetime import datetime
import ctypes as ct,json,os,time,statistics,subprocess as sp,uuid,re,tempfile,shutil,hashlib
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
LOCAL=ROOT/'本机数据'
TASKS=LOCAL/'任务'
REFS=LOCAL/'声线'
ANALYSIS=LOCAL/'分析'
DEFAULT=ROOT/'作品'
SETTINGS=LOCAL/'设置.json'
for d in [TASKS,REFS,ANALYSIS,DEFAULT]:d.mkdir(exist_ok=True,parents=True)
def get(p):
 return json.loads(p.read_text(encoding='utf-8-sig'))
def put(f,obj):
 t=f.with_name('.'+f.name+'.'+uuid.uuid4().hex[:8]+'.tmp')
 try:
  t.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
  os.replace(t,f)
 finally:t.unlink(missing_ok=True)
def now():return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def path_for(s):return Path(s) if s else DEFAULT
def cfg():return get(SETTINGS) if SETTINGS.exists() else {'output':'','other':[]}
def folder():return path_for(cfg()['output'])
def locations():
 c=cfg()
 return list(dict.fromkeys([DEFAULT,path_for(c['output']),*[Path(s) for s in c['other']]]))
def output_info():
 d=folder()
 return dict(output=str(d),defaultDir=str(DEFAULT),folders=list(map(str,locations())))
def setdir(raw):
 s=str(raw).strip().strip('"')
 d=DEFAULT
 if s:
  if not re.match(r'^[A-Za-z]:[\\/]',s) or re.search(r'[<>:"|?*\x00-\x1f]',s[2:]):raise ValueError('请输入本机磁盘的完整目录，例如 D:\\播客成品')
  if ct.windll.kernel32.GetDriveTypeW(s[:2]+'\\') not in (2,3):raise ValueError('请选择本地可写磁盘')
  d=Path(s).resolve()
  if not d.drive.endswith(':') or d==Path(d.anchor) or d==ROOT or (ROOT in d.parents and DEFAULT not in [d,*d.parents]):raise ValueError('项目内请使用“作品”或其子目录，也可选择其他本机目录')
  for name in ('SystemRoot','ProgramFiles','ProgramFiles(x86)'):
   sysroot=Path(os.environ.get(name,r'C:\Windows'))
   if d.is_relative_to(sysroot):raise ValueError('请选择个人可写目录')
 d.mkdir(parents=True,exist_ok=True)
 with tempfile.NamedTemporaryFile(dir=d,prefix='.shengyu-check-',suffix='.tmp'):pass
 c=cfg()
 if d!=DEFAULT and str(d) not in c['other']:c['other'].append(str(d))
 c['output']='' if d==DEFAULT else str(d)
 put(SETTINGS,c)
 return output_info()
def browse():
 p=sp.run([str(ROOT/'tools/选取目录.exe'),str(folder())],stdout=sp.PIPE,timeout=300,creationflags=0x8000000)
 return p.stdout.decode('utf-8-sig').strip()
def find(key):
 for d in locations():
  f=d/key
  if f.is_dir() and not f.is_symlink() and f.resolve().parent==d.resolve() and (f/'记录.json').is_file():return f
 raise ValueError('找不到作品。请确认原生成目录仍在本机并已连接')
def read_score(key):
 f=ANALYSIS/(key+'.json')
 if f.exists():return get(f)
def trackfile(key):return TASKS/(key+'.json')
def stamp(d,t):
 entry={'time':now(),'at':round(time.monotonic()-t,2)}
 return entry
def append(row,t,msg):
 item=stamp(row,t);item['message']=msg
 if len(row['events'])>=2500:
  del row['events'][10:510]
  row['events'][9]=dict(item,message='篇幅较长，部分中间日志已省略')
 row['events'].append(item)
 row['seconds']=item['at']
 put(trackfile(row['id']),row)
def recover():
 for p in TASKS.glob('*.json'):
  try:
   row=get(p)
   if row['state']=='running':
    row.update(state='interrupted',message='上一次进程中断',ended=now())
    put(p,row)
  except (ValueError,OSError,KeyError):pass
def historic(d,base):
 m=d['metrics'];c=d['config']
 return dict(id=d['id'],title=d['title'],mode=d['mode'],config=c,created=d['created'],state='done',seconds=m['seconds'],metrics=m,duration=d['duration'],path=str(base),estimate=d.get('estimate'),events=[dict(time=d['created'],at=m['seconds'],message='已有成品，旧版未记录逐步日志')])
def log(key):
 f=trackfile(key)
 if f.exists():return get(f)
 d=find(key)
 return historic(get(d/'记录.json'),d)
def duration(seconds):
 if seconds is None:return '—'
 n=max(0,float(seconds))
 if n<60:return f'{min(59.99,round(n,2)):g} 秒'
 whole=int(n)
 h,m,s=whole//3600,whole//60%60,whole%60
 return ' '.join(x for x in [f'{h} 小时' if h else '',f'{m} 分钟' if m else '',f'{s} 秒' if s else ''] if x)
def textlog(row):
 est=row.get('estimate') or {}
 return '\n'.join([row['title']+' · '+row['id'],str(row.get('config',{}).get('engine',''))+' · '+row['state'],'生成目录　'+str(row.get('path','')),('首轮预计用时　' if est.get('untilTarget') else '预计用时　')+duration(est.get('seconds'))+'　实际用时　'+duration(row.get('seconds')),'']+
   [f"{x['time']}  +{duration(x['at'])}　{x['message']}" for x in row.get('events',[])])
def history():
 data={}
 for f in TASKS.glob('*.json'):
  try:
   r=get(f);data[r['id']]={k:v for k,v in r.items() if k not in ('events','metrics','options')}
  except (OSError,KeyError,ValueError):continue
 for d in locations():
  try:
   for f in d.glob('????????-??????-????????/记录.json'):
    key=f.parent.name
    if not re.fullmatch(r'\d{8}-\d{6}-[a-f0-9]{8}',key) or f.parent.is_symlink():continue
    try:
     if key not in data:
      r=get(f)
      if r['id']!=key:continue
      h=historic(r,f.parent);data[key]={k:v for k,v in h.items() if k not in ('events','metrics')}
     data[key].update(available=(f.parent/'成品.wav').is_file(),state='done',path=str(f.parent))
     sc=read_score(key)
     if sc:
      data[key]['score']=sc['score']
      if sc.get('parts'):data[key]['reached']=all(p['score'] is not None and p['score']>=90 for p in sc['parts'])
    except (OSError,KeyError,ValueError):continue
  except OSError:pass
 return sorted(data.values(),key=lambda a:a['id'],reverse=True)
def estimate(c,lines,nfiles=1):
 # Counts process launch, model load, reference preparation, synthesis, recognition and export.
 engine=c['engine'];dev=c['device']
 n=len(lines);k=c['takes'];steps=c.get('steps') or 96
 weights={'A':(4.4,9.5),'B':(3.2,7.2),'V':(3.1,7.4),'C':(4.7,4.2),'H':(17,32)}
 init,run=weights[engine]
 if not c['large'] and engine in ('A','C'):init*=.7;run*=.72
 if dev=='cpu':
  if engine=='H':init,run=(30,42)
  else:
   init*=1.35;run*={'A':20,'B':32,'V':32,'C':14}[engine]
 if engine=='H':run*=8/max(1,c['threads'])
 rate=(steps/96)**.83 if engine in ('A','B','V') else 1.
 work=sum((init+run*rate*(.56+len(re.sub(r'\W','',line))/25))*k for line in lines)
 baseline=(1.9+.61*work if engine=='V' and not nfiles else 4.4+.42*nfiles+1.2*n*k+work)
 ratios=[]
 for f in sorted(TASKS.glob('*.json'),reverse=True)[:100]:
  try:
   r=get(f);p=r['config'];est=r.get('estimate') or {}
   if (engine!='V' or bool(nfiles)==bool(est.get('reference',True))) and r['state']=='done' and not p.get('untilTarget') and not p.get('fallback') and p['engine']==engine and p['device']==dev and p['model']==c['model'] and p.get('takes',1)==k and est.get('base'):
    ratios.append(max(.32,min(3.2,r['seconds']/est['base'])))
    if len(ratios)>=8:break
  except (OSError,KeyError,ValueError):continue
 adj=1.+(statistics.median(ratios)-1.)*min(1.,len(ratios)/4) if ratios else 1.
 sec=max(2,round(baseline*adj))
 low=max(1,round(sec*(.70 if len(ratios)>=3 else .54)))
 high=round(sec*(1.50 if len(ratios)>=3 else 1.85))
 return dict(untilTarget=c.get('untilTarget',False),seconds=sec,low=low,high=high,reference=bool(nfiles),base=round(baseline,2),segments=n,calls=n*k,samples=len(ratios),device=dev,level=c['level'],engine=engine)
def key_digest(f):
 with f.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def speaker():
 import sherpa_onnx as so
 model=ROOT/'models/3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx'
 cfg=so.SpeakerEmbeddingExtractorConfig(model=str(model),num_threads=3,provider='cpu',debug=False)
 return so.SpeakerEmbeddingExtractor(cfg)
def embed(ex,y):
 if len(y)<4800 or not np.all(np.isfinite(y)) or np.max(abs(y))<.0001:raise ValueError('片段太短或静音，无法提取声线')
 stream=ex.create_stream();stream.accept_waveform(16000,y.astype('float32'));stream.input_finished()
 if not ex.is_ready(stream):raise ValueError('请换用更清晰的参考素材')
 v=np.array(ex.compute(stream),dtype='float64')
 if not np.isfinite(v).all() or np.linalg.norm(v)<1e-9:raise ValueError('无法分析该片段的声线')
 return v/np.linalg.norm(v)
def pcm(file):
 p=sp.run([str(ROOT/'tools/ffmpeg.exe'),'-nostdin','-v','error','-protocol_whitelist','file','-i',str(file),'-ac','1','-ar','16000','-f','f32le','pipe:1'],check=True,capture_output=True,creationflags=0x8000000,timeout=150)
 return np.frombuffer(p.stdout,dtype='<f4')
def refprint(file):
 vec=embed(speaker(),pcm(file))
 return dict(vector=vec.tolist(),digest=key_digest(file))
def similarity(v1,v2):return round(100*max(0.,min(1.,float(v1@v2))),2)
def analyze(key,other=None):
 d=find(key);r=get(d/'记录.json');wav=d/'成品.wav'
 orig=REFS/(key+'.json')
 if not other and not orig.exists():raise ValueError('未保存参考特征，请先选择原音频再分析')
 result=measure(r,wav,other or get(orig),bool(other),speaker())
 put(ANALYSIS/(key+'.json'),result)
 return result
def measure(r,wav,src,other,ex):
 key=r['id'];vec=np.array(src['vector'],dtype='float64')
 audio=pcm(wav);parts=[];scores=[]
 for i,p in enumerate(r['parts']):
  y=audio[round(p['start']*16000):round(p['end']*16000)]
  try:score=similarity(vec,embed(ex,y))
  except ValueError:score=None
  if score is not None:scores.append(score)
  parts.append(dict(index=i+1,score=score,text=p['text'],at=p['start']))
 if not scores:raise ValueError('没有可分析的有效人声')
 result=dict(id=key,created=now(),score=round(float(np.mean(scores)),2),method='CAM++ · 逐段余弦相似度均值 × 100，负值按 0 计',parts=parts,
             compared='本次选定的参考素材' if other else '生成时实际使用的参考片段',source=src['digest'],target=key_digest(wav))
 return result
