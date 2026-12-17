"""Offline audio pipeline. Files and paths are assigned internally."""
import ctypes as ct, os, sys, subprocess as sp, time, threading, re, json, random, shutil, hashlib, secrets, math, wave
from pathlib import Path
from datetime import datetime
from difflib import SequenceMatcher
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='4'
import numpy as np
import records as recs
import fidelity as goal
import outputs
ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
W=Path('work')
LIB=Path('作品')
for d in [W,LIB]: d.mkdir(exist_ok=True)
FF='tools/ffmpeg.exe'
CLI='tools/audio/audiocpp_cli.exe'
S=24000
HIDE=0x8000000
A=['voxcpm-0.5b-q8_0-audiovae-f16.gguf','voxcpm2-q8_0.gguf']
C=['qwen3-tts-12hz-0.6b-base-q8_0.gguf','qwen3-tts-12hz-1.7b-base-q8_0_v2.gguf']
B=['omnivoice-base-Q8_0.gguf','omnivoice-tokenizer-Q8_0.gguf']
DATA=json.loads((ROOT/'ui/profiles.js').read_text(encoding='utf-8-sig').strip().removeprefix('window.studioData=').removesuffix(';'))
PROFILES=DATA['profiles']
VOICES={v['id']:v for v in DATA['voices']}
STUDIES={v['id']:v for v in DATA['studies']}
STUDY_DIR=recs.LOCAL/'学习样音'
def study_path(key):
 if key not in STUDIES or not re.fullmatch(r'study_[a-z]+',key):raise ValueError('未知学习样音')
 path=STUDY_DIR/(key+'.wav')
 if path.resolve()!=path:raise ValueError('学习样音应保存在本机数据目录内')
 return path
def study_durations():
 result={}
 for key in STUDIES:
  try:
   path=study_path(key)
   if not path.is_file() or path.stat().st_size>1024*1024:continue
   with wave.open(str(path),'rb') as src:
    n=src.getnframes()
    if (src.getnchannels(),src.getframerate(),src.getsampwidth())!=(1,S,2):continue
    if 1.65*S<=n<=10*S and len(src.readframes(n))==n*2:result[key]=round(n/S,2)
  except (OSError,ValueError,wave.Error,EOFError):continue
 return result
def preset_path(key):
 if key in STUDIES:return study_path(key)
 if key not in VOICES:raise ValueError('未找到示例声音')
 return Path('ui/demo.wav') if key=='demo' else Path('ui/voices')/(key+'.wav')
def dump(f,obj):
 t=f.with_suffix('.tmp')
 t.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
 os.replace(t,f)
def read(f):return json.loads(f.read_text(encoding='utf8'))
def uid():return datetime.now().strftime('%Y%m%d-%H%M%S-')+secrets.token_hex(4)
def valid(s):
 if not re.fullmatch(r'\d{8}-\d{6}-[0-9a-f]{8}',str(s)):raise ValueError('编号无效')
 return s
def mem():
 m=(ct.c_ulonglong*8)()
 m[0]=64
 if not ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(m)):return 0,0
 return tuple(round(m[i]/1073741824,2) for i in [1,2])
def gpu():
 try:
  nv=ct.WinDLL('nvml.dll')
  h=ct.c_void_p()
  if nv.nvmlInit_v2() or nv.nvmlDeviceGetHandleByIndex_v2(0,ct.byref(h)):return
  def sample():
   a=(ct.c_ulonglong*3)()
   if nv.nvmlDeviceGetMemoryInfo(h,ct.byref(a)):return None
   return round(a[2]/1073741824,2)
  return sample
 except (OSError,AttributeError):return
samplegpu=gpu()
def machine():
 try:
  p=sp.run([CLI,'--list-devices','--json'],capture_output=True,timeout=18,creationflags=HIDE)
  ds=json.loads(p.stdout.decode().strip().splitlines()[-1])['devices']
 except Exception:ds=[]
 v=next((x for x in ds if x['type']=='gpu' and x['backend']=='vulkan'),{})
 return dict(gpu=v.get('description','CPU 模式'),cpu=next((x['description'] for x in ds if x['type']=='cpu'),'Windows x64'),vram=round(v.get('memory',{}).get('total_bytes',0)/2**30,1),freeV=round(v.get('memory',{}).get('free_bytes',0)/2**30,1),threads=os.cpu_count() or 4)
HW=machine()
def auto(ram,free):
 return 5 if ram>=44 and free>=14 else 4 if ram>=23 and free>=7 else 3 if ram>=13 and free>=4.4 else 2 if ram>=10 and free>=3.4 else 1
def info():
 ram,free=mem()
 res=dict(**HW,ram=ram,free=free,level=auto(ram,free),version="1.2",freeGB=round(shutil.disk_usage('.').free/2**30,1))
 if samplegpu and 'NVIDIA' in HW['gpu']:
  v=samplegpu()
  if v is not None:res['freeV']=round(max(0,HW['vram']-v),2)
 return res
def number(src,k,lo,hi,default,cast=float):
 v=cast(src.get(k,default))
 if not lo<=v<=hi:raise ValueError('参数超出范围 '+k)
 return v
def choose(src,k,allowed):
 v=src.get(k,allowed[0])
 if v not in allowed:raise ValueError('参数无效 '+k)
 return v
def config(o,hw):
 e=choose(o,'engine',['B','A','C','H','V'])
 # Map v1.1 drafts and old history to equivalent capacity presets.
 t=choose(o,'level',[0,1,2,3,4,5]) if 'level' in o else {0:0,8:1,16:3,32:5}[choose(o,'tier',[0,8,16,32])]
 t=t or hw['level']
 profile=PROFILES[t-1]
 large=(e=='A' and t>=3) or (e=='C' and t>=4)
 nv=((4.1 if e=='A' else 4.35) if large else 2.8) if e not in ('B','V') else 1.85
 if e=='H':large=True;nv=9.5
 dev=choose(o,'device',['auto','cpu','vulkan'])
 if dev=='auto':dev='vulkan' if hw['freeV']>=nv else 'cpu'
 if dev=='vulkan' and not hw['vram']:raise ValueError('未检测到独立 Vulkan 显卡，请切换为自动或 CPU')
 cap=profile['hLength' if e=='H' else 'length']
 model={'A':A[large],'B':B[0],'V':B[0],'C':C[large],'H':'higgs-audio-v3-tts-4b-q8_0.gguf'}[e]
 prefs=outputs.settings(o,e,profile)
 ceiling=number(dict(tokens=o.get('tokens') or 0),'tokens',0,1024,0,int) or (420 if e=='H' else profile['tokens'])
 if ceiling<64:raise ValueError('生成步数上限至少为 64')
 tone=choose(o,'tone',['auto','natural','soft','bright','story','calm'])
 age=choose(o,'age',['auto','baby','child','teen','adult','senior'])
 voice=choose(o,'gender',['auto','m','f'])
 out=dict(engine=e,level=t,profile=profile['name'],device=dev,large=large,model=model,limit=cap,threads=min(hw['threads'],profile['threads']),refSec=profile['sec'],
  tokens=ceiling if e in ('C','H') else None,**prefs,
  steps=number(o,'steps',4,128,96,int) if e not in ('C','H') else None,
  temp=number(o,'temp',.3,1.3,.8),tone=tone,age=age,gender=voice,
  speed=number(o,'speed',0,1.5,0),pause=number(o,'pause',-1,2,-1),pitch=number(o,'pitch',-4,4,0),milk=number(o,'milk',0,3,0,int),seed=number(o,'seed',0,2147000000,0,int) or secrets.randbelow(2000000000)+1)
 if out['priority']=='speed' and out['steps']:out['steps']=min(16,out['steps'])
 if out['speed'] and out['speed']<.65:raise ValueError('语速最小为 0.65')
 return out
def segments(raw,limit):
 raw=raw.strip().replace('\r','')
 if len(raw)>12000:raise ValueError('单篇限 12000 字，请分集制作')
 data=[]
 for block in re.split(r'\n\s*\n',raw):
  x=block.replace('\n','').strip()
  while x:
   n=len(x)
   if n>limit:
    ends=[m.end() for m in re.finditer(r'[。？！；!?…][”’」]*',x[:limit]) if m.end()>=5]
    if not ends:ends=[m.end() for m in re.finditer(r'[，,、：\s]',x[:limit]) if m.end()>=limit*.38]
    n=ends[-1] if ends else limit
   if n<len(x) and x[n] in '”’」》':n+=1
   s=x[:n].strip();x=x[n:].strip()
   if re.search(r'\w',s):data.append(s)
 if not data:raise ValueError('请先填写可朗读的文字')
 return data
def style(c,text):
 t=c['tone']
 if t=='auto':
  t='soft' if re.search('晚安|月亮|萤火虫|睡|温柔|夜色|悄悄|轻轻',text) else 'bright' if re.search('！|快乐|哈哈',text) else 'story' if '“' in text else 'natural'
 age=c['age'];g=c['gender']
 milk=c['milk'] or (2 if age=='baby' else 0)
 pit=c['pitch']+{'baby':1.5,'child':1.1,'teen':.45,'senior':-.9}.get(age,0)+{'m':-1.6,'f':1.6}.get(g,0)+{'soft':-.25,'bright':.4,'calm':-.5}.get(t,0)+.13*milk
 pace=c['speed'] or {'soft':.84,'calm':.9,'bright':1.04,'story':.92,'natural':.96}[t]*{'baby':.85,'child':.94,'senior':.88}.get(age,1)
 gap=c['pause'] if c['pause']>=0 else {'soft':.72,'calm':.56,'bright':.35,'story':.54,'natural':.42}[t]
 if c.get('fidelity'):
  if age==g=='auto' and not c['pitch'] and not milk:pit=0
  if not c['speed'] and age=='auto' and c['tone']=='auto':pace=1.
 return dict(mood=t,pace=round(pace,3),gap=gap,semitones=round(min(5,max(-5,pit)),2),soften=milk)
def rms(x):return np.sqrt(np.mean(np.square(x))+1e-10)
def speech(x):
 if len(x)<S//4 or np.max(abs(x))<.001:raise ValueError('音频静音或太短')
 a=x[:len(x)//480*480].reshape(-1,480)
 r=np.sqrt((a*a).mean(1)+1.e-10)
 active=r>max(.001,np.percentile(r,95)*.048)
 pos=np.flatnonzero(active)
 if not len(pos):raise ValueError('没有检测到语音')
 return x[max(0,pos[0]-5)*480:(pos[-1]+7)*480],r
def asr(x):
 import sherpa_onnx as so
 rec=so.OfflineRecognizer.from_sense_voice(model='models/model.int8.onnx',tokens='models/tokens.txt',num_threads=3,language='zh',use_itn=False)
 st=rec.create_stream()
 # 24 kHz to 16 kHz
 v=np.interp(np.arange(0,len(x)-1,1.5),np.arange(len(x)),x).astype('float32')
 st.accept_waveform(16000,v)
 rec.decode_stream(st)
 return re.sub(r'<\|.*?\|>','',st.result.text).strip()
def score(a,b):
 from pypinyin import lazy_pinyin
 def py(x):return lazy_pinyin(re.sub(r'\W','',x.lower()))
 return round(SequenceMatcher(None,py(a),py(b),autojunk=False).ratio(),3)
class Stop(Exception):pass
class Job:
 def __init__(self,o):
  self.o=o;self.id=uid();self.tmp=W/self.id
  self.tmp.mkdir()
  self.status=dict(id=self.id,state='running',msg='准备本地引擎',progress=1,index=0,total=0,seconds=0,ram=0,gpu=None)
  self.cancel=threading.Event()
  self.start=time.monotonic()
  self.perfs=[];self.calls=0;self.engine_time=0
  self.keep=threading.Event();self.last_seen=self.start
  self.base=recs.folder()
  self.rc=dict(id=self.id,title=str(o.get('title') or '未命名作品')[:60],created=recs.now(),mode=o.get('mode','full'),state='running',config={'engine':o.get('engine','B')},events=[],path=str(self.base/self.id))
  self.voiceprint=None
 def write(self,msg):
  recs.append(self.rc,self.start,msg)
  self.status.update(events=self.rc['events'][-120:],estimate=self.rc.get('estimate'),path=self.rc['path'])
 def finalize(self,state,msg):
  self.rc.update(state=state,ended=recs.now(),message=msg)
  self.write(msg)
  self.status.update(state=state,msg=msg)
 def live(self):
  self.last_seen=time.monotonic()
  data=dict(self.status);elapsed=time.monotonic()-self.start if data['state']=='running' else self.rc.get('seconds',0)
  data['seconds']=round(elapsed,1)
  if self.rc.get('estimate'):
   remaining=self.rc['estimate']['seconds']-elapsed
   if self.perfs and self.rc['estimate']['calls']>len(self.perfs):
    remaining=max(remaining,np.mean([p['seconds'] for p in self.perfs])*(self.rc['estimate']['calls']-len(self.perfs)))
   data['remaining']=max(0,round(remaining))
  return data
 def check(self):
  if self.cancel.is_set():raise Stop()
 def progress(self,txt,percent,**extra):
  self.check();self.status.update(msg=txt,progress=round(percent),**extra);self.write(txt)
 def run(self,cmd,stdin=None,engine=False,timeout=100):
  self.check()
  ts=time.monotonic()
  log=self.tmp/'native.log'
  ram=0;vg=0;cpu=0
  with log.open('wb') as err:
   p=sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,stderr=err,creationflags=HIDE)
   try:
    payload=stdin
    while True:
     try:
      data,_=p.communicate(payload,timeout=.25 if engine else .45);break
     except sp.TimeoutExpired:
      payload=None;self.check()
      if time.monotonic()-ts>timeout:raise ValueError('处理超时，请缩短段落或降低档位')
      if engine:
       a=(ct.c_ulonglong*12)()
       a[0]=80
       if ct.windll.psapi.GetProcessMemoryInfo(ct.c_void_p(p._handle),ct.byref(a),80):ram=max(ram,a[1]/2**30)
       if samplegpu:vg=max(vg,samplegpu() or 0)
       self.status.update(ram=round(max(ram,self.status['ram']),2),gpu=round(max(vg,self.status['gpu'] or 0),2) or None)
       if mem()[1]<(.7 if self.status.get('engine')=='H' else .48):raise ValueError('物理内存不足，已停止。请关闭其他大程序并选择轻量档')
    tm=(ct.c_ulonglong*4)()
    if engine and ct.windll.kernel32.GetProcessTimes(ct.c_void_p(p._handle),*(ct.byref(tm,i*8) for i in range(4))):cpu=(tm[2]+tm[3])/1e7
   finally:
    if p.poll() is None:p.kill();p.wait()
  if p.returncode:
   msg=log.read_bytes().decode('utf8','replace')[-300:]
   raise ValueError(('合成失败，请换用 CPU 或较低档位。' if engine else '无法解码，请使用可正常播放的音频。')+msg)
  if engine:
   dt=time.monotonic()-ts
   self.calls+=1;self.engine_time+=dt
   if len(self.perfs)>=2000:del self.perfs[:500]
   self.perfs.append(dict(device=self.status['device'],seconds=round(dt,2),ram=round(ram,2),gpu=round(vg,2) or None,cpu=round(cpu*100/dt/(os.cpu_count() or 1),1)))
   self.write('推理完成 · %s · 内存 %.2f GiB · CPU %.1f%%'%(recs.duration(dt),ram,self.perfs[-1]['cpu'])+(' · 整卡显存 %.2f GiB'%vg if vg else ''))
   return log.read_bytes().decode('utf8','replace')+data.decode('utf8','replace')
  return data
 def ff(self,src,args):
  return self.run([FF,'-v','error','-nostdin','-y','-protocol_whitelist','pipe',*(['-f','f32le','-ar','24000','-ac','1'] if isinstance(src,np.ndarray) else []),'-i','pipe:0',*args],src.astype('<f4').tobytes() if isinstance(src,np.ndarray) else src)
 def decode(self,src,filt='anull',dur=120):
  return np.frombuffer(self.ff(src,['-t',str(dur),'-af',filt,'-ar','24000','-ac','1','-f','f32le','pipe:1']),dtype='<f4').copy()
 def reference(self,c,analysis=False):
  ids=self.o.get('ids') or []
  if not 1<=len(ids)<=32:raise ValueError('请先添加 1 至 32 条同一人的语音素材')
  best=[];bad=[]
  for j,f in enumerate(ids):
   if not analysis:self.progress('分析参考素材 %d / %d'%(j+1,len(ids)),3+9*j/len(ids))
   src=preset_path(f) if f in VOICES or f in STUDIES else W/(valid(f)+'.src')
   if not src.is_file():raise ValueError('素材已过期，请重新导入')
   try:
    x,r=speech(self.decode(src.read_bytes(),'highpass=f=65',90))
    # Score windows using activity, dynamic range, clipping, and quiet edges.
    cap=int(S*c['refSec'])
    bestpart=None
    for start in list(range(0,max(1,len(x)-cap+1),S//2))+[max(0,len(x)-cap)]:
     part=x[start:start+cap]
     if len(part)<.6*S:continue
     z=part[:len(part)//480*480].reshape(-1,480)
     rr=np.sqrt((z*z).mean(1)+1e-10)
     act=(rr>np.percentile(rr,97)*.09).mean()
     val=1-abs(.75-act)+.16*min(1,len(part)/cap)-5*(abs(part)>.99).mean()-.15*min(1,rms(part[-900:])/rms(part))
     if bestpart is None or val>bestpart[0]:bestpart=(val,part.copy(),j)
    if bestpart:best.append(bestpart)
    else:bad.append(j+1)
   except ValueError:bad.append(j+1)
  if not best:raise ValueError('素材中没有清晰人声，请检查文件或换一段录音')
  sel=sorted(best,key=lambda z:-z[0])[:min(len(best),int(c['refSec']//2.35))]
  parts=[];used=[];remain=int(c['refSec']*S)
  for k,(_,x,j) in enumerate(sorted(sel,key=lambda z:len(z[1]))):
   maxlen=remain//(len(sel)-k)
   if len(x)>maxlen:
    edges=range(int(.77*maxlen),maxlen-200,240)
    n=min(edges,key=lambda m:rms(x[m-150:m+150]))
    x=x[:n]
   if len(x)<1000:continue
   x=x*min(.85/max(1e-6,max(abs(x))),.13/rms(x))
   x[:160]*=np.linspace(0,1,160);x[-260:]*=np.linspace(1,0,260)
   parts.extend([x,np.zeros(2400,dtype='f')]);remain-=len(x)+2400;used.append(j+1)
  x=np.concatenate(parts[:-1])
  if len(x)<1.65*S:raise ValueError('有效人声不足 1.65 秒，请补充几条同一人的清晰素材')
  self.ff(x,['-c:a','pcm_s16le',str(self.tmp/'ref.wav')])
  if analysis:return recs.refprint(self.tmp/'ref.wav')
  try:self.voiceprint=recs.refprint(self.tmp/'ref.wav')
  except Exception:self.write('参考特征提取失败，完成后可手动指定音频分析')
  self.progress('离线转写参考声音',14)
  preset=VOICES.get(ids[0]) if len(ids)==1 else None
  full=preset and preset['dur']<=c['refSec']+.02
  trans=self.o.get('transcript','').strip() or (preset['transcript'] if full else asr(x))
  if not re.search(r'\w',trans) or len(trans)>450:raise ValueError('没有识别出参考台词，请换清晰人声或手填相应片段的台词')
  (self.tmp/'ref.txt').write_text(trans,encoding='utf8')
  key=ids[0] if len(ids)==1 and (preset or ids[0] in STUDIES) else None
  return dict(seconds=round(len(x)/S,2),used=used,skipped=bad,text=trans,preset=key)
 def infer(self,c,sty,line,ref,seed,j):
  e=c['engine'];wav=self.tmp/'take.wav'
  if wav.exists():wav.unlink()
  voice=str(self.tmp/'ref.wav')
  size=len(re.sub(r'\W','',line))
  phrase=line
  if sty['mood'] in ('soft','story'):phrase=phrase.replace('：“','，').replace('……”','。”')
  if e in ('B','V'):
   folder='omni_cpu' if c['device']=='cpu' else 'omni'
   cmd=['tools/'+folder+'/omnivoice-tts-windows-x86_64.exe','--model','models/'+B[0],'--codec','models/'+B[1],'--lang','zh','--steps',str(c['steps']),'--seed',str(seed),'--ref-wav',voice,'--ref-text',str(self.tmp/'ref.txt'),'--chunk-duration','0','--format','wav24','-o',str(wav),'--no-preprocess-prompt']
   if e=='V':
    cmd.remove('--no-preprocess-prompt')
    if not ref['used']:
     a=cmd.index('--ref-wav');del cmd[a:a+4]
     words=[{'m':'male','f':'female'}.get(c['gender']),{'baby':'child','child':'child','teen':'teenager','adult':'young adult','senior':'elderly'}.get(c['age'])]
     if any(words):cmd+=['--instruct',', '.join(w for w in words if w)]
   elif size>=5:
    # Try natural timing and nearby speaking rates on subsequent passes.
    factor=(1.,None,.92,1.08)[j%4] if c['untilTarget'] else 1.
    if factor:
     length=(size/4.65+max(0,len(line)-size)*.17)*factor
     cmd+=['--duration',str(round(max(1.45,min(18,length)),2))]
   log=self.run(cmd,phrase.encode('utf8'),True,1500)
   if not re.search(r'(?:across |MaskGIT, )'+str(c['steps'])+r' steps',log):raise ValueError('OmniVoice 未确认所选步数')
  else:
   fam=('voxcpm2' if c['large'] else 'voxcpm1') if e=='A' else 'qwen3_tts'
   cmd=[CLI,'--task','tts','--family',fam,'--model','models/'+c['model'],'--backend',c['device'],'--threads',str(c['threads']),'--text',phrase,'--voice-ref',voice,'--reference-text',ref['text'],'--seed',str(seed),'--out',str(wav),'--metrics']
   if e=='H':
    cmd[2]='clon';cmd[4]='higgs_audio_tts'
    cmd+=['--max-tokens',str(c['tokens']),'--temperature',str(goal.temperature(c['temp'],j)),'--top-k','30','--top-p','.8','--session-option','higgs_audio_tts.reference_cache_slots=0','--session-option','higgs_audio_tts.weight_type=q8_0']
   elif e=='A':cmd+=['--num-inference-steps',str(c['steps'])]
   else:cmd+=['--language','zh','--max-tokens',str(c['tokens']),'--temperature',str(goal.temperature(c['temp'],j))]
   log=self.run(cmd,engine=True,timeout=1800)
  if not wav.is_file():raise ValueError('引擎未写出音频')
  raw=self.decode(wav.read_bytes(),'highpass=f=62')
  x,_=speech(raw)
  if not np.all(np.isfinite(x)):raise ValueError('合成结果异常，请降低档位再试')
  heard=asr(x)
  s=score(line,heard)
  useful=min(1.,len(x)/S/max(1,size/6.))
  return x,dict(heard=heard,match=s,seed=seed,quality=round(s*.94+.06*useful,4))
 def process(self,x,sty):
  ratio=2**(sty['semitones']/12)
  filt='asetrate=%d,aresample=24000,atempo=%.5f'%(round(S*ratio),sty['pace']/ratio)
  if sty['soften']:filt+=',lowpass=f='+str(9200-1100*sty['soften'])
  filt+=',loudnorm=I=-19:TP=-2.0:LRA=9,aresample=24000'
  y=self.decode(np.pad(x,(1500,2500)),filt)
  if not np.all(np.isfinite(y)) or max(abs(y))<.001:raise ValueError('合成片段电平异常')
  y[:160]*=np.linspace(0,1,160);y[-240:]*=np.linspace(1,0,240)
  return y
 def evaluate_voice(self,y):
  if self.extractor is None:return None
  # Use the same sample rate conversion as the final WAV analysis.
  samples=np.frombuffer(self.ff(y,['-ar','16000','-f','f32le','pipe:1']),dtype='<f4')
  try:return recs.similarity(self.anchor,recs.embed(self.extractor,samples))
  except ValueError:return None
 def spectra(self,y):
  # Match long-term spectral colour, never mix reference speech into the output.
  if len(y)<S*2:return {}
  frames=np.lib.stride_tricks.sliding_window_view(y,1024)[::240]
  amplitude=abs(np.fft.rfft(frames*np.hanning(1024)))
  power=np.sum(amplitude**2,axis=1)
  voiced=amplitude[power>np.percentile(power,95)*.004]
  if len(voiced)<100:return {}
  return {k:20*np.log10(np.maximum(v,1.e-6)) for k,v in (
   ('中位',np.median(voiced,axis=0)),('均方根',np.sqrt(np.mean(voiced**2,axis=0))))}
 def balance(self,y):
  initial=self.evaluate_voice(y)
  best=(y,initial,'原始')
  if initial is None or not self.spectrum:return best
  specs=self.spectra(y)
  for name,a in specs.items():
   self.check()
   diff=self.spectrum[name]-a
   # Smooth over about 280 Hz and cap per-band adjustment at 5 dB.
   curve=np.convolve(np.pad(diff-np.median(diff[9:285]),(6,6),mode='edge'),np.hanning(13)/6,mode='valid')
   db=np.clip(curve,-5.,5.);db[330:]=0;db[:3]=0
   filt=np.fft.fftshift(np.fft.irfft(10**(db/20)))*np.hanning(1024)
   adjusted=np.convolve(y,filt,mode='same').astype('float32')
   adjusted*=min(rms(y)/rms(adjusted),.85/max(1.e-6,np.max(abs(adjusted))))
   score2=self.evaluate_voice(adjusted)
   if score2 is not None and score2>best[1] and score2>=initial+.15:best=(adjusted,score2,name+'均衡')
  return best
 def clip(self,i):
  return self.tmp/('%04d.pcm'%i)
 def stop_retry(self):
  if self.keep.is_set():return 'kept'
  if time.monotonic()-self.last_seen>180:return 'disconnected'
 def optimize(self,c,planned,parts,mix,candidate,store_clip):
  # Each pass works only on segments that failed the most recent audio review.
  rounds=1
  failure=False
  duration,report=mix()
  reason='unavailable'
  while report:
   self.check()
   pending=goal.review(report,planned)
   scores=[p['score'] for p in report['parts']]
   self.status.update(bestScore=report['score'],pending=len(pending),scope=len(planned))
   self.write('第 %d 轮 · 成品均分 %.2f%% · 本次范围已达标 %d / %d 段'%(rounds,report['score'],len(planned)-len(pending),len(planned)))
   if not pending:
    reason='reached' if not goal.review(report,range(len(parts))) else 'scope'
    break
   if not c['untilTarget']:
    reason='limit';break
   if failure:
    reason='interrupted';break
   stop=self.stop_retry()
   if stop:
    reason=stop;break
   rounds+=1
   self.status.update(round=rounds)
   backups={}
   for i in pending:
    self.check()
    if self.stop_retry():break
    score=scores[i]
    mark='未评分' if score is None else '%.2f%%'%score
    self.progress('第 %d 轮 · 第 %d 段 %s，继续优化'%(rounds,i+1,mark),90,index=i+1)
    try:y,take=candidate(i,parts[i]['text'],rounds-1,1)
    except (ValueError,OSError,RuntimeError,sp.SubprocessError) as err:
     self.write('第 %d 段 · 重试中断，保留已复核的候选 · %s'%(i+1,str(err)[:150]))
     failure=True
     break
    if not goal.eligible(take,parts[i],score):
     self.write('第 %d 段 · 未改善声线或台词质量，保留上一版'%(i+1))
     continue
    backups[i]=parts[i]
    self.clip(i).replace(self.clip(i).with_suffix('.bak'))
    parts[i]=store_clip(i,y,[take],0)
    parts[i]['attempt']=rounds
   if not backups:continue
   new_duration,trial=mix()
   # Only commit gains verified after encoding and joining. A failed review
   # must never overwrite the last verified version.
   rejected=[i for i in backups if not trial or trial['parts'][i]['score'] is None
             or scores[i] is not None and trial['parts'][i]['score']<=scores[i]]
   for i in rejected:
    self.clip(i).with_suffix('.bak').replace(self.clip(i))
    parts[i]=backups[i]
    self.write('第 %d 段 · 成品复核未改善，已恢复上一版'%(i+1))
   duration,report=mix() if rejected else (new_duration,trial)
   if not trial:break
  outcome=goal.summary(report,len(parts),rounds,reason) if c['fidelity'] else None
  if outcome:
   label={'reached':'全部段落达到 90%','scope':'本次重做段已达标，其他段落未全部达标','interrupted':'重试出错，已保留最佳','kept':'已按要求保留最佳','limit':'已到候选上限','unavailable':'复核未完成','disconnected':'工作台连接中断，已保留最佳'}[reason]
   self.write('%s · 低于 90%% 的有 %d 段，未评分 %d 段'%(label,len(outcome['below']),len(outcome['unrated'])))
  return duration,report,outcome
 def render(self):
  o=self.o;hw=info();c=config(o,hw)
  self.write('启动本机任务')
  self.check()
  text=o.get('text','').strip()
  title=re.sub(r'[\x00-\x1f]','',str(o.get('title','')))[:60].strip() or '未命名作品'
  mode=choose(o,'mode',['full','preview','redo','refine'])
  previous=None
  if mode in ('redo','refine'):
   previous=recs.find(valid(o.get('previous')))
   saved=read(previous/'记录.json')
   previous_audio=outputs.audio(previous)
   if text!=saved['text']:raise ValueError('文稿有改动，请重新生成全文')
   lines=[v['text'] for v in saved['parts']]
   if mode=='refine':
    orig=recs.REFS/(saved['id']+'.json')
    if not orig.is_file():raise ValueError('缺少生成时的原声特征，无法优化低分段')
    source=read(orig)
    baseline=recs.measure(saved,previous_audio,source,False,recs.speaker())
    planned=[i for i,p in enumerate(baseline['parts']) if p['score'] is not None and p['score']<goal.TARGET]
    if not planned:raise ValueError('所有可测段落都已达到 90%，无需优化')
    c.update(refSec=saved['config']['refSec'])
   else:planned=[number(o,'index',0,len(lines)-1,0,int)]
   if any(len(lines[i])>c['limit']+1 for i in planned):raise ValueError('这段超过当前档位的长度，请切换回原档位或选择更高档')
  else:
   lines=segments(text,number(o,'compareLimit',16,22,22,int) if mode=='preview' and o.get('compare') else c['limit'])
   if mode=='preview':lines=lines[:1]
   planned=list(range(len(lines)))
  self.status.update(untilTarget=c['untilTarget'],round=1,total=len(lines),engine=c['engine'],level=c['level'],device=c['device'])
  result=self.tmp/'result';result.mkdir()
  est=recs.estimate(c,[lines[i] for i in planned],len(o.get('ids') or []))
  self.rc.update(title=title,estimate=est,config=c)
  formats=outputs.FORMATS[c['format']]
  self.write(outputs.PRIORITIES[c['priority']]+' · '+' + '.join(k.upper() for k in formats)+(' · SRT 字幕' if c['subtitles'] else ' · 无字幕'))
  prefix='首轮预计' if c['untilTarget'] else '预计'
  self.write(f"{prefix} {recs.duration(est['seconds'])}（{recs.duration(est['low'])} – {recs.duration(est['high'])}） · {c['engine']} · {c['device'].upper()} · {c['profile']} · {est['segments']} 段 · {est['calls']} 次推理")
  self.write(c['model']+' · '+(str(c['steps'])+' 步' if c['steps'] else '生成上限 '+str(c['tokens'])+' Token · 温度 '+str(c['temp'])))
  if not self.base.is_dir():raise ValueError('生成目录不可用，请重新设置')
  if hw['freeGB']<.7 or shutil.disk_usage(self.base).free<700000000:raise ValueError('磁盘空间不足，请预留至少 1 GB')
  if c['engine']=='H' and c['device']=='cpu' and hw['free']<13.2:raise ValueError('Higgs 4B 的 CPU 模式在这台电脑上峰值约 12.7 GiB，请至少留出 13.2 GiB 空闲内存，或改用 B / V')
  if hw['free']<1.65 or c['large'] and hw['free']<4.5:raise ValueError('可用内存偏低，请降低档位或关闭大型程序')
  if not o.get('ids') and c['engine']=='V':
   ref=dict(seconds=0,used=[],skipped=[],text='未提供原声，使用 VoiceStudio 声音设计')
  else:ref=self.reference(c)
  self.progress('声线已准备好',17,reference=ref)
  sty=style(c,text);parts=[]
  self.extractor=None;self.spectrum={}
  if self.voiceprint and c['fidelity']:
   try:
    self.anchor=np.asarray(self.voiceprint['vector'],dtype='float64')
    self.extractor=recs.speaker()
   except Exception:self.write('本次无法加载声线分析，使用台词匹配度择优')
   if self.extractor:
    if c['priority']=='similarity' and not sty['soften'] and not sty['semitones'] and VOICES.get(ref['preset'],{}).get('age')!='历史':
     self.spectrum=self.spectra(self.decode((self.tmp/'ref.wav').read_bytes()))
    self.write(outputs.PRIORITIES[c['priority']]+' · 逐段复核声线 · '+('持续重试低分段，可点保留最佳结束' if c['untilTarget'] else '每段最多 %d 次'%c['takes']))
  if c['fidelity'] and ref['used']:
   self.write('实际语速 %.2f × · 音高变化 %+.2f 半音 · 参考 %.2f 秒'%(sty['pace'],sty['semitones'],ref['seconds']))
  if mode=='refine':
   if not self.extractor or self.voiceprint['digest']!=source['digest']:raise ValueError('原声与历史记录不一致，请按原顺序重新选择生成时的同一组素材')
   self.write('保留已达标音频，仅优化第 '+'、'.join(str(i+1) for i in planned)+' 段')
  positions={k:i for i,k in enumerate(planned)}
  def candidate(i,line,j,fraction):
   seed=1+(c['seed']-1+i*71+j)%2147483646
   try:
    x,take=self.infer(c,sty,line,ref,seed,j)
   except ValueError as err:
    if c['device']!='vulkan' or o.get('device','auto')!='auto' or not str(err).startswith('合成失败') or mem()[1]<(13.2 if c['engine']=='H' else 5.5 if c['large'] else 2.5):raise
    c.update(device='cpu',fallback=True)
    self.progress('显卡运行失败，已切至 CPU',18+72*fraction,device='cpu')
    x,take=self.infer(c,sty,line,ref,seed,j)
   self.check()
   y=self.process(x,sty)
   y,tone_score,colour=self.balance(y)
   take.update(voice=tone_score,eq=colour)
   self.write('第 %d 段 · 候选 %d · 转写匹配 %.1f%%'%(i+1,j+1,take['match']*100)+(' · 声线 %.2f%%'%tone_score if tone_score is not None else '')+(' · '+colour if colour!='原始' else '')+' · 种子 '+str(seed))
   return y,take
  def store_clip(i,y,attempts,win):
   chosen=attempts[win]
   self.clip(i).write_bytes(self.ff(y,['-c:a','pcm_s24le','-f','s24le','pipe:1']))
   return dict(text=lines[i],length=len(y),heard=chosen['heard'],match=chosen['match'],quality=chosen['quality'],seed=chosen['seed'],engine=c['engine'],options=attempts,selected=win+1,gap=sty['gap'])
  # Decode once before slicing. Seeking separately can misalign MP3 frames.
  previous_pcm=self.tmp/'previous.raw'
  def original(i):
   if not previous_pcm.exists():
    self.run([FF,'-v','error','-nostdin','-i',str(previous_audio),'-ar',str(S),'-ac','1','-f','s24le',str(previous_pcm)],timeout=500)
   old=saved['parts'][i]
   with previous_pcm.open('rb') as stream:
    stream.seek(old['sample']*3)
    buf=stream.read(old['length']*3)
   if len(buf)!=old['length']*3:raise ValueError('旧版分段长度不匹配')
   return buf
  def reuse(i,f):
   old=saved['parts'][i]
   f.write_bytes(original(i))
   parts.append(dict(old))
  for i,line in enumerate(lines):
   f=self.clip(i)
   if i not in positions:
    reuse(i,f);continue
   attempts=[];takes=[];prior=None
   if mode=='refine' and self.spectrum:
    old=saved['parts'][i]
    if not old.get('balanced') and not any(t.get('eq') for t in old.get('options',[])):
     buf=self.run([FF,'-v','error','-f','s24le','-ar',str(S),'-ac','1','-i','pipe:0','-f','f32le','pipe:1'],original(i))
     y0,sc,colour=self.balance(np.frombuffer(buf,dtype='<f4'))
     if colour!='原始' and sc>baseline['parts'][i]['score']+.15:
      prior=(y0,sc,colour)
      self.write('第 %d 段 · 原版音色均衡候选 %.2f%%'%(i+1,sc))
   for j in range(c['takes']):
    fraction=(positions[i]+j/c['takes'])/len(planned)
    label='首轮 · 第 %s / %s 段'%(i+1,len(lines)) if c['untilTarget'] else '合成第 %s / %s 段 · 候选 %s / %s'%(i+1,len(lines),j+1,c['takes'])
    self.progress(label,18+72*fraction,index=i+1)
    y,take=candidate(i,line,j,fraction)
    attempts.append(take);takes.append(y)
    if goal.ready(take):break
   win=goal.select(attempts)
   if mode=='refine':
    pool=goal.pool(attempts)
    oldscore=baseline['parts'][i]['score'];oldmatch=saved['parts'][i]['match']
    improved=[k for k in pool if attempts[k]['match']>=oldmatch and attempts[k]['voice']>oldscore]
    if prior and (not improved or max(attempts[k]['voice'] for k in improved)<prior[1]):
     f.write_bytes(self.ff(prior[0],['-c:a','pcm_s24le','-f','s24le','pipe:1']))
     parts.append(dict(saved['parts'][i],length=len(prior[0]),balanced=prior[2]))
     self.write('第 %d 段 · 采用原版音色均衡候选'%(i+1))
     del takes;continue
    if not improved:
     self.write('第 %d 段 · 未找到更可靠的候选，保留上版音频'%(i+1))
     reuse(i,f);del takes;continue
    win=max(improved,key=lambda k:attempts[k]['voice'])
   chosen=attempts[win];y=takes[win]
   self.write('第 %d 段 · 采用候选 %d'%(i+1,win+1)+(' · 声线 %.2f%%'%chosen['voice'] if chosen['voice'] is not None else ''))
   del takes
   parts.append(store_clip(i,y,attempts,win))
  raw=self.tmp/'mix.raw'
  inputs=[FF,'-v','error','-f','s24le','-ar','24000','-ac','1','-i',str(raw)]
  phases=[p['sample']%12 for p in saved['parts']] if previous else []
  def encode(ext):
   target=self.tmp/('out.'+ext)
   tags=['-metadata','artist=AI narration - Shengyu','-metadata','title='+title+' (AI)']
   self.run(inputs+outputs.encoder(ext,c['bitrate'])+tags+[str(target)],timeout=500)
   target.replace(result/outputs.FILES[ext])
  def mix():
   self.progress('合并片段 · '+formats[0].upper(),92)
   with raw.open('wb') as stream:
    stream.write(bytes(3*3600))
    for i,row in enumerate(parts):
     f=self.clip(i)
     a=stream.tell()//3
     # Keep unchanged segments at the same resampling and timecode phase.
     if i==len(phases):phases.append(a%12)
     pad=(phases[i]-a)%12
     if pad:stream.write(bytes(3*pad));a+=pad
     with f.open('rb') as source:shutil.copyfileobj(source,stream)
     b=stream.tell()//3
     row.update(sample=a,start=round(a/S,4),end=round(b/S,4))
     stream.write(bytes(3*round((row['gap'] if i<len(parts)-1 else .38)*S)))
    duration=stream.tell()/3/S
   encode(formats[0])
   if self.extractor is None:return duration,None
   self.progress('逐段复核成品 '+formats[0].upper(),94)
   try:
    report=recs.measure(dict(id=self.id,parts=parts),outputs.audio(result),self.voiceprint,False,self.extractor)
    return duration,report
   except (ValueError,OSError,RuntimeError,sp.SubprocessError):
    self.write('声线复核不可用，请检查参考素材、分析模型与生成音频')
    return duration,None

  duration,report,outcome=self.optimize(c,planned,parts,mix,candidate,store_clip)
  for ext in formats[1:]:
   self.progress('导出 '+ext.upper(),96)
   encode(ext)
  if c['subtitles']:
   self.progress('按最终分段写入 SRT 字幕',97)
   (result/'字幕.srt').write_text(outputs.subtitles(parts,S),encoding='utf-8-sig')
  met=dict(seconds=round(time.monotonic()-self.start,2),engineSec=round(self.engine_time,2),callCount=self.calls,ram=self.status['ram'],gpu=self.status['gpu'],calls=self.perfs)
  d=dict(id=self.id,title=title,mode=mode,text=text,config=c,style=sty,parts=parts,ref=ref,hardware=hw,metrics=met,created=datetime.now().strftime('%Y-%m-%d %H:%M:%S'),duration=round(duration,3),ai=True,previous=o.get('previous') if previous else None)
  self.progress('写入生成目录',98)
  d.update(exports=outputs.files(result)+['json'],estimate=est,hasRef=bool(self.voiceprint),version='1.2')
  if outcome:d['voiceGoal']=outcome
  if report:d['voiceScore']=report['score']
  if mode=='refine':
   if not report:raise ValueError('无法复核优化版本，原作已保留')
   if any(report['parts'][i]['score'] is None or report['parts'][i]['score']<baseline['parts'][i]['score'] for i in planned):raise ValueError('复核中出现低于原版的段落，已保留原作')
   self.write("优化前 %.2f%% · 优化后 %.2f%%"%(baseline['score'],report['score']))
  dest=self.base/self.id
  stage=self.base/('.shengyu-'+self.id)
  stage.mkdir()
  try:
   for f in result.iterdir():shutil.copyfile(f,stage/f.name)
   self.check()
   met['seconds']=round(time.monotonic()-self.start,2)
   self.rc.update(voiceGoal=outcome,duration=d['duration'],seconds=met['seconds'],ended=recs.now(),state='done',message='作品已保存',config=c)
   self.rc['events'].append(dict(time=self.rc['ended'],at=met['seconds'],message='生成完成 · 共 '+recs.duration(met['seconds'])+' · 音频 '+recs.duration(d['duration'])))
   d['events']=self.rc['events']
   dump(stage/'记录.json',d)
   (stage/'生成日志.txt').write_text(recs.textlog(self.rc),encoding='utf-8-sig')
   if self.voiceprint:recs.put(recs.REFS/(self.id+'.json'),self.voiceprint)
   if report:recs.put(recs.ANALYSIS/(self.id+'.json'),report)
   stage.rename(dest)
   recs.put(recs.trackfile(self.id),self.rc)
  finally:
   if stage.is_dir() and not stage.is_symlink():shutil.rmtree(stage,ignore_errors=True)
  return d
 def launch(self):
  try:
   d=self.render()
   self.status.update(state='done',progress=100,msg='作品已保存',result=d,events=d['events'][-120:])
  except Stop:self.finalize('cancelled','已取消，原作品未改动')
  except Exception as e:
   import traceback
   traceback.print_exc()
   self.finalize('error',str(e)[:520] or '处理失败，请检查素材和参数')
  finally:
   if self.tmp.parent==W and not self.tmp.is_symlink():shutil.rmtree(self.tmp,ignore_errors=True)
