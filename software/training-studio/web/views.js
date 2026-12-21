import {html,useState,useEffect,useRef} from '/shared/vendor/preact-htm.module.js';
import {Icon,Badge,Status,Empty,Stat,Chart,DuckStage,RunTable} from './ui.js';
import {modelGroups,recommendCheckpoint,runActions,actionPayload,formatNumber,elapsed,dateText,statusText,CONFIG_FIELDS,comparisonCandidates,recipeTitle,skillSummary,runDraft,metersToCm,defaultsFor,hasMatchingSmoke} from './state.js';
import {request,download} from './client.js';
import {ActionLabEntry,SkillSummary,EvaluationSummary} from './skillform.js';
import {ResourcePanel} from './resources.js';

export function Experiments({state,onSelect,onNew,onCompare,onDeleted}) {
  const [filter,setFilter]=useState('all'),[search,setSearch]=useState('');
  const runs=(state.runs||[]).filter(r=>(filter==='all'||r.kind===filter)&&r.name.toLowerCase().includes(search.toLowerCase()));
  const [checked,setChecked]=useState([]),[targets,setTargets]=useState([]);
  const [mode,setMode]=useState('record'),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const dialog=useRef(null);
  const eligible=r=>r.id!==state.active_run_id && !['starting','running','paused','stopping'].includes(r.status) && r.operation?.status!=='running';
  const available=runs.filter(eligible), chosen=available.filter(r=>checked.includes(r.id));
  const openDelete=items=>{
    setTargets(items);setMode('record');setError('');dialog.current.showModal();
  };
  const remove=async()=>{
    setBusy(true);setError('');
    try {
      const {deleted}=await request('/api/runs/delete',{method:'POST',body:{ids:targets.map(r=>r.id),mode}});
      setChecked([]);dialog.current.close();onDeleted(deleted,mode);
    } catch(e){setError(e.message);}
    finally{setBusy(false);}
  };
  const management={
    header:html`<input type="checkbox" aria-label="全选可删除实验" disabled=${!available.length}
      checked=${available.length>0&&chosen.length===available.length}
      onChange=${e=>setChecked(e.target.checked?available.map(r=>r.id):[])}/>`,
    row:r=>html`<div class="run-management">
      <input type="checkbox" aria-label=${'选择 '+r.name} disabled=${!eligible(r)} checked=${eligible(r)&&checked.includes(r.id)}
        onChange=${e=>setChecked(e.target.checked?[...checked,r.id]:checked.filter(id=>id!==r.id))}/>
      <button class="icon-button" disabled=${!eligible(r)} title=${eligible(r)?'删除实验':'请先停止训练或等待操作完成'}
        aria-label=${'删除 '+r.name} onClick=${()=>openDelete([r])}><${Icon} name="trash" size=${16}/></button>
    </div>`
  };
  const confirmation=html`<dialog class="delete-dialog" ref=${dialog} aria-labelledby="delete-title" onCancel=${e=>{if(busy)e.preventDefault();}}>
    <h2 id="delete-title">删除 ${targets.length} 个实验？</h2>
    <ul>${targets.map(r=>html`<li key=${r.id}>${r.name} · ${r.id}</li>`)}</ul>
    <p>删除后无法在 Studio 中查看或续训。删除短试跑记录可能需要重新试跑。</p>
    <label><input type="radio" name="delete-mode" checked=${mode==='record'} disabled=${busy} onChange=${()=>setMode('record')}/>仅删除记录，保留所有文件</label>
    <label><input type="radio" name="delete-mode" checked=${mode==='purge'} disabled=${busy} onChange=${()=>setMode('purge')}/>彻底删除记录、日志、检查点和导出文件</label>
    ${mode==='purge'&&html`<strong>文件无法恢复。已另行下载的副本不受影响。</strong>`}
    ${error&&html`<p role="alert">${error}</p>`}
    <footer><button class="btn" disabled=${busy} onClick=${()=>dialog.current.close()}>取消</button>
      <button class="btn delete-confirm" disabled=${busy} onClick=${remove}>${busy?'删除中…':mode==='purge'?'确认彻底删除':'确认删除记录'}</button></footer>
  </dialog>`;
  return html`<div class="page-enter"><div class="page-heading"><div><h1>训练记录<span class="title-dot">.</span></h1><p>每一次尝试，都有参数、曲线和模型记录。</p></div><button class="btn primary" onClick=${()=>onNew()}><${Icon} name="plus"/>新建训练</button></div><div class="stat-grid three"><${Stat} label="全部实验" value=${state.runs.length} icon="flask"/><${Stat} label="正在运行" value=${state.runs.filter(r=>['running','starting','paused'].includes(r.status)).length} icon="play"/><${Stat} label="已完成" value=${state.runs.filter(r=>r.status==='completed').length} icon="check"/></div><section class="panel"><div class="panel-head experiments-toolbar"><div class="segmented"><button class=${filter==='all'?'active':''} onClick=${()=>setFilter('all')}>全部</button><button class=${filter==='train'?'active':''} onClick=${()=>setFilter('train')}>正式训练</button><button class=${filter==='smoke'?'active':''} onClick=${()=>setFilter('smoke')}>短试跑</button></div><input class="search-input" type="search" placeholder="搜索实验名称" aria-label="搜索实验" value=${search} onInput=${e=>setSearch(e.target.value)}/></div>${runs.length?html`${chosen.length>0&&html`<button class="btn delete-batch" onClick=${()=>openDelete(chosen)}>删除选中实验（${chosen.length}）</button>`}<${RunTable} runs=${runs} onSelect=${onSelect} management=${management}/>`:html`<${Empty} title=${search?'没有找到这个实验':'还没有训练记录'}>从短试跑开始，记录你的第一次尝试。<//>`}</section>${confirmation}${state.runs.filter(r=>r.kind==='train').length>1&&html`<button class="btn compare-entry" onClick=${()=>onCompare(state.runs.find(r=>r.kind==='train'))}><${Icon} name="compare"/>选择两个实验进行比较</button>`}</div>`;
}

const favoritesKey='microduck.model-favorites.v1';
function loadFavorites(){
  try {
    const ids=JSON.parse(localStorage.getItem(favoritesKey)||'[]');
    return new Set(Array.isArray(ids)?ids:[]);
  } catch {return new Set();}
}

export function Models({state,onNew,onModelChange}) {
  const dialog=useRef(null);
  const [target,setTarget]=useState(null),[mode,setMode]=useState('hide');
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const [favorites,setFavorites]=useState(loadFavorites),[filter,setFilter]=useState('精选');
  const [storageError,setStorageError]=useState(false);
  const source=modelGroups(state.runs,favorites);
  const hidden=source.flatMap(g=>g.items.filter(m=>m.cp.warehouse_hidden));
  const groups=source.map(g=>({...g,items:g.items.filter(m=>!m.cp.warehouse_hidden)})).filter(g=>g.items.length);
  const all=groups.flatMap(g=>g.items), featured=all.filter(m=>m.tags.length);
  const visible=filter==='精选'?featured:featured.filter(m=>m.tags.includes(filter));
  const toggle=key=>{
    const next=new Set(favorites);
    if(next.has(key))next.delete(key);else next.add(key);
    setFavorites(next);
    try {localStorage.setItem(favoritesKey,JSON.stringify([...next]));setStorageError(false);}
    catch {setStorageError(true);}
  };
  const favorite=({key,cp,run})=>html`<button class="icon-button favorite-model" aria-pressed=${favorites.has(key)}
    aria-label=${'收藏 '+run.name+' '+cp.name} title=${favorites.has(key)?'取消收藏':'收藏模型'} onClick=${()=>toggle(key)}>
    <${Icon} name="heart" size=${19}/></button>`;
  const locked=m=>state.active_run_id===m.run.id||m.run.operation?.status==='running'||
    !['completed','stopped','failed','interrupted'].includes(m.run.status);
  const removeButton=m=>html`<button class="icon-button remove-model" disabled=${busy||locked(m)}
    title=${locked(m)?'请等待实验操作结束':'删除模型'} aria-label=${'删除 '+m.run.name+' '+m.cp.name}
    onClick=${()=>{setTarget(m);setMode('hide');setError('');dialog.current.showModal();}}>
    <${Icon} name="trash" size=${17}/></button>`;
  const changeModel=async(m,action)=>{
    setBusy(true);setError('');if(action==='restore')setTarget(null);
    try {
      const {run,warning}=await request('/api/runs/'+m.run.id+'/checkpoint/delete',
        {method:'POST',body:{checkpoint_id:m.cp.id,mode:action}});
      if(action==='purge'&&favorites.has(m.key))toggle(m.key);
      if(action==='restore')setFilter('精选');
      dialog.current.close();setTarget(null);
      onModelChange(run,{hide:'已从模型仓库移除，可在下方恢复',restore:'模型已恢复到全部检查点',purge:'已彻底删除该模型及其文件'}[action],warning);
    } catch(e){setError(e.message);}
    finally{setBusy(false);}
  };
  const confirmation=html`<dialog ref=${dialog} class="delete-dialog" aria-labelledby="delete-model-title"
    onCancel=${e=>{if(busy)e.preventDefault();}}>
    <h2 id="delete-model-title">删除模型？</h2>
    <p>${target?.run.name} · ${target?.run.id}</p><b>${target?.cp.name}</b>
    <label><input type="radio" name="model-mode" checked=${mode==='hide'} disabled=${busy} onChange=${()=>setMode('hide')}/>仅从仓库移除，保留文件和训练记录，可恢复</label>
    <label><input type="radio" name="model-mode" checked=${mode==='purge'} disabled=${busy} onChange=${()=>setMode('purge')}/>彻底删除该检查点、回放和导出包</label>
    ${mode==='purge'&&html`<strong>此操作无法撤销。不能再从这个检查点续训，已下载的副本不受影响。</strong>`}
    ${error&&target&&html`<p role="alert">${error}</p>`}
    <footer><button class="btn" disabled=${busy} onClick=${()=>dialog.current.close()}>取消</button>
      <button class="btn delete-confirm" disabled=${busy||!target} onClick=${()=>changeModel(target,mode)}>${busy?'处理中…':mode==='purge'?'确认彻底删除':'确认移除'}</button></footer>
  </dialog>`;
  const link=({key})=>'#/runs/'+key;
  return html`<div class="page-enter">
    <div class="page-heading"><div><h1>模型仓库<span class="title-dot">.</span></h1>
      <p>精选推荐、已导出、训练完成时保存的模型和你的收藏。收藏仅保存在当前浏览器。</p></div>
      <${Badge}>${featured.length} 个精选 · ${all.length} 个检查点<//></div>
    ${storageError&&html`<p role="alert">浏览器无法保存收藏，离开本页后更改可能丢失。</p>`}
    ${confirmation}
    ${hidden.length>0&&html`<details class="panel model-archive removed-models"><summary>已移除 · ${hidden.length}</summary>
      ${error&&!target&&html`<p role="alert">${error}</p>`}
      ${hidden.map(m=>html`<div class="archive-row" key=${m.key}><span>${m.run.name} · ${m.cp.name}</span>
        <button class="btn small" disabled=${busy||locked(m)} onClick=${()=>changeModel(m,'restore')}>恢复</button></div>`)}
    </details>`}
    ${!all.length&&hidden.length?html`<p class="panel model-none">仓库中暂无模型，展开「已移除」可以恢复。</p>`:!all.length?html`<section class="panel"><${Empty} icon="box" title="这里将收藏小鸭子的进步" action=${html`<button class="btn primary" onClick=${()=>onNew()}>开始一次训练<${Icon} name="arrow"/></button>`}>正式训练保存检查点后，可以在这里找到它们。<//></section>`:html`
      <div class="model-filters" role="group" aria-label="筛选模型">
        ${['精选','推荐模型','已导出','最终模型','我的收藏'].map(tag=>html`<button class="btn small" aria-pressed=${filter===tag} onClick=${()=>setFilter(tag)}>${tag} · ${tag==='精选'?featured.length:featured.filter(m=>m.tags.includes(tag)).length}</button>`)}
      </div>
      ${!visible.length&&html`<p class="panel model-none">暂无符合条件的模型。展开下方的全部检查点，点击爱心即可收藏。</p>`}
      <div class="model-grid">${visible.map(m=>html`<article key=${m.key} class="panel model-card">
        <div class="model-cover"><${Icon} name="box" size=${38}/><span class="model-cover-step">${formatNumber(m.cp.iteration,0)}<small>训练轮次</small></span>${favorite(m)}${removeButton(m)}</div>
        <div class="model-card-content">
          <div class="model-tags">${m.tags.map(tag=>html`<${Badge} tone=${tag==='推荐模型'?'amber':'neutral'}>${tag}<//>`)}</div>
          <h3>${m.run.name}</h3><p>${recipeTitle(m.run,state.recipes)} · ${m.run.mode==='demo'?'演示记录':m.cp.name}</p>
          ${m.run.skill&&html`<p class="model-skill-summary">${skillSummary(m.run.skill)}</p>`}
          <div class="model-evidence"><span>${m.cp.video_url?(m.run.mode==='demo'?'有演示回放':'已有评估回放'):'尚未评估'} · 真机验证未记录</span></div>
          <a class="btn full" href=${link(m)}>查看检查点 <${Icon} name="arrow" size=${15}/></a>
        </div></article>`)}</div>
      <details class="panel model-archive"><summary>全部检查点 · ${all.length}</summary>
        ${groups.map(g=>html`<details key=${g.run.id}><summary>${g.run.name} · ${g.items.length} 个 <${Status} run=${g.run}/></summary>
          ${g.items.map(m=>html`<div class="archive-row" key=${m.key}>
            <a href=${link(m)}>第 ${formatNumber(m.cp.iteration,0)} 轮 · ${m.cp.name}</a>
            <small>${m.tags.join(' · ')}</small>${favorite(m)}${removeButton(m)}
          </div>`)}
        </details>`)}
      </details>`}
  </div>`;
}

export function Environment({state,onRefresh,busy}) {
  const env=state.environment||{},gpu=env.gpu;
  return html`<div class="page-enter"><div class="page-heading"><div><h1>运行环境<span class="title-dot">.</span></h1><p>训练在这里运行，浏览器负责查看和控制。</p></div><button class="btn" onClick=${onRefresh} disabled=${busy}><${Icon} name="refresh"/>重新检测</button></div><div class="environment-grid"><section class="panel environment-main"><div class="environment-hero"><span class="environment-icon"><${Icon} name="chip" size=${35}/></span><div><${Badge} tone=${state.mode==='demo'?'amber':env.ready?'green':'red'}>${state.mode==='demo'?'演示环境':env.ready?'训练环境就绪':'需要准备训练环境'}<//><h2>${state.mode==='demo'?'先把流程走一遍':typeof gpu==='string'?gpu:gpu?.name||'Linux GPU 训练环境'}</h2><p>${state.mode==='demo'?'无需显卡，体验任务创建、暂停、继续和导出。':'使用现有 HD1910 训练工程与冻结依赖。'}</p></div></div><div class="environment-checks">${(env.checks||[]).map(c=>html`<div><span class=${'check-icon '+(c.ok?'ok':'not-ok')}><${Icon} name=${c.ok?'check':'info'} size=${17}/></span><span><b>${c.name}</b><small>${c.detail}</small></span><${Badge} tone=${c.ok?'green':'neutral'}>${c.ok?'已就绪':'待准备'}<//></div>`)}</div><dl class="environment-meta"><div><dt>训练工程</dt><dd>${env.training_root||'../training'}</dd></div><div><dt>暂停能力</dt><dd>${env.pause_supported?'支持暂停与继续':'当前环境不支持原地暂停'}</dd></div></dl></section><aside class="panel environment-help" id="usage-guide" tabindex="-1" aria-label="使用指南"><h2>使用指南 · 云电脑配置</h2><p>将仓库下载到已准备好的 Linux GPU 环境，先安装训练依赖，再启动训练台。</p><pre>${['cd software/training','uv sync --frozen --python 3.12','cd ../training-studio','../training/.venv/bin/python run.py'].join(String.fromCharCode(10))}</pre><p>通过 SSH 转发端口后，在本机浏览器打开训练台：</p><pre>ssh -L 8093:127.0.0.1:8093 用户@云电脑</pre><a class="btn full" href="https://github.com/fanhao375/microduck-replica" target="_blank" rel="noopener noreferrer"><${Icon} name="file"/>项目与训练说明</a><div class="notice compact amber"><${Icon} name="info" size=${16}/><span>暂停训练不会释放显存，也不会自动关闭云电脑或停止平台计费。</span></div></aside></div></div>`;
}

export function Compare({state,initial,onClose}) {
  const baseId=initial?.id||state.runs.find(r=>r.kind==='train')?.id,[leftId,setLeftId]=useState(baseId),[rightId,setRightId]=useState(''),[left,setLeft]=useState(null),[right,setRight]=useState(null),[error,setError]=useState('');
  const base=state.runs.find(r=>r.id===leftId),candidates=comparisonCandidates(state.runs,base);
  const effectiveRight=candidates.some(r=>r.id===rightId)?rightId:candidates[0]?.id;
  const modal=useRef(null);
  useEffect(()=>{let active=true;setError('');setLeft(null);setRight(null);if(leftId)request(`/api/runs/${leftId}`).then(r=>{if(active)setLeft(r);}).catch(e=>{if(active)setError(e.message);});if(effectiveRight)request(`/api/runs/${effectiveRight}`).then(r=>{if(active)setRight(r);}).catch(e=>{if(active)setError(e.message);});return()=>{active=false;};},[leftId,effectiveRight]);
  useEffect(()=>{const previous=document.activeElement;modal.current?.focus();const key=e=>{if(e.key==='Escape')onClose();if(e.key==='Tab'){const nodes=[...modal.current.querySelectorAll('button,select')].filter(n=>!n.disabled&&n.offsetParent!==null);const first=nodes[0],last=nodes.at(-1);if(e.shiftKey&&(document.activeElement===first||document.activeElement===modal.current)){e.preventDefault();last?.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}}};document.addEventListener('keydown',key);const old=document.body.style.overflow;document.body.style.overflow='hidden';return()=>{document.removeEventListener('keydown',key);document.body.style.overflow=old;previous?.focus();};},[]);
  return html`<div class="modal-backdrop" onClick=${e=>{if(e.target===e.currentTarget)onClose();}}><section ref=${modal} tabindex="-1" class="compare-modal" role="dialog" aria-modal="true" aria-labelledby="compare-title"><header class="drawer-header"><div><h2 id="compare-title">这一次，有什么不同？</h2><p>比较相同任务与运行模式的正式训练。</p></div><button class="icon-button" aria-label="关闭实验比较" onClick=${onClose}><${Icon} name="close"/></button></header><div class="compare-content"><div class="compare-selectors"><label>实验 A<select value=${leftId} onChange=${e=>setLeftId(e.target.value)}>${state.runs.filter(r=>r.kind!=='smoke').map(r=>html`<option value=${r.id}>${r.name}</option>`)}</select></label><span><${Icon} name="compare"/></span><label>实验 B<select value=${effectiveRight||''} onChange=${e=>setRightId(e.target.value)} disabled=${!candidates.length}>${!candidates.length&&html`<option value="">暂无可比较的实验</option>`}${candidates.map(r=>html`<option value=${r.id}>${r.name}</option>`)}</select></label></div>${error&&html`<div class="notice red">${error}</div>`}${!candidates.length?html`<${Empty} icon="compare" title="还需要另一次正式训练">同一任务、同一运行模式的实验才能比较，短试跑不计入。<//>`:html`<h3>平均奖励</h3><${Chart} series=${[{name:left?.name||'实验 A',metrics:left?.metrics||[]},{name:right?.name||'实验 B',metrics:right?.metrics||[],color:'var(--yellow)'}]}/><div class="compare-legend"><span><i style="background:var(--blue)"/>${left?.name||'实验 A'}</span><span><i style="background:var(--yellow)"/>${right?.name||'实验 B'}</span></div><h3>参数变化</h3><div class="table-scroll"><table class="diff-table"><thead><tr><th>参数</th><th>实验 A</th><th>实验 B</th></tr></thead><tbody>${(left?.skill||right?.skill)&&[{key:'support_side',label:'支撑脚',show:v=>v==='left'?'左脚':v==='right'?'右脚':'—'},{key:'lift_height_m',label:'抬脚高度',show:v=>v===undefined?'—':`${formatNumber(metersToCm(v),2)} cm`},{key:'hold_seconds',label:'保持时间',show:v=>v===undefined?'—':`${formatNumber(v,1)} 秒`}].map(f=>html`<tr class=${left?.skill?.[f.key]!==right?.skill?.[f.key]?'changed':''}><td>${f.label}</td><td>${f.show(left?.skill?.[f.key])}</td><td>${f.show(right?.skill?.[f.key])}</td></tr>`)}${CONFIG_FIELDS.map(f=>html`<tr class=${left?.config?.[f.key]!==right?.config?.[f.key]?'changed':''}><td>${f.label}</td><td>${formatNumber(left?.config?.[f.key],6)}</td><td>${formatNumber(right?.config?.[f.key],6)}</td></tr>`)}</tbody></table></div><div class="notice compact"><${Icon} name="info" size=${16}/><span>动作目标不同会改变任务难度，奖励更高不一定代表动作更好。结合相同测试条件下的检查点回放与成功次数一起判断。</span></div>`}</div></section></div>`;
}

export function Overview({state,onNew,onSelect,onEnvironment,onActions}) {
  const runs=state.runs||[],first=state.recipes?.[0],smoke=hasMatchingSmoke(runs.filter(r=>!r.motion&&!r.robot_id),first?.id,state.mode,defaultsFor(first));
  return html`<div class="page-enter"><div class="page-heading"><div><h1>训练首页</h1><p>设置练习目标，观察训练，保存并评估模型。</p></div><button class="btn primary" onClick=${()=>onNew()}><${Icon} name="plus"/>新建训练</button></div>
    <div class="welcome-grid"><section class="panel welcome-stage"><div class="panel-head"><div><h2>Microduck <span class="muted">HD1910</span></h2></div><${Badge}>M6 仿真基线<//></div><${DuckStage} demo=${state.mode==='demo'}/><div class="stage-footer"><span><span class="green-dot"/>本地 CAD 资源 · 支持拖动旋转</span><span>模型外观示意</span></div></section>
    <section class="panel getting-started"><h2>开始第一次训练</h2><p class="intro-copy">推荐配方已经准备好，先检查环境，再开始学习基础步态。</p><div class="onboard-steps"><div class=${state.environment?.ready?'done':''}><span class="step-number">${state.environment?.ready?html`<${Icon} name="check" size=${15}/>`:'1'}</span><span><b>准备运行环境</b><small>${state.mode==='demo'?'演示环境已就绪':state.environment?.ready?'训练环境已就绪':'检查 Linux、GPU 和训练依赖'}</small></span><button class="icon-button" aria-label="查看运行环境" onClick=${onEnvironment}><${Icon} name="chevron" size=${15}/></button></div><div class=${smoke?'done':''}><span class="step-number">${smoke?html`<${Icon} name="check" size=${15}/>`:'2'}</span><span><b>完成一次短试跑</b><small>64 个环境 · 5 轮，只检查链路</small></span></div><div><span class="step-number">3</span><span><b>训练，观察，再比较</b><small>从保存的模型中找到进步</small></span></div></div><button class="btn primary full" onClick=${()=>onNew({kind:smoke?'train':'smoke'})}>${smoke?'开始正式训练':'开始第一次短试跑'}<${Icon} name="arrow" size=${17}/></button><p class="tiny muted center">训练时不需要保持机器人在线</p></section></div>
    <${ActionLabEntry} recipes=${state.recipes||[]} onBrowse=${onActions}/><div class="section-heading"><h2>选择一个练习方向</h2><span class="muted">为 HD1910 小鸭子准备</span></div><div class="recipe-grid">${(state.recipes||[]).filter(r=>!r.skill_defaults).map((r,i)=>html`<button class="recipe-card" onClick=${()=>onNew({recipe_id:r.id})}><span class=${'recipe-art '+(i?'terrain':'flat')}><${Icon} name=${i?'chart':'flask'} size=${28}/><span class="art-line"/></span><div><span class="recipe-card-top"><b>${r.title}</b>${!i&&html`<${Badge} tone="green">推荐起点<//>`}</span><p>${r.description||'使用任务配方，开始一次仿真训练。'}</p><span class="card-link">创建实验<${Icon} name="arrow" size=${15}/></span></div></button>`)}</div>
    <section class="panel recent-panel"><div class="panel-head"><h2>最近实验 <span class="count">${runs.length}</span></h2><span class="muted small-copy">每一次尝试都有记录</span></div>${runs.length?html`<${RunTable} runs=${runs.slice(0,6)} onSelect=${onSelect}/>`:html`<div class="empty-inline"><${Icon} name="flask"/><span>你的第一条训练记录，将出现在这里。</span></div>`}</section>
  </div>`;
}

function ResumeDialog({run,checkpoint,onClose,onStart,busy}) {
  const dialog=useRef(null);
  const [input,setInput]=useState(String(run.config.iterations));
  useEffect(()=>{dialog.current.showModal();},[]);
  const count=Number(input);
  const valid=Number.isInteger(count)&&count>=1&&count<=100000;
  const completed=checkpoint.iteration+(run.iteration_offset??(run.mode==='real'?1:0));
  const progress=run.progress;
  const measured=progress.iteration-(progress.total-run.config.iterations);
  const estimate=valid&&measured>0&&progress.elapsed_seconds>0
    ? elapsed(Math.ceil(progress.elapsed_seconds*count/measured)) : '暂无估算';
  return html`<dialog ref=${dialog} class="resume-dialog" aria-labelledby="resume-title" onClose=${onClose}>
    <form onSubmit=${e=>{e.preventDefault();if(valid&&!busy)onStart(count);}}>
      <h2 id="resume-title">从检查点继续训练</h2>
      <p>${checkpoint.name} · 已完成 ${formatNumber(completed,0)} 轮</p>
      <label for="additional-iterations">追加轮数</label>
      <div class="resume-presets">${[500,1000,2000,5000].map(n=>html`
        <button type="button" class="btn small" aria-pressed=${count===n} onClick=${()=>setInput(String(n))}>+${n}</button>`)}</div>
      <input id="additional-iterations" type="number" min="1" max="100000" step="1" required
        aria-describedby="resume-help" value=${input} onInput=${e=>setInput(e.target.value)}/>
      <small id="resume-help">可输入 1 至 100000 的整数。其他训练参数沿用原实验。</small>
      <div class="resume-summary" aria-live="polite">
        <div>预计累计 <b>${valid?formatNumber(completed+count,0)+' 轮':'—'}</b></div>
        <div>预计耗时 <b>${estimate}</b></div>
      </div>
      <small>按原实验的平均速度估算。续训将创建新实验，保留原检查点。</small>
      <footer><button type="button" class="btn" onClick=${onClose}>取消</button>
        <button type="submit" class="btn primary" disabled=${busy||!valid}>开始续训</button></footer>
    </form>
  </dialog>`;
}

function CheckpointRecommendation({run,best,selected,onPick}) {
  if (run.kind!=='train'||run.mode!=='real'||!run.checkpoints?.length) return null;
  if (!best) return html`<p class="pick-note">至少需要两个检查点各有连续 50 轮完整指标，才能推荐。</p>`;
  return html`<div class="checkpoint-pick">
    <div class="pick-main">
      <b>★ 推荐评估 · 第 ${formatNumber(best.checkpoint.iteration,0)} 轮</b>
      <span>平均奖励 <strong>${best.reward.toFixed(2)}</strong></span>
      <span>平均回合 <strong>${best.length.toFixed(1)} 步</strong></span>
      <span>奖励标准差 <strong>${best.deviation.toFixed(2)}</strong></span>
      <button class="btn small" disabled=${selected} onClick=${onPick}>${selected?'已选中推荐':'选中推荐'}</button>
    </div>
    <details><summary>推荐依据 · 已比较 ${best.count} / ${run.checkpoints.length} 个检查点</summary>
      按检查点当轮及此前 49 轮的表现排名。平均奖励占 60%，平均回合长度占 25%，奖励稳定性占 15%（标准差越小越好）。
      每个实验最多保留最近 2000 轮指标，数据不完整的检查点不参与。请结合评估回放判断步态和稳定性。
    </details>
  </div>`;
}

function SensorTrial({trial,invert}) {
  if(!trial)return html`<div class="notice compact">点击「评估回放」将运行原策略和传感器估算两次仿真，视频显示原策略。</div>`;
  return html`<div class="hardware-report">
    <strong>传感器估算对照 · ${trial.success?'仿真达标':'仿真未达标'} · ${trial.steps} 帧</strong>
    <div>${invert?'倒立 '+trial.inverted_seconds+' 秒 · ':''}站稳 ${trial.standing_seconds} 秒</div>
    <div>阶段偏差 ${trial.phase_mismatch_frames} 帧 · 提前达标 ${trial.false_ready_frames} 帧 · 关节目标限幅 ${trial.limited_targets} 次</div>
    ${trial.stop&&html`<div role="alert">${trial.stop}</div>`}
    <small>仅用角速度和重力方向估算阶段，按仿真接触和姿态独立评分。回放视频显示原策略。</small>
  </div>`;
}

function HardwareCheck({run,cp,disabled}) {
  const [report,setReport]=useState(null),[pending,setPending]=useState(false),[error,setError]=useState('');
  async function check(){
    setPending(true);setError('');setReport(null);
    try{
      setReport(await request('/api/runs/'+run.id+'/hardware-check',{method:'POST',body:{checkpoint_id:cp.id}}));
    }catch(e){setError(e.message);}finally{setPending(false);}
  }
  function save(){
    const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download=run.id+'-'+cp.id+'-hardware-check.json';a.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }
  return html`<div class="hardware-check">
    <div class="checkpoint-actions"><span class="muted small-copy">HD1910 · 第 ${cp.iteration} 轮 · 仅限仿真</span>
      <div><button class="btn small" disabled=${disabled||pending} onClick=${check}>${pending?'读取检查点…':'真机适配检查'}</button>
      <button class="btn small" disabled title="缺少自主探索控制接口及受控真机验证">导出真机部署包</button></div>
    </div>
    ${error&&html`<p class="notice red" role="alert">${error}</p>`}
    ${run.motion.input_dim===61?html`<div class="notice compact">61 维策略直接使用 HD1910 观测布局，13 维指令为空闲值。当前仅供仿真验证。</div>`:html`<${SensorTrial} trial=${cp.evaluation_summary?.sensor_bridge} invert=${run.motion.goal==='invert'}/>`}
    ${report&&html`<section class="hardware-report" aria-live="polite">
      <strong>暂不可部署 · ${cp.name}</strong>
      ${report.checks.map(item=>html`<div class="hardware-row"><b>${item.label}</b>
        <span>${item.passed===null?'待验证':item.passed?'通过':'未通过'}</span><span>${item.detail}</span></div>`)}
      <div class="notice amber compact">${report.reason}</div>
      <button class="btn small" onClick=${save}>下载检查报告</button>
      <button class="text-button" onClick=${()=>setReport(null)}>收起报告</button>
    </section>`}
  </div>`;
}

export function RunView({state,run,initialCheckpoint,onNew,onAction,busy,onSelect,onCompare}) {
  const [metric,setMetric]=useState('reward'),[checkpointId,setCheckpointId]=useState(null),[view,setView]=useState('auto'),[follow,setFollow]=useState(true),log=useRef(null);
  useEffect(()=>{setCheckpointId(initialCheckpoint);setView('auto');},[run.id,initialCheckpoint]);
  useEffect(()=>{if(follow&&log.current)log.current.scrollTop=log.current.scrollHeight;},[run.logs?.length,follow]);
  const checkpoints=run.checkpoints||[],cp=checkpoints.find(c=>c.id===checkpointId)||checkpoints.at(-1),preview=view==='model'?null:cp;
  const actions=runActions(run,state.environment),last=run.metrics?.at(-1)||{},progress=run.progress||{},total=progress.total||run.config?.iterations||1;
  const percent=Math.min(100,Math.max(0,(progress.iteration||0)/total*100)),operation=run.operation,busyOperation=operation?.status==='running';
  const best=recommendCheckpoint(run),pickRef=useRef(null);
  const selectCheckpoint=c=>{setCheckpointId(c.id);setView('auto');};
  const [resumeFrom,setResumeFrom]=useState(null);
  const act=a=>{
    if(a==='resume'&&run.status!=='paused'&&run.kind==='train'){
      setResumeFrom({id:run.id,cp});
      return;
    }
    return onAction(run.id,a,actionPayload(run,a,cp));
  };
  return html`<div class="page-enter">${resumeFrom?.id===run.id&&html`<${ResumeDialog} run=${run} checkpoint=${resumeFrom.cp}
    busy=${!!busy||!actions.resume} onClose=${()=>setResumeFrom(null)}
    onStart=${n=>{setResumeFrom(null);onAction(run.id,'resume',{checkpoint_id:resumeFrom.cp.id,additional_iterations:n});}}/>`}
    <div class="page-heading run-heading"><div><h1>${run.name}</h1><div class="heading-meta"><${Status} run=${run}/><span>${recipeTitle(run,state.recipes)}</span><span class="separator">·</span><span>${dateText(run.created_at)}</span></div></div><div class="heading-actions"><button class="btn" onClick=${()=>onCompare(run)} disabled=${run.kind==='smoke'}><${Icon} name="compare"/>比较实验</button><button class="btn primary" onClick=${()=>onNew(runDraft(run))}><${Icon} name="plus"/>新建训练</button></div></div>
    ${run.kind==='smoke'&&html`<div class="notice smoke-note"><${Icon} name="info"/><span>这是 <b>5 轮环境短试跑</b>，用于检查训练链路。完成后，可以使用相同配方和动作目标开始正式训练。</span>${run.status==='completed'&&html`<button class="text-button" onClick=${()=>onNew(runDraft(run))}>开始正式训练 →</button>`}</div>`}
    ${run.motion?.goal&&html`<div class="notice"><span><b>自主探索 · ${run.motion.input_dim??50} 维 · 仅仿真 · 每次尝试 ${run.goal_settings?.duration??run.motion.duration} 秒</b><br/>${run.motion.goal==='invert'?'倒立保持 '+(run.goal_settings?.hold??run.motion.hold)+' 秒':'倒地起身'} → 站稳 ${run.goal_settings?.stand??1} 秒
      ${cp?.evaluation_summary?.exploration&&html`<br/>本次评估 · ${cp.evaluation_summary.success?'达成目标':'未达成目标'} · ${run.motion.goal==='invert'?'倒立 '+cp.evaluation_summary.inverted_seconds+' / '+(run.goal_settings?.hold??run.motion.hold)+' 秒 · ':''}站稳 ${cp.evaluation_summary.standing_seconds} / ${run.goal_settings?.stand??1} 秒`}
      <br/>${run.motion.goal==="invert"?"头颈承载能力未验证。":"起身冲击和关节负载未验证。"}不可用于真机。</span></div>`}
    ${run.motion&&!run.motion.goal&&html`<div class="notice"><span><b>仿真动作跟踪 · ${run.motion.duration} 秒 · ${run.motion.bpm} BPM</b><br/>${run.motion.title}
      ${cp?.evaluation_summary&&html`<br/>连续跟踪 ${cp.evaluation_summary.continuous_seconds} 秒 · 关节平均绝对误差 ${cp.evaluation_summary.joint_mae_deg==null?'暂无数据':cp.evaluation_summary.joint_mae_deg+'°'} · ${cp.evaluation_summary.steps===cp.evaluation_summary.requested_steps?'已跑满时长':'提前终止'}`}
      <br/>策略依赖目标轨迹，仅用于仿真。跑满时长不代表已学会动作。</span></div>`}
    ${run.error&&html`<div class="notice red" role="alert"><${Icon} name="alert"/><span>${run.error}</span></div>`}
    <div class="stat-grid"><${Stat} label="迭代进度" value=${formatNumber(progress.iteration||0,0)} unit=${`/ ${formatNumber(total,0)}`} icon="flask" sub="计划训练轮数，不代表动作掌握程度"/><${Stat} label="已运行" value=${elapsed(progress.elapsed_seconds)} icon="clock" sub=${run.status==='paused'?'任务已暂停，计算资源仍保留':['starting','running','stopping'].includes(run.status)?'任务在服务端运行，关闭网页可继续':'本次任务已结束，记录已保存'}/><${Stat} label="平均奖励" value=${formatNumber(last.reward,2)} icon="chart" sub=${run.mode==='demo'?'演示指标，仅用于体验界面':'来自训练日志，不等同于真机表现'}/><${Stat} label="已保存检查点" value=${checkpoints.length} unit="个" icon="box" sub=${checkpoints.length?`最新：第 ${checkpoints.at(-1).iteration} 轮`:'首次保存后可评估和导出'}/></div>
    <${ResourcePanel} run=${run}/>
    <div class="training-grid"><section class="panel observation-panel"><div class="panel-head"><div><h2>动作观察</h2><span class="muted small-copy">${cp?.video_url?`第 ${cp.iteration} 轮 · ${dateText(cp.created_at)} · ${run.mode==='demo'?'演示回放':'检查点评估'}`:'先看模型，保存检查点后可以运行评估'}</span></div><div class="segmented"><button class=${view==='model'||!cp?.video_url?'active':''} onClick=${()=>setView('model')}>三维模型</button><button class=${view!=='model'&&cp?.video_url?'active':''} disabled=${!cp?.video_url} onClick=${()=>setView('video')}>评估回放</button></div></div><${DuckStage} key=${run.id} demo=${run.mode==='demo'} checkpoint=${preview} allowDemoMotion=${!run.skill}/><div class="stage-footer"><span><${Icon} name="eye" size=${15}/>${preview?.video_url?'回放关联所选检查点':'模型预览，可拖动旋转视角'}</span><button class="text-button" disabled=${!actions.evaluate||!!busy} onClick=${()=>act('evaluate')}>${busyOperation&&operation.kind==='evaluate'?'正在评估…':'评估所选检查点'}<${Icon} name="arrow" size=${14}/></button></div><${EvaluationSummary} checkpoint=${cp} demo=${run.mode==='demo'}/></section>
    <aside class="panel run-control"><div class="panel-head"><h2>训练控制</h2><${Status} run=${run}/></div><div class="progress-section"><div class="progress-label"><span>${run.phase||statusText(run)}</span><b>${formatNumber(percent,0)}<small>% 轮数</small></b></div><div class=${'progress-track '+(run.status==='paused'?'paused':'')}><span style=${`width:${percent}%`}/></div><div class="progress-sub"><span>${formatNumber(progress.iteration||0,0)} / ${formatNumber(total,0)} 轮</span><span>${last.fps?`${formatNumber(last.fps,0)} 步/秒`:'等待采样指标'}</span></div></div>
      <div class="run-buttons">${actions.pause&&html`<button class="btn primary full" disabled=${!!busy} onClick=${()=>act('pause')}><${Icon} name="pause"/>${busy==='pause'?'正在暂停…':'暂停训练'}</button>`}${actions.resume&&html`<button class="btn primary full" disabled=${!!busy} onClick=${()=>act('resume')}><${Icon} name="play"/>${run.status==='paused'?'继续训练':'从检查点继续训练'}</button>`}${actions.stop&&html`<button class="btn full" disabled=${!!busy} onClick=${()=>{if(window.confirm('停止本次任务？已写入的检查点会保留；尚未保存的迭代不会恢复。'))act('stop');}}><${Icon} name="stop" size=${15}/>停止任务</button>`}${run.status==='completed'&&html`<div class="finished-callout"><span class="finished-icon"><${Icon} name="check"/></span><span><b>${run.kind==='smoke'?'短试跑已完成':'本次训练已完成'}</b><small>${run.kind==='smoke'?'训练链路可以进入下一步':'选择检查点，看看这次学得怎么样'}</small></span></div>`}${run.status==='starting'&&html`<span class="muted small-copy"><span class="spinner"/> 正在启动训练进程…</span>`}</div>
      ${run.status==='paused'&&html`<div class="notice amber compact"><${Icon} name="info" size=${16}/><span>已暂停迭代，进程与显存仍保留。云电脑仍可能继续计费。</span></div>`}
      <${SkillSummary} skill=${run.skill}/><dl class="run-config"><div><dt>并行环境</dt><dd>${formatNumber(run.config?.num_envs,0)}</dd></div><div><dt>保存间隔</dt><dd>${formatNumber(run.config?.save_interval,0)} 轮</dd></div><div><dt>学习率</dt><dd>${run.config?.learning_rate??'—'}</dd></div><div><dt>随机种子</dt><dd>${run.config?.seed??'—'}</dd></div><div><dt>执行环境</dt><dd>${run.mode==='demo'?'本机演示':'GPU 训练'}</dd></div></dl>
      ${run.parent_id&&html`<button class="text-button" onClick=${()=>onSelect(run.parent_id)}><${Icon} name="link" size=${14}/>查看来源实验</button>`}<div class="control-note"><${Icon} name="info" size=${15}/><span>暂停保留进程；停止后需要从已有检查点继续。</span></div>
    </aside></div>
    <section class="panel curve-panel"><div class="panel-head"><div><h2>练习的轨迹</h2><span class="muted small-copy">${run.mode==='demo'?'演示指标 · 不代表训练结果':'由训练日志记录'}</span></div><select aria-label="选择训练曲线" value=${metric} onChange=${e=>setMetric(e.target.value)}><option value="reward">平均奖励</option><option value="episode_length">回合长度</option><option value="fps">采样速度</option></select></div><${Chart} series=${[{name:run.name,metrics:run.metrics||[]}]} metric=${metric}/><div class="chart-footer"><span><i class="legend-dot"/>${run.name}</span><span>横轴：训练轮数</span></div></section>
    <section class="panel checkpoint-panel"><div class="panel-head"><div><h2>保存的检查点 <span class="count">${checkpoints.length}</span></h2><span class="muted small-copy">每一个检查点，都是可以回看的练习记录</span></div>${cp&&html`<${Badge}>当前选择：第 ${cp.iteration} 轮<//>`}</div>${checkpoints.length?html`<${CheckpointRecommendation} run=${run} best=${best} selected=${cp?.id===best?.checkpoint.id}
      onPick=${()=>{selectCheckpoint(best.checkpoint);pickRef.current?.scrollIntoView({block:'nearest',inline:'center'});}}/>
      <div class="checkpoint-list">${checkpoints.map(c=>html`<button key=${c.id} ref=${c===best?.checkpoint?pickRef:null} class=${'checkpoint '+(c.id===cp?.id?'chosen':'')} aria-pressed=${c.id===cp?.id} onClick=${()=>selectCheckpoint(c)}>${c===best?.checkpoint?html`<span class="pick-star">★ 推荐</span>`:html`<${Icon} name="box" size=${19}/>`}<b>第 ${formatNumber(c.iteration,0)} 轮</b><small>${c.demo?'演示记录':c.name}</small>${c.video_url&&html`<span class="checkpoint-eval"><${Icon} name="play" size=${11}/>有回放</span>`}</button>`)}</div><div class="checkpoint-actions"><span class="muted small-copy">${cp?.name}</span><div><button class="btn small" disabled=${!actions.evaluate||!!busy} onClick=${()=>act('evaluate')}><${Icon} name="play" size=${14}/>${busyOperation&&operation.kind==='evaluate'?'正在评估…':'评估回放'}</button><button class="btn small" disabled=${!actions.export||!!busy} onClick=${()=>act('export')}><${Icon} name="box" size=${14}/>${run.mode==='demo'?'导出演示记录':run.simulation_only?'导出仿真包':'导出模型包'}</button>${cp?.export_url&&html`<button class="btn primary small" onClick=${()=>download(cp.export_url).catch(e=>onAction(null,'error',{message:e.message}))}><${Icon} name="download" size=${14}/>下载${run.mode==='demo'?'记录':run.simulation_only?'仿真包':'模型包'}</button>`}</div></div>${run.mode==='real'&&run.motion?.goal&&cp&&html`<${HardwareCheck} key=${JSON.stringify([run.id,cp.id,cp.evaluation_summary])} run=${run} cp=${cp} disabled=${!!busy||!actions.export}/>`}`:html`<div class="empty-inline"><${Icon} name="box"/><span>检查点保存后，会出现在这里。</span></div>`}${operation&&html`<div class=${'operation-strip '+(operation.status==='failed'?'error':'')} aria-live="polite">${operation.status==='running'?html`<span class="spinner"/>`:html`<${Icon} name=${operation.status==='failed'?'alert':'check'} size=${15}/>`}${operation.kind==='evaluate'?'检查点评估':'成果导出'} · ${operation.status==='running'?'正在处理，请稍候':operation.status==='completed'?'已完成':operation.error||'处理失败'}</div>`}</section>
    <details class="panel log-panel"><summary><span><${Icon} name="file"/>训练日志 <span class="count">${run.logs?.length||0}</span></span><${Icon} name="down"/></summary><div class="log-toolbar"><span>原始输出 · 最近记录</span><label><input type="checkbox" checked=${follow} onChange=${e=>setFollow(e.target.checked)}/>跟随日志</label></div><pre ref=${log}>${(run.logs||[]).map(l=>typeof l==='string'?l:JSON.stringify(l)).join(String.fromCharCode(10))||'等待进程输出…'}</pre></details>
  </div>`;
}
