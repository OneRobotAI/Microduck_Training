import {html,useState,useEffect} from '/shared/vendor/preact-htm.module.js';
import {DuckStage,Icon} from './ui.js';
import {download,request} from './client.js';

const formats=[
  ['urdf','URDF','机器人结构与运动学','包含关节、惯量和 STL 网格。根部固定，速度上限暂填 0。使用前需设置速度和自碰撞过滤。'],
  ['mjcf','MJCF','MuJoCo 物理仿真','原始 robot_walk.xml 与 STL 网格。解压后打开 XML，保留 assets 目录。'],
  ['glb','GLB','三维展示与分享','单文件，保留零件层级和颜色。用于查看外观，不含物理约束。']
];
export function Robot({state,onNew}){
  const [info,setInfo]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState('');
  useEffect(()=>{request('/api/robot/info').then(setInfo).catch(e=>setError(e.message));},[]);
  async function save(kind){
    setBusy(kind);setError('');
    try{await download('/api/robot/'+kind,'microduck-'+kind+(kind==='glb'?'.glb':'.zip'));}
    catch(e){setError(e.message);}
    finally{setBusy('');}
  }
  return html`<div class="page-enter"><div class="page-heading"><div><h1>机械模型</h1><p>Microduck · 官方行走参考模型</p></div></div>
    ${state.mode==="real"&&html`<${ImportRobot} state=${state} onNew=${onNew}/>`}
    <section class="panel robot-reference"><div><${DuckStage} allowDemoMotion=${false}/></div>
    <div><span class="eyebrow">训练引擎 / robot_walk.xml</span><h2>${info?info.links+' 个刚体 · '+info.joints+' 个关节 · '+info.mass+' g':'行走参考模型'}</h2>
    <p>左侧为简化外观示意。三个文件均从本地训练引擎生成，不含 HD1910 运行时驱动或自制机身参数。</p></div></section>
    ${error&&html`<p role="alert">${error}</p>`}
    <div class="robot-formats">${formats.map(([kind,title,label,desc])=>html`<section class="panel" key=${kind}><span class="eyebrow">${label}</span><h2>${title}</h2><p>${desc}</p>
    <button class="btn full" disabled=${!info||!!busy} onClick=${()=>save(kind)}><${Icon} name="download"/>${busy===kind?'正在生成…':'导出 '+title+(kind==='glb'?'':' 压缩包')}</button></section>`)}</div></div>`;
}

function ImportRobot({state,onNew}){
  const [draft,setDraft]=useState(null),[data,setData]=useState(null),[busy,setBusy]=useState(''),[error,setError]=useState(''),[saved,setSaved]=useState(null);
  async function perform(message,fn){
    setBusy(message);setError('');
    try{await fn();}catch(e){setError(e.message);}finally{setBusy('');}
  }
  function upload(file){
    if(!file)return;
    perform('解析 STEP…',async()=>{
      setDraft(null);setSaved(null);
      const d=await request('/api/robot/step',{method:'POST',body:file});
      setData({draft:d.id,name:file.name.replace(/\.ste?p$/i,'').slice(0,50),mapping:d.parts.map(()=>''),grams:d.links.map(l=>l.grams),positions:d.links.map(l=>l.pos)});
      setDraft(d);
    });
  }
  function update(key,index,value){
    const next=data[key].slice();next[index]=value;setData({...data,[key]:next});
  }
  const robots=(state.robots||[]).slice();
  if(saved&&!robots.some(r=>r.id===saved.id))robots.push(saved);
  return html`<section class="panel cad-editor"><h2>我的机器人</h2>
    ${robots.map(r=>html`<div class="cad-row" key=${r.id}><b>${r.name} · ${r.mass} g · ${r.id.slice(0,6)}</b>
      ${formats.map(([kind,label])=>html`<button class="btn" disabled=${!!busy} onClick=${()=>perform('导出中…',()=>download('/api/robot/'+r.id+'/'+kind,r.id.slice(0,6)+'-'+kind+(kind==='glb'?'.glb':'.zip')))}>${label}</button>`)}
      <button class="btn primary" onClick=${()=>onNew({robot_id:r.id,recipe_id:'hd1910-flat',kind:'smoke'})}>平地行走短试跑</button></div>`)}
    <h3>导入 STEP · 沿用官方 14 关节骨架</h3>
    <p>仅导入可信的 STEP / STP 装配体（最多 50 MB、300 个封闭实体）。请在 CAD 中对齐官方零位，Z 轴向上，躯干原点在 (0, 0, 120) mm。预览图始终展示官方参考模型。</p>
    <input type="file" aria-label="选择 STEP" accept=".step,.stp" disabled=${!!busy} onChange=${e=>{upload(e.target.files[0]);e.target.value='';}}/>
    ${draft&&html`<fieldset disabled=${!!busy}>
      <label>版本名称 <input maxlength="50" value=${data.name} onInput=${e=>setData({...data,name:e.target.value})}/></label>
      <p>将实体分配给刚体。同一刚体的实体合并，整体替换原零件；未分配的刚体保留官方数据。坐标和尺寸单位为 mm。</p>
      <div class="cad-scroll">${draft.parts.map((p,i)=>html`<label class="cad-row">实体 ${i+1} · 尺寸 ${p.size.join(' × ')} · 中心 ${p.center.join(', ')}
        <select value=${data.mapping[i]} onChange=${e=>update('mapping',i,e.target.value)}><option value="">忽略此实体</option>
        ${draft.links.map(l=>html`<option value=${l.name}>${l.name}</option>`)}</select></label>`)}</div>
      <p>质量默认沿用原件，请填写替换后的总质量。按均匀密度计算重心和惯量。位置为相对父级的 X / Y / Z，沿用原关节轴和限位。仅替换已有碰撞体，使用合并网格的凸包。</p>
      <div class="cad-scroll">${draft.links.map((l,i)=>html`<div class="cad-row"><b>${l.name}</b>
        <label>质量 g <input type="number" step="any" disabled=${!data.mapping.includes(l.name)} value=${data.grams[i]} onInput=${e=>update('grams',i,e.target.value)}/></label>
        ${['X','Y','Z'].map((axis,j)=>html`<label>${axis} <input type="number" step="any" value=${data.positions[i][j]} onInput=${e=>update('positions',i,data.positions[i].map((v,k)=>k===j?e.target.value:v))}/></label>`)}</div>`)}</div>
      <button class="btn primary" disabled=${!data.mapping.some(Boolean)} onClick=${()=>perform('生成与检查模型…',async()=>{setSaved(await request('/api/robot/build',{method:'POST',body:data}));setDraft(null);})}>生成独立仿真版本</button>
    </fieldset>`}
    ${busy&&html`<p role="status">${busy}</p>`}${error&&html`<p role="alert">${error}</p>`}
  </section>`;
}
