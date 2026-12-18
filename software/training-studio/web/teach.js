import {html,useState,useEffect,useRef} from '/shared/vendor/preact-htm.module.js';
import {request} from './client.js';
import {Badge} from './ui.js';

const examples=['跳一段 15 秒的太空步舞，先点头，再滑步、摇摆、转圈，最后定格','先挥手打招呼，再鞠躬','原地踏步，再左右摇头，最后歪头'];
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

export function Teach({state}){
  const [text,setText]=useState(''),[robot,setRobot]=useState(''),[history,setHistory]=useState([]),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const plan=history.at(-1);
  async function create(prompt,edit=false){
    if(busy||!prompt.trim())return;
    setBusy(true);setError('');
    try{
      const result=await request('/api/choreography',{method:'POST',body:{prompt,robot_id:robot||null,previous:edit?plan?.spec:null}});
      setHistory([...history.slice(-7),{...result,prompt}]);setText('');
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return html`<div class="page-enter"><div class="page-heading"><div><h1>教鸭子</h1><p>用一句话编排动作，按鸭子的关节调整幅度。</p></div><${Badge}>本地动作模板<//></div>
    <div class="teach-grid"><section class="panel teach-input">
      <label>选择机器人<select disabled=${busy} value=${robot} onChange=${e=>{setRobot(e.target.value);setHistory([]);setError('');}}>
        <option value="">官方 Microduck</option>${state.robots?.map(r=>html`<option value=${r.id}>${r.name} · ${r.mass} g · ${r.id.slice(0,6)}</option>`)}</select></label>
      <label>希望鸭子做什么？<textarea rows="4" maxlength="400" disabled=${busy} value=${text} onInput=${e=>setText(e.target.value)} placeholder=${plan?'例如：滑步再明显一点，或最后加一个鞠躬':'例如：跳一段太空步舞，120 BPM，15 秒'} /></label>
      <div class="teach-tools"><button class="btn primary" disabled=${busy||!text.trim()} onClick=${()=>create(text,!!plan)}>${busy?'正在适配…':plan?'修改这段动作':'生成动作'}</button>
        ${plan&&html`<button class="btn" disabled=${busy||!text.trim()} onClick=${()=>create(text)}>重新编排</button>`}
        ${history.length>1&&html`<button class="btn" disabled=${busy} onClick=${()=>setHistory(history.slice(0,-1))}>撤销</button>`}</div>
      ${error&&html`<p role="alert">${error}</p>`}
      <h3>${plan?'试着继续修改':'点击示例直接预览'}</h3>
      ${(plan?['整体慢一点','幅度小一点','最后加一个鞠躬']:examples).map(t=>html`<button disabled=${busy} class="teach-example" onClick=${()=>create(t,!!plan)}>${t}</button>`)}
      ${plan&&html`<p>最近指令 · ${plan.prompt}</p><b>${plan.mass} g · ${plan.spec.bpm} BPM · ${plan.names.length} 个关节</b>
        <button class="btn full" onClick=${()=>save(plan)}>保存参考轨迹 JSON</button>`}
      <p>按关键词识别点头、滑步、摇摆、摇头、转圈、歪头、鞠躬、踏步和弹膝。只编排识别到的动作。时长 2–45 秒，每段至少 2 秒，节奏 60–150 BPM。</p>
      <p>逐帧筛查关节范围、角速度、模型接触和足高差。尚未验证动态平衡、扭矩或真机安全。轨迹仅供预览，不能直接控制舵机。</p>
      ${robot&&html`<p>筛查使用所选机器人的 MJCF，画面使用官方简化外形。</p>`}
    </section>
    ${plan?html`<${Stage} key=${history.length+plan.prompt+JSON.stringify(plan.spec)} plan=${plan}/>`:html`<section class="panel teach-empty"><img src="/duck.svg" width="108" alt=""/><h2>试试让鸭子跳一段舞</h2><p>它会用歪头代替挥手，用转头扭髋代替整圈旋转。</p></section>`}
    </div></div>`;
}
