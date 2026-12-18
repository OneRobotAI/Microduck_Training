import {html,useState,useEffect,useRef} from '/shared/vendor/preact-htm.module.js';
import {Icon,Badge,Empty,DuckStage} from './ui.js';
import {SkillTargetPreview} from './skillform.js';
import {PretrainedCatalog} from './pretrained.js';
import {request} from './client.js';
import {sourceFamilies,recipeCatalog,recipeCategories,filterRecipes,recipeTitle,skillSummary} from './state.js';

function RecipeCard({recipe,onPreview,onNew}) {
  const catalog=recipeCatalog(recipe),balance=catalog.preview_kind==='balance_target';
  const icon=balance?'balance':catalog.preview_kind==='robot_model'?'flask':'chart';
  return html`<article class="panel catalog-card" data-recipe-id=${recipe.id}><div class=${'catalog-cover '+(balance?'balance':catalog.preview_kind==='text'?'terrain':'walk')}><span class="catalog-cover-category">${catalog.category}</span><${Icon} name=${icon} size=${44}/><span class="catalog-cover-caption">${balance?'可设置单脚目标':catalog.preview_kind==='robot_model'?'三维模型说明':'动作文字说明'}<${Icon} name="arrow" size=${14}/></span></div><div class="catalog-card-body"><div class="catalog-card-source"><span>${catalog.source_label}</span><${Badge} tone=${catalog.verification_state==='pipeline'?'blue':'neutral'}>${catalog.verification_label}<//></div><h2>${recipeTitle(recipe)}</h2><p class="catalog-description">${recipe.description||'使用当前训练服务提供的配方，创建一次仿真实验。'}</p>${catalog.tags.length>0&&html`<div class="catalog-tags">${catalog.tags.map(tag=>html`<span>${tag}</span>`)}</div>`}${balance&&html`<p class="catalog-goal">${skillSummary(recipe.skill_defaults)}</p>`}<p class="catalog-verification">${catalog.verification_state==='pipeline'?'短试跑验证训练链路，不代表已学会动作。':'训练前请先确认环境，动作效果需要实际评估。'}</p>${balance&&html`<span class="catalog-experimental">实验性 · 尚未实机验证</span>`}<div class="catalog-card-actions"><button class="btn" type="button" onClick=${()=>onPreview(recipe.id)} aria-label=${`预览与说明：${recipeTitle(recipe)}`}>预览与说明</button><button class="btn primary" type="button" onClick=${()=>onNew({recipe_id:recipe.id})} aria-label=${`开始训练：${recipeTitle(recipe)}`}>开始训练<${Icon} name="arrow" size=${14}/></button></div></div></article>`;
}

function RecipePreview({recipe,onClose,onNew}) {
  const dialog=useRef(null),catalog=recipeCatalog(recipe),balance=catalog.preview_kind==='balance_target';
  useEffect(()=>{
    const previous=document.activeElement,overflow=document.body.style.overflow;
    document.body.style.overflow='hidden';dialog.current?.focus();
    const key=e=>{
      if(e.key==='Escape'){e.preventDefault();onClose();}
      if(e.key==='Tab'){
        const nodes=[...dialog.current.querySelectorAll('button,a[href],input,select,[tabindex]')].filter(n=>!n.disabled&&n.offsetParent!==null&&n.tabIndex>=0),first=nodes[0],last=nodes.at(-1);
        if(e.shiftKey&&(document.activeElement===first||document.activeElement===dialog.current)){e.preventDefault();last?.focus();}
        else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first?.focus();}
      }
    };
    document.addEventListener('keydown',key);
    return()=>{document.removeEventListener('keydown',key);document.body.style.overflow=overflow;if(previous?.isConnected)previous.focus();};
  },[]);
  return html`<div class="drawer-backdrop" onClick=${e=>{if(e.target===e.currentTarget)onClose();}}><section class="new-drawer recipe-preview-drawer" ref=${dialog} role="dialog" aria-modal="true" aria-labelledby="recipe-preview-title" tabindex="-1"><header class="drawer-header"><div><span class="recipe-preview-eyebrow">${catalog.source_label} · ${catalog.category}</span><h2 id="recipe-preview-title">${recipeTitle(recipe)}</h2><p>先了解动作目标，再设置你的训练。</p></div><button class="icon-button" type="button" aria-label="关闭配方预览" onClick=${onClose}><${Icon} name="close"/></button></header><div class="drawer-content"><div class="recipe-preview-evidence"><${Badge} tone=${catalog.verification_state==='pipeline'?'blue':'neutral'}>${catalog.verification_label}<//>${balance&&html`<${Badge} tone="amber">实验性 · 尚未实机验证<//>`}</div>${balance?html`<${SkillTargetPreview} skill=${recipe.skill_defaults}/>`:catalog.preview_kind==='robot_model'?html`<div class="recipe-model-preview"><${DuckStage} demo=${false} allowDemoMotion=${false}/><p>模型预览 · 非训练结果。可拖动旋转查看机器人外观。</p></div>`:html`<div class="recipe-text-preview"><${Icon} name="chart" size=${36}/><b>动作文字预览</b><p>${recipe.description||'这项配方的训练目标详见下方说明。'}</p><small>任务说明 · 非训练结果</small></div>`}<section class="recipe-detail-section"><h3>动作说明</h3>${catalog.preview_kind!=='text'&&html`<p>${recipe.description||'按配方目标进行仿真练习。'}</p>`}<ol class="recipe-instructions">${catalog.instructions.map(text=>html`<li>${text}</li>`)}</ol></section><section class="recipe-detail-section"><h3>适用环境</h3><p>${recipe.hardware||'请在「运行环境」确认当前配方的训练环境已就绪。'}</p></section><section class="recipe-detail-section"><h3>验证记录</h3><p>${recipe.validation||'当前服务尚未提供这项配方的验证记录。'}</p><p class="muted">预览用于理解动作。短试跑只验证训练链路，实际效果请查看训练后保存的检查点评估回放。</p></section></div><footer class="drawer-footer"><div><b>把这个目标交给小鸭子</b><small>下一步设置参数，再开始短试跑。</small></div><button class="btn primary" type="button" onClick=${()=>{onClose();onNew({recipe_id:recipe.id});}}>使用此配方<${Icon} name="arrow" size=${16}/></button></footer></section></div>`;
}

function RecipeCatalog({state,onNew}) {
  const [query,setQuery]=useState(''),[category,setCategory]=useState('全部'),[previewId,setPreviewId]=useState(null);
  const recipes=state.recipes||[],categories=recipeCategories(recipes),activeCategory=categories.includes(category)?category:'全部';
  const filtered=filterRecipes(recipes,{query,category:activeCategory}),preview=recipes.find(recipe=>recipe.id===previewId);
  return html`<div class="recipe-catalog"><section class="panel catalog-intro"><div><span class="eyebrow">从想法到一次练习</span><h2>配方已经写好，从选择开始。</h2><p>作者把动作目标和训练规则写进配方；你选择配方、修改参数，再通过短试跑、训练与评估观察结果。</p></div><ol><li><b>1</b><span>看预览，选配方</span></li><li><b>2</b><span>改参数，做短试跑</span></li><li><b>3</b><span>正式训练，看评估</span></li></ol></section><div class="catalog-toolbar"><div class="catalog-filters" role="group" aria-label="按动作类别筛选">${categories.map(item=>html`<button type="button" class=${activeCategory===item?'active':''} aria-pressed=${activeCategory===item} onClick=${()=>setCategory(item)}>${item}</button>`)}</div><label class="catalog-search"><span>搜索配方</span><input type="search" placeholder="搜索名称、用途或标签" value=${query} onInput=${e=>setQuery(e.target.value)}/></label></div><div class="catalog-results" aria-live="polite">显示 ${filtered.length} / ${recipes.length} 个配方<span>所有预览均非训练结果</span></div>${filtered.length?html`<div class="catalog-grid">${filtered.map(recipe=>html`<${RecipeCard} key=${recipe.id} recipe=${recipe} onPreview=${setPreviewId} onNew=${onNew}/>` )}</div>`:html`<section class="panel"><${Empty} icon="flask" title=${recipes.length?'没有找到匹配的配方':'当前服务还没有提供动作配方'} action=${recipes.length?html`<button class="btn" type="button" onClick=${()=>{setQuery('');setCategory('全部');}}>清除筛选</button>`:null}>${recipes.length?'试试其他关键词，或切换到全部类别。':'连接提供训练配方的服务后，这里会显示可以使用的内容。'}<//></section>`}<p class="catalog-footnote">当前展示项目内置配方。社区配方分享暂未开放。</p>${preview&&html`<${RecipePreview} key=${preview.id} recipe=${preview} onClose=${()=>setPreviewId(null)} onNew=${onNew}/>`}</div>`;
}

function CatalogSync({catalog}) {
  const [pending,setPending]=useState(false),[error,setError]=useState('');
  const refresh=async()=>{
    setPending(true);setError('');
    try {await request('/api/catalog/refresh',{method:'POST',body:{}});}
    catch(e){setError(e.message);}
    finally{setPending(false);}
  };
  const stamp=key=>catalog.checked[key]?new Date(catalog.checked[key]*1000).toLocaleString('zh-CN',{hour12:false}):'离线快照';
  return html`<section class="panel catalog-sync">
    <div><b>官方动作库 · ${catalog.version}</b> · 服务运行时每日更新
      <small>模型 ${stamp('models')}　源码 ${stamp('tasks')}</small>
      ${(error||catalog.errors.length>0)&&html`<small role="alert">${error||catalog.errors.join('。')}</small>`}
    </div>
    <button class="btn small" onClick=${refresh} disabled=${pending||catalog.busy}><${Icon} name="refresh" size=${16}/>${pending||catalog.busy?'更新中…':'检查更新'}</button>
  </section>`;
}

function AdapterPanel({variant,state,onStart,onNew,onRefresh,busy}) {
  const [open,setOpen]=useState(false),[pending,setPending]=useState(false),[error,setError]=useState('');
  const task=variant.task||variant.id+'-HD1910', env=state.environment, report=env.adapters?.[task];
  const recipe=variant.recipe;
  if(!report&&!recipe)return null;
  if(!report)return html`<button class="btn full" onClick=${()=>onNew({recipe_id:recipe.id,kind:'smoke'})}>${variant.terrain} · 用 HD1910 训练</button>`;
  const demo=state.mode==='demo';
  const runs=state.runs.filter(r=>r.task_id===task&&r.mode===state.mode);
  const smoke=runs.find(r=>r.kind==='smoke'&&r.status==='completed');
  const cps=runs.flatMap(r=>r.checkpoints||[]);
  const start=async()=>{
    setPending(true);setError('');
    try {await onStart({recipe_id:recipe.id,kind:'smoke',name:recipe.title+' · 适配短试跑'});}
    catch(e){setError(e.message);}
    finally{setPending(false);}
  };
  return html`<div class="adapter-panel">
    <button class="btn full" aria-expanded=${open} onClick=${()=>setOpen(!open)}>${variant.terrain} · 适配 HD1910 <${Icon} name="down" size=${14}/></button>
    ${open&&html`<section>
      <b>${demo?'演示模式 · 未检测硬件':report.ok?'配置检查通过':'配置检查未通过'}</b>
      ${report.ok&&!demo&&html`<p>HD1910 M6 · 50 Hz · 61 维观测 / 14 维动作</p>
        <p>关节顺序、站姿、动作和驱动参数已核对。${!report.slot?'仅导出仿真包，真机指令接口尚未验证。':report.slot==='stand'?'独立起立 · 坐姿进入':'行走与倒地恢复'}</p>`}
      ${report.error&&html`<p role="alert">${report.error}</p>`}
      ${env.adapter_checked_at&&html`<small>上次检查 ${new Date(env.adapter_checked_at).toLocaleString('zh-CN')}</small>`}
      ${env.report_error&&html`<p role="alert">${env.report_error}</p>`}
      <button class="text-button" disabled=${!!busy} onClick=${onRefresh}>${busy==='environment'?'检测中…':'重新检测'}</button>
      ${recipe&&html`<p>本机记录 · ${smoke?'已短试跑':'待短试跑'} · ${cps.some(c=>c.video_url)?'已有回放':'待评估'} · ${cps.some(c=>c.export_url)?'已导出':'待导出'}</p>
        <p>64 个环境，5 轮。只验证流程，真机表现未验证。</p>
        <button class="btn full adapter-start" disabled=${pending||!!busy||!!state.active_run_id||!env.ready} onClick=${start}>${pending?'正在启动…':state.active_run_id?'请等待当前任务结束':demo?'开始演示短试跑':'一键 GPU 短试跑'}</button>
        <button class="btn full" onClick=${()=>onNew({recipe_id:recipe.id,kind:smoke?'train':'smoke'})}>配置训练参数</button>
        ${runs.length>0&&html`<a href=${'#/runs/'+runs[0].id}>查看最近实验与导出 →</a>`}`}
      ${error&&html`<p role="alert">${error}</p>`}
    </section>`}
  </div>`;
}

function SourceCatalog({tasks,state,onNew,onStart,onRefresh,busy}) {
  const recipes=state.recipes;
  const [query,setQuery]=useState(''),[ready,setReady]=useState(false);
  const groups=sourceFamilies(tasks.ids,recipes).filter(g=>
    (!ready||g.variants.some(v=>v.recipe))&&[g.title,...g.variants.map(v=>v.id)].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  return html`<div class="source-catalog">
    <p>这里展示官方源码中的训练任务。训练使用本地 HD1910 配方，从零学习，不加载官方权重。齿隙变体单独列出。</p>
    <div class="source-tools"><input class="search-input" type="search" placeholder="搜索动作或任务编号" aria-label="搜索源码任务" value=${query} onInput=${e=>setQuery(e.target.value)}/>
      <label><input type="checkbox" checked=${ready} onChange=${e=>setReady(e.target.checked)}/> 仅看有 HD1910 配方的动作</label>
      <a href=${'https://github.com/pollen-robotics/microduck_rl/blob/'+tasks.revision+'/src/mjlab_microduck/tasks/__init__.py'} target="_blank" rel="noopener noreferrer">官方源码 ↗</a>
    </div>
    <div class="catalog-grid">${groups.map(g=>html`<article class="panel source-task" key=${g.family}>
      <div><h2>${g.title}</h2><${Badge}>${new Set(g.variants.map(v=>v.id)).size} 个版本<//></div>
      <p>${g.variants.some(v=>v.recipe?.simulation_only)?(g.roller?'HD1910 仿真训练 · 滑轮脚':'HD1910 仿真训练'):g.variants.some(v=>v.recipe)?'已接入 HD1910 配方':'待适配 HD1910'}</p>
      ${g.variants.map(v=>html`<${AdapterPanel} key=${v.task||v.id} variant=${v} state=${state} onStart=${onStart} onNew=${onNew} busy=${busy} onRefresh=${onRefresh}/>`)}
      <details><summary>查看任务编号</summary>${g.variants.map(v=>html`<div>${v.terrain}${v.backlash?' · 齿隙模拟':''} · ${v.recipe?'可训练':'待适配'}<code>${v.id}</code></div>`)}</details>
    </article>`)}</div>
    ${!groups.length&&html`<p>没有匹配的源码任务。</p>`}
  </div>`;
}

export function ActionLab({state,onNew,onStart,onRefresh,busy}) {
  const catalog=state.official_catalog;
  const [tab,setTab]=useState('recipes'),models=state.pretrained_models||[];
  return html`<div class="page-enter action-catalog"><div class="page-heading"><div><h1>探索动作</h1><p>选择练习配方，或了解官方与社区已经发布的动作策略。</p></div><${Badge}>${state.recipes?.length||0} 个配方 · ${models.length} 个模型<//></div>${catalog&&html`<${CatalogSync} catalog=${catalog}/>`}<div class="segmented catalog-tabs" role="group" aria-label="动作内容类型"><button type="button" class=${tab==='recipes'?'active':''} aria-pressed=${tab==='recipes'} onClick=${()=>setTab('recipes')}>训练配方 <span>${state.recipes?.length||0}</span></button><button type="button" class=${tab==='models'?'active':''} aria-pressed=${tab==='models'} onClick=${()=>setTab('models')}>预训练模型 <span>${models.length}</span></button>${catalog&&html`<button type="button" class=${tab==='source'?'active':''} aria-pressed=${tab==='source'} onClick=${()=>setTab('source')}>源码任务 <span>${catalog.tasks.ids.length}</span></button>`}</div>${tab==='source'&&catalog?html`<${SourceCatalog} tasks=${catalog.tasks} state=${state} onStart=${onStart} onRefresh=${onRefresh} busy=${busy} onNew=${onNew}/>`:tab==='recipes'?html`<${RecipeCatalog} state=${state} onNew=${onNew}/>`:html`<${PretrainedCatalog} recipes=${state.recipes} onNew=${onNew} models=${models}/>`}</div>`;
}
