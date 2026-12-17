import engine as e,records as r
from pathlib import Path
import sys,time,traceback
p=(Path(__file__).resolve().parent/'验收11')
r.DEFAULT=p/'导出';r.SETTINGS=p/'设置.json';r.ANALYSIS=p/'分析';r.TASKS=p/'任务';r.REFS=p/'声线'
for d in [r.DEFAULT,r.TASKS,r.ANALYSIS,r.REFS]:d.mkdir(exist_ok=True)
for key in sys.argv[1:]:
 opt=dict(engine=key[0],seed=1778,title='测试 '+key,text='夜晚，海边的灯塔亮了。',ids=[] if key=='V0' else ['demo'],gender='f' if key=='V0' else 'auto')
 j=e.Job(opt)
 print(key,j.id,e.info(),flush=True)
 j.launch()
 print(key,j.status['state'],j.status['msg'],j.status.get('ram'),flush=True)
 if j.status['state']=='done':
  d=j.status['result']
  print(d['estimate'],d['metrics'],d['parts'][0]['heard'],flush=True)
  if opt['ids']:print(r.analyze(j.id),flush=True)
print('end',len(r.history()))
