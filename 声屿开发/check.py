import engine as e
from pathlib import Path
import sys,json,time
e.LIB=Path('../声屿开发/测试成品')
e.LIB.mkdir(exist_ok=True)
print(e.info())
for key in sys.argv[1:]:
 k=key.split('-')
 cfg=dict(text='清晨，海面上升起一层薄雾。',title='测试'+key,engine=k[0],tier=int(k[1]),ids=['demo'],steps=int(k[2]),takes=0,device=k[3] if len(k)>3 else 'auto')
 if cfg['engine']=='B' and cfg['tier']==32:cfg['text']+='\n\n晚安，愿你有个好梦。'
 j=e.Job(cfg)
 j.launch()
 print(key,j.id,j.status['state'],j.status['msg'],j.status.get('ram'),j.status.get('gpu'),round(time.monotonic()-j.start,2),[(p['heard'],p['match']) for p in j.status.get('result',{}).get('parts',[])],flush=True)
