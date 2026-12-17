'use strict';
const $=id=>document.getElementById(id), all=s=>[...document.querySelectorAll(s)], txt=(id,val)=>$(id).textContent=val;
const paths={wave:'M2 10v4m4-9v14M10 2v20m4-15v10m4-13v16m4-10v4',close:'m5 5 14 14M19 5 5 19',file:'M5 3h10l4 4v14H5z M14 3v5h5 M8 12h8m-8 4h6',plus:'M5 12h14M12 5v14',pen:'m4 16 12-12q2-2 4 0t0 4L8 20l-5 1z M14 6l4 4',sliders:'M4 6h6m5 0h5M4 17h2m6 0h8M10 6a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0 M6 17a3 3 0 1 0 6 0 3 3 0 1 0-6 0',reset:'M4 10a8 8 0 1 1 1 7M4 5v5h5',upload:'M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5',folder:'M2 7V5h8l3 3h9v12H2V7M2 11h20',clear:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',play:'M7 4v16l13-8Z',pause:'M8 5v14M16 5v14',listen:'M3 13v-2a9 9 0 0 1 18 0v2M3 12h4v8H5a2 2 0 0 1-2-2zM21 12h-4v8h2a2 2 0 0 0 2-2z',spark:'M10 3q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9M19 2v6m-3-3h6',download:'M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5'};
function icon(k){return '<svg viewBox="0 0 24 24" aria-hidden="true" width="17" height="17" fill="none" stroke="currentColor" stroke-width="'+(k==='pause'?3:1.8)+'" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[k]+'"/></svg>'}
all('[data-ico]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.ico)));
function el(tag,value='',cls=''){const e=document.createElement(tag);e.className=cls;e.textContent=value;return e}
function button(v,func,cls='text',i=''){const b=el('button',v,cls);if(i)b.insertAdjacentHTML('afterbegin',icon(i));b.onclick=()=>attempt(func);return b}
function toast(s){clearTimeout(toast.t);txt('toast',s);$('toast').hidden=false;toast.t=setTimeout(()=>$('toast').hidden=true,5100)}
async function attempt(fn){try{return await fn()}catch(e){toast(e.message||String(e))}}
function on(id,fn){$(id).onclick=()=>attempt(fn)}
function modal(title,content,markup=false){txt('dialogTitle',title);if(markup)$('inner').innerHTML=content;else $('inner').textContent=content;$('dialog').showModal()}
on('dismiss',()=>$('dialog').close());
const pagefile=location.protocol==='file:', names={A:'VoxCPM',B:'OmniVoice',C:'Qwen3-TTS',H:'Higgs TTS 3',V:'VoiceStudio'};
let normalSteps=96,fastSteps=16,comparing=false,variants=[],priority='similarity';
const priorityNames={similarity:'相似度优先',original:'原声优先',speed:'速度优先'};
const formatNames={mp3:'MP3',wav:'WAV',flac:'FLAC',both:'MP3 + WAV'};
let api='',token='',hw=null,clips=[],busy=false,job='',engine='B',level=0,tokenLimit=0,current=null,tab='studio',refplayer=null,clipUrl='',mixUrl='',stopAt=0,wave=[];
const base='shengyu_v1', a=$('audio');
const {profiles,voices:stock,studies}=window.studioData,voices=[...stock,...studies];
const table='<div class="scrollTable"><table><tr><th>档位</th><th>A</th><th>C</th><th>参考</th><th>按档候选</th><th>建议内存</th></tr>'+profiles.map((p,i)=>'<tr><td>'+p.name+'</td><td>'+(i<2?'0.5B':'2B')+'</td><td>'+(i<3?'0.6B':'1.7B')+'</td><td>'+p.sec+' 秒</td><td>≤ '+p.takes+'</td><td>'+p.ram+' GB</td></tr>').join('')+'</table></div><p>同一档位下，B 和 V 使用 OmniVoice Q8，H 使用 Higgs 4B。档位还会调整分段长度。相似度优先默认持续至 90%，原声优先按档位分配候选，速度优先只生成一次。H 的 CPU 模式建议 32 GB 内存，至少预留 13.2 GiB 可用内存。</p>';
profiles.forEach((p,i)=>{const b=el('button',p.name);b.dataset.val=i+1;b.append(el('small'));$('tier').append(b)});
function mapped(x){return x.level??({8:1,16:3,32:5}[x.tier]||0)}
function levelName(x){return x.profile||(x.tier?x.tier+' GB（旧版）':'')}
const forms={
 age:['年龄','auto 跟随素材','baby 幼儿','child 儿童','teen 少年','adult 成年','senior 长者'],
 gender:['性别','auto 跟随素材','m 偏男声','f 偏女声'],
 tone:['语气','auto 自动判断','natural 自然','soft 温柔','story 讲故事','calm 沉稳','bright 明快'],
 speed:['语速','0 自动判断',...Array.from({length:18},(_,i)=>{const n=(.65+i*.05).toFixed(2);return n+' '+n+' ×'})],
 pause:['停顿','-1 自动','0 无额外间隔','0.2 0.2 秒','0.4 0.4 秒','0.6 0.6 秒','0.8 0.8 秒','1 1 秒','1.5 1.5 秒','2 2 秒'],
 pitch:['音高','0 跟随风格',...[-4,-3,-2,-1,1,2,3,4].map(x=>x+' '+(x>0?'+':'')+x+' 半音')],
 milk:['奶气','0 自动','1 轻微','2 适中','3 明显'],
 takes:['候选','0 持续至 90%',...Array.from({length:5},(_,i)=>(i+1)+' 最多 '+(i+1)+' 条')],
 device:['设备','auto 自动匹配','cpu 仅 CPU','vulkan Vulkan 显卡'],seed:['种子']};
Object.entries(forms).forEach(([id,[label,...items]],i)=>{
 const wrap=el('label',label),node=el(items.length?'select':'input');node.id=id;
 if(items.length)for(const item of items){const idx=item.indexOf(' ');node.add(new Option(item.slice(idx+1),item.slice(0,idx)))}
 else{node.type='number';node.min='0';node.max='2147000000';node.placeholder='随机'}
 if(id==='takes'){$('takesLabel').append(node);return}
 wrap.append(node);$(i<4?'style':'advanced').append(wrap)
});
function options(){
 const v={engine,level,tokens:tokenLimit,priority,format:$('format').value,bitrate:Number($('bitrate').value),subtitles:$('subtitles').checked,steps:priority==='speed'?fastSteps:normalSteps,normalSteps,fastSteps,temp:Number($('temp').value)};
 for(const k of Object.keys(forms))v[k]=['pause','speed','seed','takes','milk','pitch'].includes(k)?Number($(k).value):$(k).value;
 return v
}
function setOpts(v={}){
 if(v.requestedTakes!=null||v.untilTarget)v={...v,takes:v.requestedTakes??0};
 priority=Object.hasOwn(priorityNames,v.priority)?v.priority:v.fidelity===false?'speed':'similarity';
 $('format').value=formatNames[v.format]?v.format:'mp3';
 $('bitrate').value=[96,128,160].includes(v.bitrate)?v.bitrate:128;
 $('subtitles').checked=v.subtitles===true;
 engine=names[v.engine]?v.engine:'B';level=[1,2,3,4,5].includes(mapped(v))?mapped(v):0;
 tokenLimit=v.tokens||0;
 normalSteps=v.normalSteps||(priority==='speed'?96:v.steps)||96;fastSteps=v.fastSteps||(priority==='speed'?Math.min(16,v.steps||16):16);$('temp').value=v.temp||.8;
 for(const k of Object.keys(forms)){
  const field=$(k);
  if(k==='seed')field.value=v.seed||'';
  else{field.selectedIndex=0;const opt=[...field.options].find(o=>o.value===String(v[k])||(typeof v[k]==='number'&&Number(o.value)===v[k]));if(opt)field.value=opt.value}
 }
 update()
}
function update(){
 const activeLevel=level||hw?.level||3,p=profiles[activeLevel-1];
 for(const id of ['engine','tier','priority'])for(const b of all('#'+id+' button')){
  const yes=b.dataset.val===String(id==='engine'?engine:id==='priority'?priority:activeLevel);
  if(id==='tier'){
   const n=+b.dataset.val,row=profiles[n-1];
   const label=engine==='A'?(n>=3?'2B':'0.5B'):engine==='C'?(n>=4?'1.7B':'0.6B'):engine==='H'?row.hLength+' 字/段':'参考 '+row.sec+' 秒';
   b.querySelector('small').textContent=label;
   b.title=row.name+' · '+(engine==='H'?row.hLength:row.length)+' 字/段 · 参考 '+row.sec+' 秒 · 建议内存 '+(engine==='H'?32:row.ram)+' GB';
  }
  b.classList.toggle('selected',yes);b.setAttribute('aria-pressed',yes)
 }
 const tempMode=['C','H'].includes(engine),h=engine==='H',v=engine==='V',design=v&&!clips.length;
 const cfg=options(),len=$('text').value.length;
 const fast=priority==='speed',original=priority==='original';
 $('stepsBox').hidden=tempMode;$('tempBox').hidden=!tempMode;
 $('presets').hidden=fast;
 $('steps').max=$('stepsN').max=fast?16:128;
 $('steps').value=$('stepsN').value=fast?Math.min(16,cfg.steps):cfg.steps;
 $('provider').hidden=!v&&!h;
 txt('provider',v?'VoiceStudio · 自动定时，清空素材可设计新声线。':'Powered by Boson AI Higgs Audio · 4B');
 txt('tempN',Number($('temp').value).toFixed(2));
 $('tokensN').value=$('tokens').value=tokenLimit||(h?420:p.tokens);
 $('resetTokens').textContent=tokenLimit?'恢复推荐':'跟随档位';
 for(const b of all('#presets button'))b.setAttribute('aria-pressed',+b.dataset.n===cfg.steps);
 $('autoLevel').setAttribute('aria-pressed',!level);
 const size=engine==='A'?(activeLevel>=3?'2B':'0.5B'):h?'4B':['B','V'].includes(engine)?'Q8':activeLevel>=4?'1.7B':'0.6B';
 const needs=h?9.5:['B','V'].includes(engine)?1.85:size==='2B'?4.1:size==='1.7B'?4.35:2.8;
 const dev=cfg.device==='auto'?hw?(hw.freeV>=needs?'Vulkan':'CPU'):'待检测':cfg.device.toUpperCase();
 const wanted=h?32:p.ram,num=fast?1:cfg.takes||(design?1:p.takes),continuous=!design&&priority==='similarity'&&!cfg.takes;
 $('takesLabel').hidden=fast;
 $('takes').options[0].textContent=design?'自动 · 1 条':original?'跟随档位':'持续至 90%';
 txt('etaLabel',continuous?'首轮预计用时':'预计生成用时');
 txt('strategy',names[engine]+' '+size+'  ·  '+dev+'  ·  '+(h?p.hLength:p.length)+' 字/段  ·  '+(continuous?'逐段 ≥ 90%':'最多 '+num+' 候选'));
 const warn=!!hw&&(hw.ram<wanted-1||h&&dev==='CPU'&&hw.free<13.2||cfg.device==='vulkan'&&hw.freeV<needs);
 $('memoryAdvice').classList.toggle('risk',warn);
 txt('memoryAdvice','建议内存 '+wanted+' GB'+(hw?' · 本机 '+Math.round(hw.ram)+' GB':'')+(warn?' · 余量偏低，建议先试一段':h?' · CPU 需空闲 13.2 GiB':design?' · 无参考设计':' · 参考最多 '+p.sec+' 秒'));
 txt('targetHint',fast?'每段一次，跳过自动评分。'+(tempMode?'保留生成上限。':'最多 16 步。')+(design?'当前为无参考设计。':''):
  design?'无参考声音，按年龄和性别设计音色，不评相似度。':
  original?'保留原始音色，不做音色均衡。每段最多 '+num+' 条。':
  continuous?'逐段重试至 90%，次数不限，可随时保留最佳。':'每段最多 '+num+' 条，到上限即保存。');
 const overrides=['age','gender','tone','speed'].filter(k=>$(k).selectedIndex>0).map(k=>$(k).selectedOptions[0].textContent);
 txt('expressionHint',overrides.join(' · ')||'年龄、性别、语气与语速');
 const mp3=['mp3','both'].includes(cfg.format);
 $('bitrateLabel').hidden=!mp3;$('lossless').hidden=mp3;
 const summary=formatNames[cfg.format]+(mp3?' · '+cfg.bitrate+' kbps':' · 24 位')+(cfg.subtitles?' · SRT 字幕':' · 无字幕');
 txt('saveHint',summary);$('make').title=summary;
 const demo=clips[0]?.preset?.transcript?clips[0].preset:null;
 txt('refLabel',demo&&demo.dur<=p.sec+.02?'已配示例台词':demo?'片段将截短，自动识别':'默认离线识别');
 $('transcript').placeholder=demo&&demo.dur<=p.sec+.02?demo.transcript:'可选。填写实际片段的准确台词，留空自动识别。';
 txt('counts',len+' / 12000');const units=$('text').value.replace(/[\s\p{P}]/gu,'').length;
 predict();txt('estimate',units?'成品约 '+clock(units/(3.9*(cfg.speed||.94))):'');
 $('name').style.width=Math.max(4.6,[...($('name').value||'未命名作品')].reduce((n,c)=>n+(c.charCodeAt(0)>255?1:.62),.36))+'em'
}
function save(){
 update();
 try{localStorage.setItem(base,JSON.stringify({...options(),title:$('name').value,text:$('text').value}));txt('draft','草稿已保存在本机')}catch{txt('draft','当前浏览器无法保存草稿')}
}
function restore(){
 try{const v=JSON.parse(localStorage.getItem(base));if(v){$('name').value=v.title;$('text').value=v.text;setOpts(v);return}}catch{}
 setOpts()
}
function clock(x){x=Math.floor(x||0);return String(Math.floor(x/60)).padStart(2,'0')+':'+String(x%60).padStart(2,'0')}
for(const id of ['engine','tier'])for(const b of all('#'+id+' button'))b.onclick=()=>{if(id==='engine'){if(engine!==b.dataset.val)tokenLimit=0;engine=b.dataset.val}else level=+b.dataset.val;save()};
on('autoLevel',()=>{level=0;save()});
on('resetTokens',()=>{tokenLimit=0;save()});
$('tokens').oninput=()=>{tokenLimit=+$('tokens').value;save()};
$('tokensN').onchange=()=>{tokenLimit=Math.max(64,Math.min(1024,Math.round(+$('tokensN').value||0)));save()};
for(const b of all('#priority button'))b.onclick=()=>{priority=b.dataset.val;save()};
for(const k of ['format','bitrate','subtitles'])$(k).onchange=save;
function changeSteps(value){
 if(priority==='speed')fastSteps=Math.min(16,Math.max(4,Math.round(+value||16)));
 else normalSteps=Math.min(128,Math.max(4,Math.round(+value||96)));
 save()
}
for(const b of all('#presets button'))b.onclick=()=>changeSteps(b.dataset.n);
$('steps').oninput=()=>changeSteps($('steps').value);
$('stepsN').onchange=()=>changeSteps($('stepsN').value);
for(const id of ['name','text','temp',...Object.keys(forms)])$(id).oninput=save;
on('reset',()=>{setOpts();save();toast('已恢复默认设置，有参考声音时持续优化至 90%')});
on('rename',()=>{$('name').focus();$('name').select()});$('name').onkeydown=e=>{if(e.key==='Enter')$('name').blur()};
async function call(url,body={},type='json'){
 if(!token)throw Error('请双击「启动声屿.exe」连接引擎');
 let res;
 try{res=await fetch(api+'/'+url,{method:'POST',headers:{'X-Session':token,'Content-Type':body instanceof Blob?'application/octet-stream':'application/json'},body:body instanceof Blob?body:JSON.stringify(body),cache:'no-store',credentials:'omit'})}
 catch{throw Error('无法连接本机引擎，请双击启动声屿.exe 后重试')}
 if(!res.ok)throw Error((await res.json()).error||'读取失败');
 return type==='json'?res.json():res.blob()
}
function indicate(sys){
 for(const v of studies)v.dur=sys?.studies?.[v.id];
 countVoices();
 hw=sys;txt('dest',sys?.output&&sys.output!==sys.defaultDir?sys.output:'项目内 / 作品');$('dest').title=sys?.output||'';$('disconnected').hidden=!!sys;$('status').classList.toggle('ready',!!sys);
 txt('machine',sys?(innerWidth<500?'本地已就绪':'本地已就绪 · '+Math.round(sys.ram)+' GB'):'编辑模式');
 $('power').hidden=!sys;update()
}
async function connect(manual=false){
 try{
  if(pagefile){
   const script=el('script');script.src='ui/bridge.js?'+Date.now();
   await new Promise((resolve,reject)=>{script.onload=resolve;script.onerror=reject;document.head.append(script)});script.remove();
   if(!window.localEngine)throw Error();
   api='http://127.0.0.1:'+window.localEngine.port;token=window.localEngine.key
  }else{
   api=location.origin;token=location.hash.slice(1)||sessionStorage.getItem('key');
   if(token){sessionStorage.setItem('key',token);history.replaceState(null,'',location.pathname)}
  }
  const sys=await call('system');indicate(sys);
  if(sys.busy&&!busy)monitor(sys.busy);
  if(manual)toast('已连接本机引擎')
 }catch{indicate(null);if(manual)toast('请先打开启动器，等待几秒再连接')}
}
function about(){
 const box=el('div');
 box.append(el('p',hw?hw.cpu+' · '+hw.threads+' 线程':'编辑模式下暂未检测硬件'),el('p',hw?'物理内存 '+hw.ram+' GiB，可用 '+hw.free+' GiB。'+hw.gpu+'，可用显存约 '+hw.freeV+' GiB。':'请双击「启动声屿.exe」后连接。'));
 box.insertAdjacentHTML('beforeend',table);
 box.append(el('p','可随时手动选高档。自动匹配参考内存余量，自动设备在显存紧张时选择 CPU。A、B、V 可选 4–128 步，默认 96。C、H 为自回归模型，调整生成步数上限与温度，实际长度由模型决定。'));
 $('inner').replaceChildren(box);txt('dialogTitle','本机性能与档位');$('dialog').showModal()
}
on('retry',()=>connect(true));on('status',about);on('info',about);
on('power',async()=>{if(busy)return toast('请先取消或完成当前任务');await call('shutdown');indicate(null);token='';toast('已关闭引擎，临时素材已清理')});
function stopRef(){if(refplayer){refplayer.pause();refplayer=null}if(clipUrl.startsWith('blob:'))URL.revokeObjectURL(clipUrl);clipUrl='';all('.track button:first-child').forEach(x=>x.innerHTML=icon('play'))}
function drawClips(){
 update();$('quickVoices').hidden=!!clips.length;
 stopRef();$('missing').hidden=!!clips.length;$('clear').hidden=!clips.length;$('files').replaceChildren();
 for(const c of clips){
  const item=el('div','','line track'),btn=button('',async()=>{
   if(refplayer&&refplayer.key===c){stopRef();return}
   stopRef();a.pause();
   const player=refplayer=new Audio();player.key=c;player.onended=stopRef;btn.innerHTML=icon('pause');
   try{
    const source=c.file||await voiceSource(c.preset);
    if(refplayer!==player)return;
    player.src=clipUrl=source instanceof Blob?URL.createObjectURL(source):source;
    await player.play()
   }catch{if(refplayer===player){stopRef();toast('无法试听，请检查素材或重新连接本机引擎')}}
  },'plain','play');btn.title='试听素材';btn.setAttribute('aria-label',btn.title);
  const del=button('',()=>{release([c]);clips=clips.filter(x=>x!==c);$('transcript').value='';drawClips()},'plain','close');del.setAttribute('aria-label','移除素材');
  item.append(btn,el('span',c.name,'cut'),el('small',c.file?(c.file.size/1048576).toFixed(2)+' MB':duration(c.preset.dur),'right'),del);
  $('files').append(item)
 }
}
function release(list){const ids=list.filter(c=>c.id&&!c.preset).map(c=>c.id);if(ids.length&&hw)call('drop',{ids}).catch(()=>{})}
function clearFiles(){release(clips);clips=[];$('transcript').value='';drawClips()}
function files(list){
 const valid=[...list].filter(x=>/\.(wav|flac|mp3|m4a|aac|ogg|opus|wma|webm|aiff|amr)$/i.test(x.name)&&x.size<=67108864&&x.size>63);
 if(!valid.length)return toast('请选择音频文件，每条不超过 64 MB');
 if(clips[0]?.preset)clearFiles();
 const n=clips.length;
 for(const f of valid){
  const key=[f.webkitRelativePath||f.name,f.size,f.lastModified].join('|');
  if(clips.length<32&&!clips.some(c=>c.key===key))clips.push({name:f.name,file:f,key})
 }
 $('transcript').value='';drawClips();
 if(clips.length-n<list.length)toast('已添加 '+(clips.length-n)+' 条，跳过重复、超限或不支持的文件。上限 32 条')
}
on('add',()=>$('pick').click());on('folder',()=>$('dir').click());on('clear',clearFiles);
for(const id of ['pick','dir'])$(id).onchange=()=>{if($(id).files.length)files($(id).files);$(id).value=''};
function avatar(v){
 const av=el('span',v.age==='历史'?v.name.split('·').at(-1)[0]:v.name[0],'avatar');
 av.style.setProperty('--shade',String((voices.indexOf(v)*137+156)%360));av.setAttribute('aria-hidden','true');return av
}
function voiceSource(v){
 if(v.url)return call('study',{key:v.id},'blob');
 return v.id==='demo'?'ui/demo.wav':'ui/voices/'+v.id+'.wav'
}
function voiceKind(v){
 return v.series||(v.url?'学习样音':v.age==='历史'?'历史录音':'AI 示例')
}
function useVoice(v){
 if(busy)return;
 if(v.url&&!v.dur)return studyInfo(v);
 if(clips.some(c=>c.file)&&!confirm('使用示例声音会替换当前已选素材，磁盘文件将保留。继续吗？'))return;
 clearFiles();
 clips=[{id:v.id,preset:v,name:v.name+' · '+v.style+' · '+voiceKind(v)}];drawClips();
 if($('dialog').open)$('dialog').close()
}
let demoAudio=null,demoToggle=null;
function haltDemo(){
 $('studyPlayer')?.pause();
 if(demoAudio){demoAudio.pause();if(demoAudio.src.startsWith('blob:'))URL.revokeObjectURL(demoAudio.src)}demoAudio=null;
 if(demoToggle){demoToggle.innerHTML=icon('play');demoToggle.classList.remove('playing');demoToggle=null}
}
$('dialog').addEventListener('close',()=>{haltDemo();$('dialog').classList.remove('shelf')});
function studyInfo(v,back=()=>voiceLibrary('学习样音')){
 haltDemo();
 const exercise=stock.find(x=>x.id===v.practice),panel=el('div','','studyPanel');
 const player=el('audio');player.controls=true;player.id='studyPlayer';player.preload='metadata';player.src=voiceSource(exercise);
 const heading=el('div','','line');
 heading.append(el('b','原创 AI 练习 · '+exercise.name),button('使用练习音',()=>useVoice(exercise),'mint right'));
 panel.append(heading,el('p',exercise.transcript),player,el('small','此练习为独立合成的声音，未使用人物原声。'));
 const source=el('a',v.source+' ↗'),foot=el('div','','line dialogFoot'),pick=el('input');
 source.href=v.url;source.target='_blank';source.rel='noopener noreferrer';
 pick.type='file';pick.accept='audio/*,video/mp4,video/webm';pick.hidden=true;
 const hint=el('p',hw?.studies?'选择有权使用的单人片段，建议 4–8 秒，最多读取前 10 秒，文件不超过 64 MB。仅保存在本机。':'请从启动器重新连接新版引擎，再导入和试听本机片段。','hint');
 const add=button('导入片段',()=>pick.click(),'primary right','upload');
 add.disabled=!hw?.studies;
 pick.onchange=async()=>{
  const file=pick.files[0];pick.value='';
  if(!file)return;
  if(file.size>67108864){hint.textContent='请先将片段裁剪到 64 MB 以内。';return}
  let uploaded;
  try{
   add.disabled=true;hint.textContent='正在本机处理片段…';
   uploaded=await call('upload',file);
   const res=await call('importstudy',{key:v.id,id:uploaded.id});
   v.dur=res.dur;
   if(hw?.studies)hw.studies[v.id]=v.dur;
   if(add.isConnected&&$('dialog').open)back()
  }catch(e){hint.textContent=e.message}
  finally{add.disabled=false;if(uploaded)release([uploaded])}
 };
 foot.append(button('返回声音库',back,'border'));
 if(v.dur){
  hint.textContent='本机已保存 '+duration(v.dur)+'。移除本机副本后可以重新导入，原文件会保留。';
  foot.append(button('移除本机样音',async()=>{
   if(!confirm('移除「'+v.name+'」的本机样音？原始文件和已生成的作品会保留。'))return;
   await call('removestudy',{key:v.id});
   if(clips[0]?.preset===v)clearFiles();
   if(hw?.studies)delete hw.studies[v.id];delete v.dur;back()
  },'right text'))
 }else foot.append(add);
 pop(v.name+' · '+v.style,source,el('p','参考时间 '+v.span,'hint'),el('p',v.note,'studyNote'),panel,hint,pick,foot)
}
function countVoices(){txt('voiceTotal','全部 '+voices.filter(v=>v.dur).length+' 种 ›')}
function lookup(hint){
 const input=el('input','','shelfSearch');input.type='search';input.placeholder=hint;
 input.setAttribute('aria-label',hint);return input
}
function voiceLibrary(initial='全部',query=''){
 a.pause();stopRef();
 const filters=el('div','','line shelfTabs'),list=el('div','','voiceList');
 const search=lookup('搜索人物、剧名、集名或声音风格');search.value=query;
 const count=el('small','','matchCount');let category=initial;
 function draw(){
  haltDemo();list.replaceChildren();countVoices();
  for(const b of filters.children)b.setAttribute('aria-pressed',category===b.textContent);
  const q=search.value.trim().toLowerCase();
  for(const v of category==='学习样音'?studies:[...studies.filter(v=>v.dur||q),...stock]){
   if(q&&![v.name,v.aliases,v.style,v.age,v.sex+'声',v.source,voiceKind(v)].some(t=>t?.toLowerCase().includes(q)))continue;
   if(!['全部',v.sex+'声',v.age,voiceKind(v)].includes(category))continue;
   const row=el('div','','voiceRow'),copy=el('div','','voiceCopy'),playing=button('',async()=>{
    const same=demoToggle===playing;haltDemo();if(same)return;
    demoToggle=playing;const player=demoAudio=new Audio();player.onended=haltDemo;
    playing.innerHTML=icon('pause');playing.classList.add('playing');
    try{
     const src=await voiceSource(v);if(demoAudio!==player)return;
     player.src=src instanceof Blob?URL.createObjectURL(src):src;await player.play()
    }catch(e){if(demoAudio===player){haltDemo();toast('试听失败，请检查本地样音文件')}}
   },'roundPlay','play');
   playing.title='试听 '+v.name;playing.setAttribute('aria-label',playing.title);
   const detail=()=>studyInfo(v,()=>voiceLibrary(category,search.value));
   copy.append(el('b',v.name));
   if(v.url)copy.append(button('出处与练习',detail,'studySource'));
   if(v.series){
    const link=el('a',v.source+' ↗','studySource');
    link.href=v.sourceUrl;link.target='_blank';link.rel='noopener noreferrer';
    link.title='央视网 · '+v.span;copy.append(link,el('span',v.span,'episodeTime'))
   }
   const label=v.series?(category===v.series?'原剧对白':v.series+' · 原剧对白'):voiceKind(v);
   const style=(!v.series&&!v.url&&v.age!=='历史'?v.age+v.sex+'声 · ':'')+v.style;
   copy.append(el('small',label+' · '+style+' · '+(v.dur?duration(v.dur):'待导入')));
   if(!v.dur){row.append(avatar(v),copy,button('导入',detail,'border'));list.append(row);continue}
   const chosen=clips[0]?.preset===v;
   const select=button(chosen?'已选':'使用',()=>useVoice(v),chosen?'mint':'border');
   select.setAttribute('aria-label','使用 '+v.name);row.append(avatar(v),copy,playing,select);list.append(row)
  }
  count.textContent=list.childElementCount+' 条';
  if(!list.childElementCount)list.append(el('p','没有匹配的声音，试着换一个名字或筛选条件。','empty'));
  list.scrollTop=0
 }
 const top=el('div','','searchLine');top.append(search,count);search.oninput=draw;
 for(const name of ['全部','86版西游记','学习样音','女声','男声','儿童','青年','中年','长者','AI 示例','历史录音'])filters.append(button(name,()=>{category=name;draw()}));
 draw();$('dialog').classList.add('shelf');
 pop('示例声音库',top,filters,list,el('p','点击集名可在央视网核对原剧。合成作品请标明 AI 生成，商用前请确认授权。','hint'))
}
function scriptLibrary(initial){
 const shelf=el('div','','scriptShelf'),list=el('div','','scriptList'),preview=el('div','','scriptPreview');
 const heading=el('h3'),author=el('small'),body=el('div','','sampleBody'),foot=el('div','','line scriptFoot'),count=el('small');
 const search=lookup('搜索标题、作者、体裁或正文');
 let chosen=initial||window.scriptsLibrary.find(v=>v.body===$('text').value)||window.scriptsLibrary[0];
 const load=button('使用这篇',()=>{if(fill(chosen.body,chosen.title)){$('dialog').close();$('text').focus({preventScroll:true})}},'primary right','file');
 function choose(v){
  chosen=v;heading.textContent=v.title;author.textContent=v.by;body.textContent=v.body;
  count.textContent=v.body.replace(/\s/g,'').length+' 字 · 约 '+clock(v.body.replace(/[\s\p{P}]/gu,'').length/3.7);
  for(const b of list.children)b.setAttribute('aria-pressed',b.item===v);
  body.scrollTop=0
 }
 function filter(){
  const q=search.value.trim().toLowerCase();
  const matches=window.scriptsLibrary.filter(v=>[v.genre,v.title,v.by,v.body,v.genre==='十六行诗'?'16行诗':'',v.title.includes('乔布斯')?'乔布斯家书写给家人的信':''].some(t=>t.toLowerCase().includes(q)));
  list.replaceChildren();
  for(const v of matches){
   const opt=button('',()=>choose(v),'scriptOpt');opt.item=v;
   opt.append(el('small',v.genre),el('span',v.title));list.append(opt)
  }
  preview.hidden=!matches.length;
  if(!matches.length){list.append(el('p','没有找到文稿，请换个关键词。','hint'));return}
  choose(matches.includes(chosen)?chosen:matches[0]);
  list.scrollTop=0
 }
 search.oninput=filter;
 foot.append(count,load);preview.append(heading,author,body,foot);shelf.append(list,preview);
 $('dialog').classList.add('shelf');pop('示例文稿',search,shelf);filter();
 list.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest',inline:'nearest'})
}
const scriptSamples=window.scriptsLibrary;
for(const [label,key] of [['十六行诗','春江花月夜'],['乔布斯家书','乔布斯'],['睡前童话','萤火虫'],['电台开场','给明天']]){
 const v=scriptSamples.find(x=>x.title.includes(key));
 $('quickScripts').append(button(label,()=>scriptLibrary(v),'quickScript'))
}
$('quickScripts').append(button('全部 '+scriptSamples.length+' 篇 ›',()=>scriptLibrary(),'text right'));
on('demo',voiceLibrary);
for(const v of stock.slice(0,3)){const b=button(v.name,()=>useVoice(v),'quick'); b.prepend(avatar(v));b.title=v.style+' · 选作参考声音';$('quickVoices').append(b)}
const total=button('全部 '+stock.length+' 种 ›',()=>voiceLibrary(),'text right');total.id='voiceTotal';$('quickVoices').append(total);
for(const ev of ['dragover','dragleave','drop'])$('drop').addEventListener(ev,e=>{e.preventDefault();$('drop').classList.toggle('drag',ev==='dragover');if(ev==='drop'&&!busy)files(e.dataTransfer.files)});
document.addEventListener('paste',e=>{if(e.clipboardData?.files.length&&!busy&&!$('dialog').open)files(e.clipboardData.files)});
function fill(s,title){
 if($('text').value.trim()&&!confirm('替换当前文稿？'))return;
 if(s.length>12000)return toast('文稿超过 12000 字，请分集导入');
 $('text').value=s;$('name').value=title;$('text').scrollTop=0;save();return true
}
on('example',()=>scriptLibrary());
on('txt',()=>$('txtFile').click());$('txtFile').onchange=async()=>{const f=$('txtFile').files[0];if(f){if(f.size<100000)fill(await f.text(),f.name.replace(/\.\w+$/,''));else toast('文稿太大，请分集导入')}$('txtFile').value=''};
on('wipe',()=>{if(!$('text').value||confirm('清空文稿？')){$('text').value='';save()}});
function setBusy(v){
 busy=v;$('busy').hidden=!v;$('make').hidden=v;$('preview').disabled=v;$('compare').disabled=v;$('new').disabled=v;
 for(const id of ['source','engine','tier','autoLevel','voiceTarget','renderOptions','style','advanced','stepsBox','tempBox','sections','reset','destination','transcript'])$(id).inert=v;
 $('keep').hidden=true;$('cancel').disabled=!v||!job;if(!v)predict();
 $('quickScripts').inert=v;$('text').readOnly=v;$('name').readOnly=v;
 for(const id of ['example','txt','wipe'])$(id).disabled=v
}
function showFailure(e){
 setBusy(false);job='';
 modal('未完成合成',e.message||String(e))
}
async function start(mode='full',index=-1,letter=null,original=null){
 if(busy||simBusy)return;
 if(!hw){await connect();if(!hw)return modal('启动本地引擎','请在当前文件夹双击「启动声屿.exe」，等浏览器打开工作台后，回到本页点“重新连接”。文稿和所选文件会保留在本页。')}
 if(!clips.length&&(letter||engine)!=='V'){$('source').scrollIntoView({block:'center'});$('add').focus();return toast('请先添加声音素材，或使用示例声音')}
 if(!original&&!$('text').value.trim()){$('text').focus();return toast('请先输入朗读文稿')}
 if(!$('seed').validity.valid)return toast('种子须为 0 到 2147000000 之间的整数');
 if(mode==='redo'&&current.text!==$('text').value.trim())return toast('文稿已改变，请恢复这版文稿或生成全文');
 if(mode==='redo'&&!confirm('只重新生成第 '+(index+1)+' 段？将使用当前素材和设置，其他段落保留，另存为新版。'))return;
 if(!letter){variants=[];$('auditions').hidden=true}
 const opts={...options(),engine:letter||engine,compare:!!letter,compareLimit:auditionKeys.includes('H')?16:22,title:$('name').value,text:$('text').value,mode,index,previous:current?.id,transcript:$('transcript').value};
 if(original)Object.assign(opts,{previous:original.id,title:original.title,text:original.text,seed:0,priority:'similarity',steps:normalSteps,transcript:original.ref.text});
 try{
  a.pause();stopRef();job='';setBusy(true);txt('elapsed','仅传到本机引擎');$('progress').value=0;
  const ids=[];
  for(const c of clips){
   txt('message','导入素材 '+(ids.length+1)+' / '+clips.length);
   if(c.file&&(!c.id||c.keySession!==token)){c.id=(await call('upload',c.file)).id;c.keySession=token}
   ids.push(c.id)
  }
  const res=await call('start',{...opts,ids});
  return await monitor(res.id)
 }catch(e){showFailure(e)}
}
async function monitor(id){
 job=id;setBusy(true);
 try{
  for(;;){
   const state=await call('status',{id});
   showLive(state);
   if(tab==='library'&&state.state==='running'&&(!monitor.fetched||Date.now()-monitor.fetched>4000)){monitor.fetched=Date.now();attempt(refresh)}
   txt('message',(comparing&&state.engine?state.engine+' · ':'')+state.msg);
   if(state.round>1&&state.state==='running'&&!state.keeping&&state.progress<96)$('progress').removeAttribute('value');
   else $('progress').value=state.progress;
   $('keep').hidden=!state.untilTarget||state.state!=='running'||state.progress>=96;
   $('keep').disabled=!!state.keeping;
   txt('keep',state.keeping?'正在收尾…':'保留最佳');
   const reviewed=state.bestScore!=null?'均分 '+state.bestScore.toFixed(2)+'% · 本次达标 '+(state.scope-state.pending)+'/'+state.scope+' 段':'';
   txt('elapsed',[(state.device||'').toUpperCase(),'已用 '+duration(state.seconds),reviewed||(state.estimate&&state.remaining?(state.untilTarget?'首轮约余 ':'预计剩余 ')+duration(state.remaining):''),state.ram?'内存峰值 '+state.ram+' GiB':'',state.gpu?'整卡显存 '+state.gpu+' GiB':''].filter(Boolean).join(' · '));
   if(state.state==='error')throw Error(state.msg);
   if(state.state==='cancelled'){toast(state.msg);break}
   if(state.state==='done'){
    if(comparing)variants.push(state.result);
    await loadMix(state.result);
    const outcome=state.result.voiceGoal;
    const notice={interrupted:'重试中断，已保留最佳。详情见生成日志',unavailable:'声线复核未完成，请检查素材和分析模型',kept:'已保留最佳版本',limit:'达到候选上限，已保存当前版本'};
    if(!comparing)toast(notice[outcome?.reason]||'已保存到生成历史');
    return state.result
   }
   await new Promise(r=>setTimeout(r,720))
  }
 }catch(e){showFailure(e)}
 finally{job='';setBusy(false);if(tab==='library')attempt(refresh)}
}
let auditionKeys='ABC';
on('compare',()=>{
 if(busy||comparing)return;
 if(!clips.length||!$('text').value.trim())return toast('请先添加参考声音并输入文稿');
 if(!hw)return toast('请先连接本机引擎');
 const picker=el('div','','pickList'),hint=el('p','','hint'),row=el('div','','dialogFoot line');
 let selected=auditionKeys;
 const go=button('开始对听',async()=>{
  $('dialog').close();auditionKeys=selected;
  comparing=true;variants=[];$('auditions').hidden=true;
  try{
   for(const letter of auditionKeys){
    if(!await start('preview',-1,letter))break
   }
  }finally{
   comparing=false;
   if(variants.length>1){showVariants(current);$('result').scrollIntoView({block:'nearest'});toast('可点击版本切换试听，每一版都已单独保存')}
  }
 },'primary right','play');
 go.id='goCompare';
 function sync(){
  selected=[...picker.querySelectorAll('input:checked')].map(o=>o.value).join('');
  go.disabled=selected.length<2;
  hint.textContent=(priority==='similarity'&&!options().takes?'每版持续至 90%，点「保留最佳」可进入下一版。':'')+'已选 '+selected.length+' 种。依次生成同一段开头（最多 '+(selected.includes('H')?16:22)+' 字左右），每一版单独保存。Higgs 在 CPU 上耗时较长。'
 }
 for(const [k,v] of Object.entries(names)){
  const item=el('label','','checkOpt'),box=el('input');
  box.type='checkbox';box.value=k;box.checked=selected.includes(k);box.onchange=sync;
  item.append(box,el('b',k+' · '+v),el('small',k==='H'?'4B · 高内存':k==='V'?'原生时长':k==='C'?'采样温度':'自选步数','right'));picker.append(item)
 }
 row.append(button('全部选择',()=>{for(const c of picker.querySelectorAll('input'))c.checked=true;sync()}),go);
 sync();pop('多版对听 · 选择 2 至 5 种方案',picker,hint,row)
});
function showVariants(d){
 $('auditions').hidden=!variants.some(v=>v.id===d.id)||variants.length<2;
 $('auditions').replaceChildren(...variants.map(v=>{
  const btn=button(v.config.engine+' · '+names[v.config.engine]+'　'+duration(v.metrics.seconds),async()=>{await loadMix(v);await a.play()},v.id===d.id?'mint':'border','play');
  btn.disabled=comparing;return btn
 }))
}
on('keep',async()=>{
 const id=job;$('keep').disabled=true;
 try{await call('keep',{id});if(job===id)toast('完成首轮或当前候选后，将保存最佳版本')}
 catch(e){if(job===id){$('keep').disabled=false;toast(e.message)}}
});
on('make',()=>start());on('preview',()=>start('preview'));on('cancel',async()=>{$('cancel').disabled=true;await call('cancel',{id:job});txt('message','正在停止…')});
function page(key){
 tab=key;
 for(const x of ['studio','library','help'])$(x).hidden=x!==key;
 all('nav button').forEach(b=>b.classList.toggle('active',key===b.dataset.page));
 $('result').hidden=key!=='studio'||!current;
 $('headEdit').hidden=key!=='studio';$('pageTitle').hidden=key==='studio';
 txt('pageTitle',key==='help'?'使用指南':'生成历史');
 txt('subtitle',key==='studio'?'声音素材与文稿仅在这台电脑上处理':key==='library'?'查看生成进度、历史用时与每版声线分析':'从一段声音开始，制作第一期播客');
 if(key!=='studio'){a.pause();stopRef()}window.scrollTo(0,0);
 if(key==='library')attempt(refresh)
}
all('nav button').forEach(b=>b.onclick=()=>page(b.dataset.page));
on('new',()=>{
 if(($('text').value||clips.length)&&!confirm('新建作品会清空当前草稿，已生成的音频会保留在生成历史。'))return;
 clearFiles();current=null;if(mixUrl)URL.revokeObjectURL(mixUrl);mixUrl='';a.pause();a.removeAttribute('src');$('name').value='未命名作品';$('text').value='';setOpts();save();page('studio')
});
function repaint(){
 const c=$('canvas'),w=c.clientWidth;
 if(!w)return;
 c.width=2*w;const ctx=c.getContext('2d'),r=(a.currentTime||0)/(a.duration||1);
 for(let i=0;i<w/4;i++){
  const h=(wave[Math.floor(i*4/w*wave.length)]||.04)*78;
  ctx.fillStyle=i*4/w<=r?'#c0713c':'#347e78';ctx.fillRect(i*8,45-h/2,4,h)
 }
 txt('timer',clock(a.currentTime)+' / '+clock(a.duration));$('seek').value=r*10000
}
async function waveform(blob){
 wave=[];repaint();
 const ctx=new OfflineAudioContext(1,24000,24000);
 const buffer=await ctx.decodeAudioData(await blob.arrayBuffer()),x=buffer.getChannelData(0),bucket=Math.max(1,Math.floor(x.length/560));
 for(let i=0;i<x.length;i+=bucket){let v=0;for(let j=i;j<Math.min(i+bucket,x.length);j+=6)v=Math.max(v,Math.abs(x[j]));wave.push(Math.max(.035,Math.sqrt(v)))}
 repaint()
}
a.ontimeupdate=()=>{if(stopAt&&a.currentTime>=stopAt){a.pause();stopAt=0}repaint()};
a.onplay=()=>{stopRef();$('play').innerHTML=icon('pause')};a.onpause=()=>{$('play').innerHTML=icon('play')};
on('play',async()=>{stopAt=0;if(a.paused)await a.play();else a.pause()});
$('seek').oninput=()=>{stopAt=0;if(a.duration)a.currentTime=+$('seek').value*a.duration/10000;repaint()};window.addEventListener('resize',repaint);
async function download(d,ext){
 const url=URL.createObjectURL(await call('read',{id:d.id,ext},'blob'));
 const anchor=el('a');anchor.href=url;anchor.download=(d.title+' - '+d.config.engine+'（AI 合成）.'+ext).replace(/[\\/:?"<>*|]/g,'_');anchor.click();setTimeout(()=>URL.revokeObjectURL(url),60000)
}
function scoreLabel(score,met){
 return score==null?'声线未评分':'声线均分 '+score.toFixed(2)+'%'+(met==null?'':met?' · 逐段达标':' · 未全部达标')
}
function allReached(report){
 return report.parts.every(p=>p.score!=null&&p.score>=90)
}
function playable(d){
 return ['wav','flac','mp3'].find(ext=>(d.exports||['mp3']).includes(ext))
}
a.addEventListener('timeupdate',()=>{
 if(!current||$('captionPreview').hidden)return;
 const line=current.parts.find(p=>p.start<=a.currentTime&&a.currentTime<p.end);
 txt('captionPreview',line?.text||'')
});
async function loadMix(d){
 const exts=d.exports||['mp3','wav','srt','json'];
 const blob=await call('read',{id:d.id,ext:playable(d)},'blob');
 $('captionPreview').hidden=!exts.includes('srt');txt('captionPreview','');
 current=d;showVariants(d);txt('lastScore',d.voiceScore!=null||d.voiceGoal?scoreLabel(d.voiceScore,d.voiceGoal?.reached):'');
 call('analysis',{id:d.id}).then(v=>{if(current?.id===d.id&&v.report)txt('lastScore',scoreLabel(v.report.score,allReached(v.report)))}).catch(()=>{});if(tab!=='studio')page('studio');$('result').hidden=false;
 a.pause();if(mixUrl)URL.revokeObjectURL(mixUrl);
 stopAt=0;a.src=mixUrl=URL.createObjectURL(blob);
 const c=d.config,m=d.metrics,r=d.ref;
 txt('outTitle',d.title+' · '+({full:'完整作品',preview:'首段试听',redo:'重做版本',refine:'声线优化'}[d.mode]));
 txt('detail',names[c.engine]+' · '+(priorityNames[c.priority]?priorityNames[c.priority]+' · ':'')+levelName(c)+' · '+(c.steps?c.steps+' 步':(c.tokens?'上限 '+c.tokens+' Token · ':'')+'温度 '+c.temp)+' · '+c.device.toUpperCase()+' · '+duration(m.seconds)+'完成'+(c.fallback?' · 已切换至 CPU':''));
 $('downloads').replaceChildren(...exts.map(ext=>button(ext==='json'?'制作记录':ext.toUpperCase(),()=>download(d,ext),'border',ext===playable(d)?'download':'')));
 $('sections').replaceChildren();
 const flag=d.parts.filter(p=>p.match<.88).length;
 $('details').open=!!flag||d.mode==='preview';
 txt('meta',(r.used.length?'采用素材序号 '+r.used.join('、')+'，共 '+r.seconds+' 秒。':'无参考配音。')+(r.skipped.length?'未能解码或过短的素材序号 '+r.skipped.join('、')+'。':'')+'\n参考台词　'+r.text+'\n推理 '+duration(m.engineSec)+' · 进程峰值 '+m.ram+' GiB'+(m.gpu?' · 显存峰值 '+m.gpu+' GiB（整卡）':'')+' · '+d.style.pace+' × · 停顿 '+d.style.gap+' 秒\n'+(flag?flag+' 段转写差异较大，建议听一遍。':'转写仅作核对，音频以试听为准。'));
 d.parts.forEach((p,i)=>{
  const item=el('div','','item line'),t=el('div','','copy');t.append(el('span',p.text),el('small',p.engine+' · 转写　'+(p.heard||'未识别')+(p.match<.88?'　需核听':''),p.match<.88?'warn':''));
  item.append(button(clock(p.start),async()=>{a.currentTime=p.start;stopAt=p.end;await a.play()},'mint','play'),t,button('重做此段',()=>start('redo',i)));$('sections').append(item)
 });
 if(!comparing||variants.length===auditionKeys.length)$('result').scrollIntoView({block:'nearest'});a.onloadedmetadata=repaint;waveform(blob).catch(()=>repaint())
}
on('locate',()=>call('folder',{id:current.id}));on('root',()=>call('folder'));
let historyData=[];
async function refresh(){
 if(!hw){$('catalog').replaceChildren(el('div','连接本机引擎后查看作品','empty'));return}
 historyData=await call('history');showRows()
}
const STATES={running:'生成中',done:'已完成',cancelled:'已取消',error:'生成失败',interrupted:'已中断'};
for(const [k,v] of Object.entries(names))$('sourceFilter').add(new Option(k+' · '+v,k));
let pageNo=1,estSeq=0,liveTask='';
function duration(n){
 if(n==null||!Number.isFinite(+n))return '—';
 n=Math.max(0,+n);
 if(n<60)return Math.min(59.99,Math.round(n*100)/100)+' 秒';
 const h=Math.floor(n/3600),m=Math.floor(n/60)%60,s=Math.floor(n%60);
 return [h?h+' 小时':'',m?m+' 分钟':'',s?s+' 秒':''].filter(Boolean).join(' ')
}
function timedMessage(x){
 return x.message.replace(/(\d+(?:\.\d+)?)–(\d+(?:\.\d+)?) 秒/g,(_,l,r)=>duration(+l)+' – '+duration(+r)).replace(/(\d+(?:\.\d+)?) 秒/g,(_,s)=>duration(+s))
}
function rangeOf(e){
 if(!e)return '暂无预估';
 return duration(e.low||Math.max(1,Math.round(e.seconds*.7)))+' – '+duration(e.high||Math.ceil(e.seconds*1.7))
}
function predict(){
 clearTimeout(predict.timer);const id=++estSeq;
 if(!hw||!$('text').value.trim()){
  txt('eta',hw?'等待文稿':'等待连接');txt('etaHint','');return
 }
 const o={...options(),count:clips.length,text:$('text').value};
 predict.timer=setTimeout(async()=>{
  try{
   const e=await call('estimate',o);if(id!==estSeq)return;
   txt('eta',rangeOf(e));
   txt('etaHint',e.warning||(e.untilTarget?'首轮 '+e.segments+' 段 · 后续重试时间另计':'全文 '+e.segments+' 段 · 最多 '+e.calls+' 次推理 · '+(e.samples?'参考本机近期 '+e.samples+' 次任务':'初次估算，首次加载可能更久')))
  }catch{if(id===estSeq){txt('eta','待估算');txt('etaHint','')}}
 },300)
}
function formattedEvents(rows){
 const wrap=el('div','','logRows');
 rows.forEach(x=>{
  const line=el('div','','event');const t=el('time',x.time.slice(11));t.title='+'+duration(x.at);
  const elapsed=el('small','+'+duration(x.at),'elapsedStamp');
  elapsed.title='任务开始后经过的时间';
  line.append(t,el('div',timedMessage(x)),elapsed);wrap.append(line)
 });return wrap
}
function showLive(state){
 const summary=el('div','','line');const e=state.estimate;
 summary.append(el('b',STATES[state.state],'state '+state.state),el('small',(e?.untilTarget?'首轮预计 ':'预计 ')+(e?duration(e.seconds):'估算中')+' · '+(state.state==='running'?'已用 ':'实际 ')+duration(state.seconds)));
 if(state.state==='running'&&e)summary.append(el('small',state.round>1?'第 '+state.round+' 轮 · 待达标 '+state.pending+' 段':state.remaining>0?'约余 '+duration(state.remaining):'已超出预计，仍在处理','right'));
 const rows=formattedEvents((state.events||[]).slice(-4).reverse());
 $('live').replaceChildren(summary,rows);
 if(state.state!=='running')liveTask=state.id
}
function dlText(name,source){
 const url=URL.createObjectURL(new Blob(['\uFEFF',source],{type:'text/plain;charset=utf8'}));
 const tag=el('a');tag.href=url;tag.download=name;tag.click();setTimeout(()=>URL.revokeObjectURL(url),10000)
}
function pop(title,...content){
 txt('dialogTitle',title);$('inner').replaceChildren(...content);
 if(!$('dialog').open)$('dialog').showModal();$('dialog').scrollTop=0
}
async function logFor(id){
 const r=await call('log',{id}),est=r.estimate;
 const section=el('div','','detailBox'),line=el('div','','jobName');
 line.append(el('span',r.title),el('b',STATES[r.state],'state '+r.state));
 const timing=(est?.untilTarget?'首轮预计 ':'预计 ')+(est?duration(est.seconds)+'（'+rangeOf(est)+'）':'—')+'　'+(r.state==='running'?'已用 ':'实际 ')+duration(r.seconds);
 section.append(line,el('p',timing),el('small',r.created+' · '+(names[r.config.engine]||'—')+' · '+(r.config.device||'').toUpperCase()),el('p',r.path||'','hint'));
 const buttons=el('div','','dialogFoot line');
 buttons.append(button('保存日志',()=>dlText('生成日志-'+r.id+'.txt',[r.title,r.created,STATES[r.state],timing,r.path||'',...r.events.map(x=>x.time+'　+'+duration(x.at)+'　'+timedMessage(x))].join('\r\n')),'border','download'));
 if(r.state==='done')buttons.append(button('打开目录',()=>call('folder',{id}),'border','folder'));
 if(r.state==='running')buttons.append(button('刷新',()=>logFor(id),'border','reset'));
 pop('生成日志',section,formattedEvents(r.events),buttons)
}
async function outputPrefs(){
 if(!hw)throw Error('请先连接本机引擎');
 const field=el('input');field.id='pathEdit';field.value=hw.output;field.setAttribute('aria-label','本机生成目录');
 const err=el('div','','errorText'),row=el('div','','line dialogFoot');
 const browse=button('选择文件夹',async()=>{browse.disabled=true;try{const result=await call('browse');if(result.path)field.value=result.path}catch(e){err.textContent=e.message}finally{browse.disabled=false}},'border','folder');
 const reset=button('恢复默认',()=>{field.value=hw.defaultDir;err.textContent=''},'text');
 const saveDir=button('保存目录',async()=>{
  saveDir.disabled=true;
  try{Object.assign(hw,await call('setdir',{path:field.value}));indicate(hw);$('dialog').close();toast('新的作品将保存到 '+hw.output)}
  catch(e){err.textContent=e.message}finally{saveDir.disabled=false}
 },'primary right');saveDir.id='saveDir';
 row.append(browse,reset,saveDir);
 pop('生成目录',el('p','粘贴本地绝对路径，或选择文件夹。新任务会各自创建子目录，已有文件保留原位。','hint'),field,err,row,el('p','曾用目录','hint'),...hw.folders.map(f=>button(f,()=>{field.value=f},'text pathChoice')))
}
function showAnalysis(d,report,have){
 const r=report,stats=el('div'),buttons=el('div','','line dialogFoot');
 if(r){
  const ring=el('div','','percent');ring.style.setProperty('--s',r.score);ring.append(el('strong',r.score.toFixed(2)+'%'));
  const top=el('div','','sim'),word=el('div');
  word.append(el('b','声线相似度 · 满分 100%'),el('p',r.compared+' · '+r.parts.length+' 段'+(r.format?' · '+r.format.toUpperCase():''),'hint'),el('p',r.created,'hint'));
  top.append(ring,word);stats.append(top);
  const valid=r.parts.filter(x=>x.score!=null);
  const least=valid.reduce((a,b)=>a.score<=b.score?a:b);
  stats.append(el('p',allReached(r)?'全部段落均达到 90% 声线目标。':'未全部达标。'+valid.filter(p=>p.score<90).length+' 段低于 90%，'+(r.parts.length-valid.length)+' 段未评分。','hint'));
  if(valid.length>1)stats.append(el('p','第 '+least.index+' 段得分最低，建议先点该句核听。','hint'));
  const list=el('div','','simList');
  r.parts.forEach((part,i)=>{
   const item=el('div','','simrow'+(valid.length>1&&part.index===least.index?' weak':''));
   const copy=el('div'),meter=el('div','','band'),line=el('i');line.style.width=(part.score||0)+'%';meter.append(line);
   copy.append(button(part.index+'　'+part.text,async()=>{
    $('dialog').close();if(current?.id!==d.id||tab!=='studio')await loadMix(await call('read',{id:d.id,ext:'json'}));
    a.currentTime=part.at;stopAt=current.parts[i].end;await a.play();$('result').scrollIntoView({block:'center'})
   },'text','play'),meter);
   item.append(copy,el('b',part.score===null?'过短':part.score.toFixed(2)+'%'));list.append(item)
  });
  stats.append(list,el('p','CAM++ 对每段与参考声音计算余弦相似度，负值记 0，再取有效段均值并乘 100。分数受音质和时长影响，不代表身份概率、吐字准确率或听感。','hint'));
  if(have&&valid.some(x=>x.score<90)&&r.compared==='生成时实际使用的参考片段'){
   const optimize=button('优化低分段',async()=>{
    if(busy||simBusy)return;
    const original=await call('read',{id:d.id,ext:'json'}),v=voices.find(x=>x.id===original.ref.preset);
    if(!v&&!clips.length){txt('simError','请先在声音素材区添加当时的原声，再打开本报告。');return}
    const n=valid.filter(x=>x.score<90).length;
    if(!hw)return;
    const tries=options().takes;
    if(!confirm('使用当前 '+names[engine]+' 和相似度优先，重试 '+n+' 个低于 90% 的段落，'+(tries?'每段最多 '+tries+' 次':'持续至逐段达标，可点「保留最佳」收尾')+'。会核对相同原声并使用新的随机种子，转写匹配度不降低且声线改善才会替换。另存新版，保留原作。'))return;
    if(v&&clips[0]?.preset!==v)useVoice(v);
    if(v&&clips[0]?.preset!==v)return;
    $('dialog').close();page('studio');$('jobBox').scrollIntoView({block:'center'});
    await start('refine',-1,null,original)
   },'mint','spark');optimize.id='optimize';
   buttons.append(optimize)
  }
  buttons.append(button('保存分析',()=>dlText('相似度分析-'+r.id+'.json',JSON.stringify(r,null,2)),'border','download'));
  if(current?.id===d.id)txt('lastScore',scoreLabel(r.score,allReached(r)))
 }else stats.append(el('p','此版本没有原声特征。旧版作品请重新选择生成时使用的声音素材。无参考配音可选择要对比的录音。','detailBox'));
 if(have)buttons.append(button('用生成时原声重算',()=>compute(d,[]),'text'));
 const picker=el('input');picker.type='file';picker.accept='audio/*,.flac,.mp3,.wav,.m4a,.ogg,.opus';picker.multiple=true;picker.hidden=true;picker.id='manualRef';
 picker.onchange=()=>{const fs=[...picker.files];if(!fs.length)return;if(fs.length>32||fs.some(f=>f.size>67108864)){txt('simError','请最多选择 32 条录音，每条不超过 64 MB');return}compute(d,fs)};
 buttons.append(picker,button('选择原音频',()=>picker.click(),r?'border':'primary','folder'));
 const error=el('div','','errorText');error.id='simError';
 pop('相似度分析 · '+d.title,stats,buttons,el('p','新作品仅在本机保存参考片段的声学特征。手动选择会按原档位自动截取，重算后更新本地结果。','hint'),error)
}
let simBusy=false;
async function compute(d,files){
 if(simBusy)return;
 simBusy=true;
 const ids=[];const wait=el('p','正在提取参考声音与各段成品的声学特征…','detailBox');
 pop('相似度分析',wait);
 try{
  for(const file of files)ids.push((await call('upload',file)).id);
  const result=await call('similarity',{id:d.id,ids});
  if(tab==='library')await refresh();
  if($('dialog').open&&wait.isConnected)showAnalysis(d,result,(await call('analysis',{id:d.id})).hasRef)
 }catch(err){if($('dialog').open&&wait.isConnected)pop('分析未完成',el('p',err.message,'errorText'),button('重新选择原音频',()=>showAnalysis(d,null,false),'border'))}
 finally{simBusy=false;if(ids.length)call('drop',{ids}).catch(()=>{})}
}
async function analyze(d){
 if(busy||simBusy)throw Error('请等待当前任务完成');
 const s=await call('analysis',{id:d.id});
 if(!s.report&&s.hasRef)return compute(d,[]);
 showAnalysis(d,s.report,s.hasRef)
}
on('output',outputPrefs);on('editDir',outputPrefs);on('analyze',()=>analyze(current));on('readLog',()=>logFor(current.id));on('goLogs',()=>page('library'));on('sync',refresh);
function showRows(){
 const term=$('search').value.trim().toLowerCase();
 const list=historyData.filter(r=>(!$('filter').value||r.state===$('filter').value)&&(!$('sourceFilter').value||r.config.engine===$('sourceFilter').value)&&[r.title,r.created,names[r.config.engine],r.id].join(' ').toLowerCase().includes(term));
 const pagemax=Math.max(1,Math.ceil(list.length/12));pageNo=Math.min(pageNo,pagemax);
 txt('numTasks','共 '+list.length+' 条');
 $('catalog').replaceChildren();$('pages').replaceChildren();
 if(!list.length)$('catalog').append(el('div',historyData.length?'没有找到相符的任务':'完成、失败和取消的任务都会显示在这里','empty'));
 list.slice((pageNo-1)*12,pageNo*12).forEach(row=>{
  const line=el('div','','item'),copy=el('div','','copy'),label=el('div','','jobName'),ops=el('div','','line jobOps'),config=row.config;
  const mode=({preview:'试音',redo:'重做',refine:'声线优化',full:'全文'}[row.mode]||'任务');
  label.append(el('span',row.title+' · '+mode),el('b',STATES[row.state],'state '+row.state));
  copy.append(label,el('small',[row.created,names[config.engine],levelName(config),config.steps?config.steps+' 步':'',row.duration?'音频 '+clock(row.duration):''].filter(Boolean).join('　')));
  const timing=(row.estimate?.untilTarget?'首轮预计 ':'预计 ')+(row.estimate?duration(row.estimate.seconds):'—')+'　'+(row.state==='running'?'已用 ':'实际 ')+duration(row.seconds)+(row.score!=null?'　'+scoreLabel(row.score,row.reached):row.voiceGoal?'　声线未评分':'');
  copy.append(el('small',timing));
  const read=async()=>{const d=await call('read',{id:row.id,ext:'json'});if(row.exports)d.exports=row.exports;return d};
  if(row.state==='done'&&row.available){
   ops.append(button('回听',async()=>{await loadMix(await read());$('result').scrollIntoView({block:'center'});await a.play()},'mint','listen'),button('复用文稿',async()=>{
    const d=await read();
    if($('text').value.trim()&&$('text').value.trim()!==d.text&&!confirm('用这版文稿和设置替换当前草稿？'))return;
    $('text').value=d.text;$('name').value=d.title;setOpts({...d.config,device:'auto'});
    const v=voices.find(v=>v.id===d.ref?.preset);if(v&&!clips.some(c=>c.file))useVoice(v);else if(!v&&clips[0]?.preset)clearFiles();save();await loadMix(d);window.scrollTo(0,0);toast('已恢复文稿和设置，合成前请核对声音素材')
   }),button('相似度分析',()=>analyze(row)),button(playable(row).toUpperCase(),()=>download(row,playable(row)),'text','download'))
  }else if(row.state==='done'){copy.append(el('small','原文件不可用，请检查生成目录','errorText'))}
  ops.append(button('日志',()=>logFor(row.id),'border','file'));
  line.append(copy,ops);$('catalog').append(line)
 });
 if(pagemax>1){
  const prev=button('上一页',()=>{pageNo--;showRows()}),next=button('下一页',()=>{pageNo++;showRows()});prev.disabled=pageNo===1;next.disabled=pageNo===pagemax;
  $('pages').append(prev,el('small',pageNo+' / '+pagemax),next)
 }
}
for(const k of ['filter','sourceFilter','search'])$(k).oninput=()=>{pageNo=1;showRows()};
$('guide').innerHTML=window.guide.replace('<!--tiers-->',table);
restore();connect();
setInterval(async()=>{if(hw&&!busy)try{indicate(await call('system'))}catch{indicate(null)}},30000);
window.addEventListener('focus',()=>{if(pagefile&&!hw&&!busy)connect()});
document.addEventListener('keydown',e=>{if(e.ctrlKey&&e.key==='Enter'&&tab==='studio'&&!busy&&!$('dialog').open){e.preventDefault();attempt(()=>start('preview'))}});
