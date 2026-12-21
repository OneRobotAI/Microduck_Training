import {html,useState,useEffect,useRef} from '/shared/vendor/preact-htm.module.js';
import {request} from './client.js';
import {Badge} from './ui.js';

const examples=['跳一段 15 秒的舞，先点头，再太空步、摇摆、转圈，最后定格','先挥手打招呼，再鞠躬','原地踏步，再左右摇头，最后歪头'];
const seconds=(i,plan)=>(i/plan.fps).toFixed(1);

function Stage({plan}){
  const canvas=useRef(null),duck=useRef(null),[ready,setReady]=useState(false),[error,setError]=useState('');
  const [index,seek]=useState(0),[play,setPlay]=useState(true);
  const last=plan.frames.length-1;
  useEffect(()=>{
    let active=true,view;
    import('/shared/duck3d.js').then(async({Duck3D,JOINT_NAMES})=>{
      if(!active)return;
      view=new Duck3D(canvas.current,{view:'front34',centerX:.5,centerY:.48,fill:.78,pageScroll:true});
      await view.load('/shared/model/');
      if(!active)return;
      duck.current={view,z:view.trunk.position.z,order:JOINT_NAMES.map(n=>plan.names.indexOf(n))};
      setReady(true);
    }).catch(()=>{if(active)setError('三维预览不可用，请检查浏览器 WebGL 支持。');});
    return ()=>{active=false;view?.dispose();};
  },[plan]);
  useEffect(()=>{
    if(!play||!ready)return;
    const start=performance.now()-index*1000/plan.fps;
    let frame;
    const tick=now=>{
      const i=Math.max(0,Math.min(last,Math.floor((now-start)*plan.fps/1000)));
      seek(i);
      if(i===last)setPlay(false);else frame=requestAnimationFrame(tick);
    };
    frame=requestAnimationFrame(tick);
    return ()=>cancelAnimationFrame(frame);
  },[play,ready,plan]);
  useEffect(()=>{
    if(!ready)return;
    const {view,z,order}=duck.current,row=plan.frames[index];
    view.setJoints(order.map(i=>row[i]??0));
    view.trunk.position.z=z+row[plan.names.length];
    view.dirty=true;
  },[index,ready,plan]);
  const current=plan.segments.find(s=>index<s.end)||plan.segments.at(-1);
  const jump=i=>{setPlay(false);seek(i);};
  return html`<section class="panel teach-output">
    <div class="duck-stage"><canvas ref=${canvas} aria-label="鸭子动作预览，可旋转视角"/>
      <span class="stage-label">${current.title} · 姿态预览</span>
      ${!ready&&html`<div class="stage-loading">${error||'正在加载三维模型…'}</div>`}
    </div>
    <div class="teach-controls"><button class="btn" disabled=${!ready} onClick=${()=>{if(index===last)seek(0);setPlay(!play);}}>${play?'暂停':index===last?'重播':'播放'}</button>
      <input type="range" aria-label="预览进度" min="0" max=${last} value=${index} onInput=${e=>jump(+e.target.value)}/>
      <span>${seconds(index,plan)} / ${plan.spec.duration} 秒</span></div>
    <h3>鸭子怎样做这个动作</h3>
    ${plan.segments.map(s=>html`<button class=${'teach-part '+(s===current?'active':'')} onClick=${()=>jump(Math.round((s.start+s.end)/2))}>
      <span>${seconds(s.start,plan)} 秒</span><span><b>${s.title}</b> · ${s.note}
      ${s.scale<1&&html`<small>按模型约束收小到 ${Math.round(s.scale*100)}%</small>`}
      ${(s.speed!==1||s.gain!==1)&&html`<small>节奏 ×${s.speed.toFixed(1)} · 幅度 ×${s.gain.toFixed(1)}</small>`}</span></button>`)}
  </section>`;
}

function save(plan){
  const url=URL.createObjectURL(new Blob([JSON.stringify(plan)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='duck-motion-preview.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(url),20000);
}

const providers={template:'本地动作模板',ollama:'Ollama · 本机',gemini:'Google Gemini',qwen:'通义千问 · 百炼',openai:'OpenAI',deepseek:'DeepSeek',custom:'自定义兼容接口'};
const defaults={gemini:'gemini-helium',qwen:'qwen-plus',openai:'gpt-4.1-mini',deepseek:'deepseek-flash'};
const prefKey='studio-motion-provider';
function preferences(){
  try{
    const data=JSON.parse(localStorage.getItem(prefKey));
    if(data&&Object.hasOwn(providers,data.provider))return data;
  }catch{}
  return {provider:'template'};
}

export function Teach({state,onNew}){
  const [text,setText]=useState(''),[robot,setRobot]=useState(''),[history,setHistory]=useState([]),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const [mode,setMode]=useState('auto');
  const [prefs,setPrefs]=useState(preferences),[models,setModels]=useState([]),[key,setKey]=useState(''),[notice,setNotice]=useState('');
  const {provider,model='',region='cn-beijing',workspace=''}=prefs;
  const cloud=provider!=='template'&&provider!=='ollama';
  const secure=window.isSecureContext;
  function change(patch){
    setNotice('');setError('');
    if(patch.provider||patch.region)setKey('');
    setPrefs(patch.provider?{provider:patch.provider,model:defaults[patch.provider]||''}:{...prefs,...patch});
  }
  function options(){
    if(provider==='template')return {};
    if(!model.trim())throw new Error('请先选择或填写模型名称');
    return {provider,model:model.trim(),...(cloud&&secure&&key.trim()?{api_key:key.trim()}:{}),
      ...(provider==='qwen'?{region,workspace:workspace.trim()}:{})};
  }
  function persist(){
    try{
      localStorage.setItem(prefKey,JSON.stringify({provider,model,region,workspace}));
      setNotice('已保存服务设置，密钥未写入浏览器存储。');
    }catch{setError('浏览器无法保存偏好。');}
  }
  async function check(scan=false){
    setBusy(true);setError('');setNotice('');
    try{
      if(scan){
        const data=await request('/api/choreography/models',{method:'POST',body:{}});
        setModels(data.models);
        if(!data.models.length)throw new Error('没有检测到已安装的本地语言模型');
        change({model:data.models.includes(model)?model:data.models[0]});
      }else{
        await request('/api/choreography/test',{method:'POST',body:options()});
        setNotice('连接成功，已收到可用的动作编排。');
      }
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const plan=history.at(-1);
  async function create(prompt,edit=false){
    if(busy||!prompt.trim())return;
    setBusy(true);setError('');
    try{
      const result=await request('/api/choreography',{method:'POST',body:{prompt,mode,...(mode==='explore'||(mode==='auto'&&/倒立|起身|恢复站立|站起来|爬起来|站回去|头朝下|头撑地|头顶地/.test(prompt))?{}:options()),robot_id:robot||null,previous:edit&&!plan?.goal?plan?.spec:null}});
      setHistory([...history.slice(-7),{...result,prompt}]);setText('');
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return html`<div class="page-enter"><div class="page-heading"><div><h1>教鸭子</h1><p>用一句话编排动作，按鸭子的关节调整幅度。</p></div><${Badge}>${mode==="explore"||plan?.goal?"本地目标识别":providers[provider]}<//></div>
    <div class="teach-grid"><section class="panel teach-input">
      <label>选择机器人<select disabled=${busy} value=${robot} onChange=${e=>{setRobot(e.target.value);setHistory([]);setError('');}}>
        <option value="">官方 Microduck</option>${state.robots?.map(r=>html`<option value=${r.id}>${r.name} · ${r.mass} g · ${r.id.slice(0,6)}</option>`)}</select></label>
      <label>教学模式<select value=${mode} disabled=${busy} onChange=${e=>{setMode(e.target.value);setHistory([]);setError('');setNotice('');}}>
        <option value="auto">自动识别</option><option value="explore">自主探索 · 倒立与起身</option><option value="imitate">模仿学习 · 跟随轨迹</option>
      </select></label>
      ${mode!=='explore'&&html`<label>动作理解方式<select disabled=${busy} value=${provider} onChange=${e=>change({provider:e.target.value})}>
        ${Object.entries(providers).map(([id,title])=>html`<option value=${id}>${title}</option>`)}
      </select></label>
      ${provider==='qwen'&&html`<label>服务地域<select disabled=${busy} value=${region} onChange=${e=>change({region:e.target.value,workspace:''})}>
        <option value="cn-beijing">北京</option><option value="ap-southeast-1">新加坡</option>
        <option value="us-east-1">弗吉尼亚</option><option value="ap-northeast-1">东京</option></select></label>
        <label>业务空间 ID<input disabled=${busy} value=${workspace} placeholder="新域名请填写 Workspace ID" onInput=${e=>change({workspace:e.target.value})}/></label>`}
      ${provider==='ollama'&&html`<button class="btn" disabled=${busy} onClick=${()=>check(true)}>检测本地 Ollama</button>`}
      ${provider!=='template'&&html`<label>模型名称<input disabled=${busy} value=${model} list="studio-models" placeholder="填写已开通的模型 ID" onInput=${e=>change({model:e.target.value})}/></label>
        <datalist id="studio-models">${provider==='ollama'&&models.map(m=>html`<option value=${m}/>`)}</datalist>`}
      ${cloud&&html`<label>API Key<input type="password" autocomplete="off" disabled=${busy||!secure} value=${key} placeholder=${secure?'留空使用训练主机环境变量':'请使用本机地址或 HTTPS 输入密钥'} onInput=${e=>{setKey(e.target.value);setNotice('');}}/></label>
        ${provider==='custom'&&html`<small>接口地址由训练主机的 STUDIO_AI_BASE_URL 指定，仅接受 HTTPS。</small>`}
        <small>测试和生成会调用所选服务，可能产生费用。生成时发送动作描述和上次编排参数，不上传机械模型或训练文件。输入的密钥仅在当前页面使用。</small>`}
      <div class="teach-tools">
        ${provider!=='template'&&html`<button class="btn" disabled=${busy} onClick=${()=>check()}>测试连接</button>`}
        <button class="btn" disabled=${busy} onClick=${persist}>保存设置</button>
      </div>
      `}
      ${notice&&html`<small role="status">${notice}</small>`}
      <label>希望鸭子做什么？<textarea rows="4" maxlength="400" disabled=${busy} value=${text} onInput=${e=>setText(e.target.value)} placeholder=${mode==='explore'||plan?.goal?'例如：倒立保持 0.5 秒，然后起身站稳':plan?'例如：滑步再明显一点，或最后加一个鞠躬':'例如：跳一段太空步舞，120 BPM，15 秒'} /></label>
      <div class="teach-tools"><button class="btn primary" disabled=${busy||!text.trim()} onClick=${()=>create(text,!!plan)}>${busy?'正在适配…':mode==='explore'||plan?.goal?'生成探索目标':plan?'修改这段动作':'生成动作'}</button>
        ${plan&&!plan.goal&&html`<button class="btn" disabled=${busy||!text.trim()} onClick=${()=>create(text)}>重新编排</button>`}
        ${history.length>1&&html`<button class="btn" disabled=${busy} onClick=${()=>setHistory(history.slice(0,-1))}>撤销</button>`}</div>
      ${error&&html`<p role="alert">${error}</p>`}
      ${mode!=='imitate'&&html`<h3>自主探索 · 仅仿真</h3>
        <p>从目标和奖励学习，不预设动作轨迹。使用官方全身碰撞模型和 HD1910 驱动，已知目标在本地识别。</p>
        ${['鸭子倒立，然后起身，恢复到站立','倒地后自己爬起来'].map(t=>html`<button class="teach-example" disabled=${busy} onClick=${()=>create(t)}>${t}</button>`)}`}
      ${mode!=='explore'&&!plan?.goal&&html`<h3>${plan?'试着继续修改':'模仿学习 · 点击示例预览'}</h3>
      ${(plan?['整体慢一点','幅度小一点','最后加一个鞠躬']:examples).map(t=>html`<button disabled=${busy} class="teach-example" onClick=${()=>create(t,!!plan)}>${t}</button>`)}
      ${plan&&html`<p>最近指令 · ${plan.prompt}</p><b>${plan.mass} g · ${plan.spec.bpm} BPM · ${plan.names.length} 个关节</b>
        <button class="btn primary full" disabled=${busy||state.mode!=='real'||!state.environment?.ready} onClick=${()=>onNew({motion:plan.motion,robot_id:plan.robot_id,recipe_id:'hd1910-flat',kind:'smoke'})}>用这段动作训练 →</button>
        <small>先用 64 个环境短试跑 5 轮。正式训练沿用这段轨迹和机器人，策略仅供仿真。</small>
        <button class="btn full" onClick=${()=>save(plan)}>保存参考轨迹 JSON</button>`}
      <p>${provider!=="template"?"语言模型将描述编排为以下动作。":"按关键词识别"}点头、滑步、摇摆、摇头、转圈、歪头、鞠躬、踏步和弹膝。只编排识别到的动作。时长 2–45 秒，每段至少 2 秒，节奏 60–150 BPM。</p>
      <p>逐帧筛查关节范围、角速度、模型接触和足高差。尚未验证动态平衡、扭矩或真机安全。轨迹仅供预览，不能直接控制舵机。</p>
      ${robot&&html`<p>筛查使用所选机器人的 MJCF，画面使用官方简化外形。</p>`}
      `}
    </section>
    ${plan?.goal?html`<section class="panel teach-output">
      <span class="eyebrow">目标驱动 · 每次尝试 ${plan.spec.duration} 秒</span>
      <h2>${plan.goal==='invert'?'倒立并恢复站立':'倒地后起身'}</h2>
      <p>${plan.prompt}</p>
      ${plan.segments.map((part,i)=>html`<div class="teach-part"><span>阶段 ${i+1}</span><span><b>${part.title}</b><br/>${part.note}</span></div>`)}
      <p class="goal-warning">训练前评估 · ${state.goal_preflight?.[plan.goal]?.[61]?.verdict||'仅限仿真'}<br/>${state.goal_preflight?.[plan.goal]?.[61]?.mechanics}</p>
      <button class="btn primary full" disabled=${busy||state.mode!=='real'||!state.environment?.ready} onClick=${()=>onNew({motion:plan.motion,recipe_id:'hd1910-flat',kind:'smoke'})}>配置探索训练 →</button>
    </section>`:plan?html`<${Stage} key=${history.length+plan.prompt+JSON.stringify(plan.spec)} plan=${plan}/>`:html`<section class="panel teach-empty"><img src="/duck.svg" width="108" alt=""/><h2>${mode==="explore"?"让鸭子自己探索起身": "试试让鸭子跳一段舞"}</h2><p>${mode==="explore"?"选择左侧目标，查看各阶段的成功条件。":"可以描述舞步，也可以试试「倒立后恢复站立」。"}</p></section>`}
    </div></div>`;
}
