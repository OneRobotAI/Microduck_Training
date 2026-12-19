export const CONFIG_FIELDS = [
  {key:'num_envs',label:'并行环境',min:16,max:16384,step:4,help:'同时运行的仿真环境数，须为 4 的倍数。调大后每轮采集更多样本，也会占用更多显存。显存不足时可先调小。'},
  {key:'iterations',label:'训练轮数',min:1,max:100000,step:1,help:'每轮完成一次采样和策略更新。轮数越多，训练通常越久。可结合奖励曲线和回放判断是否需要继续。'},
  {key:'save_interval',label:'保存间隔',min:1,max:10000,step:1,help:'每隔多少轮保存一次检查点。例如设为 50，表示每 50 轮保存一次。间隔越短，可回看和续训的节点越多，也更占磁盘。'},
  {key:'seed',label:'随机种子',min:0,max:2147483647,step:1,help:'控制仿真和训练中的随机序列。对比参数时保持相同种子，检验稳定性时换几个种子重复训练。数值大小不代表随机程度。'},
  {key:'learning_rate',label:'学习率',min:0.000001,max:0.01,step:'any',help:'控制优化器的初始更新步幅。过大可能使奖励剧烈波动，过小会让学习变慢。建议从配方默认值开始。'},
];
export const FALLBACK_DEFAULTS = {num_envs:2048,iterations:1000,save_interval:50,seed:42,learning_rate:0.001};
export function defaultsFor(recipe) { return {...FALLBACK_DEFAULTS,...recipe?.defaults}; }
export function metersToCm(value) { return value===''||value===null||value===undefined?'':Number((Number(value)*100).toFixed(6)); }
export function cmToMeters(value) { return typeof value==='string'&&!value.trim()?'':Number((Number(value)/100).toFixed(8)); }
export function normalizeSkill(recipe, value) {
  if(!recipe?.skill_defaults)return null;
  if(value!==undefined&&value!==null&&(typeof value!=='object'||Array.isArray(value)))throw new Error('请检查动作目标参数');
  const fields=['support_side','lift_height_m','hold_seconds'];
  if(Object.keys(value||{}).some(key=>!fields.includes(key)))throw new Error('动作目标包含不支持的参数');
  const skill={...recipe.skill_defaults,...value},limits=recipe.skill_limits||{};
  if(!(limits.support_side||['left','right']).includes(skill.support_side))throw new Error('请选择机器人自身的左脚或右脚作为支撑脚');
  for(const key of ['lift_height_m','hold_seconds']) {
    const raw=skill[key],n=Number(raw),limit=limits[key];
    if(raw===null||typeof raw==='boolean'||(typeof raw==='string'&&!raw.trim())||!Number.isFinite(n)||!limit||n<limit.min||n>limit.max)throw new Error(key==='lift_height_m'?'请填写范围内的抬脚高度':'请填写范围内的保持时间');
    skill[key]=n;
  }
  return skill;
}
export function skillSummary(skill) {
  if(!skill)return '';
  return `${skill.support_side==='right'?'右':'左'}脚支撑 · ${skill.support_side==='right'?'左':'右'}脚抬高 ${formatNumber(metersToCm(skill.lift_height_m),2)} cm · 保持 ${formatNumber(skill.hold_seconds,1)} 秒`;
}
export function recipeTitle(value, recipes=[]) {
  if(value?.motion?.goal)return 'HD1910 自主探索';
  if(value?.motion)return 'HD1910 动作跟踪';
  const id=typeof value==='string'?value:value?.recipe_id||value?.id;
  return recipes.find(r=>r.id===id)?.title||value?.title||value?.recipe_title||({'hd1910-standup':'HD1910 独立起立','hd1910-velstand':'HD1910 行走与倒地恢复','hd1910-flat':'HD1910 平地行走','hd1910-rough':'HD1910 起伏地形','hd1910-single-leg':'HD1910 单脚平衡'}[id])||id||'训练配方';
}
export function recipeCatalog(recipe={}) {
  const meta=recipe.catalog||{},balance=!!recipe.skill_defaults;
  const fallbackPreview=balance?'balance_target':recipe.id==='hd1910-flat'?'robot_model':'text';
  let preview=['robot_model','text','balance_target'].includes(meta.preview_kind)?meta.preview_kind:fallbackPreview;
  if(preview==='balance_target'&&!balance)preview='text';
  const strings=value=>Array.isArray(value)?value.filter(s=>typeof s==='string'&&s.trim()).map(s=>s.trim()):[];
  const instructions=strings(meta.instructions);
  const verified=meta.verification_state==='pipeline';
  return {category:typeof meta.category==='string'&&meta.category.trim()?meta.category.trim():balance?'平衡':['hd1910-flat','hd1910-rough'].includes(recipe.id)?'行走':'其他',
    tags:strings(meta.tags),preview_kind:preview,source_label:meta.source_label||'项目内置',
    verification_state:verified?'pipeline':'unverified',verification_label:meta.verification_label||(verified?'已完成短试跑':'验证记录未提供'),
    instructions:instructions.length?instructions:['选择配方并设置练习参数。','完成短试跑后开始正式训练。','保存检查点，运行评估并查看回放。']};
}
export function recipeCategories(recipes=[]) { return ['全部',...new Set(recipes.map(recipe=>recipeCatalog(recipe).category))]; }
export function filterRecipes(recipes=[],{query='',category='全部'}={}) {
  const terms=String(query).trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return recipes.filter(recipe=>{const catalog=recipeCatalog(recipe),text=[recipeTitle(recipe),recipe.description||'',catalog.category,...catalog.tags].join(' ').toLocaleLowerCase();return (category==='全部'||catalog.category===category)&&terms.every(term=>text.includes(term));});
}
export function runDraft(run) {
  return {...(run.motion?{motion:run.motion}:{}),...(run.robot_id?{robot_id:run.robot_id}:{}),recipe_id:run.recipe_id,config:run.kind==='smoke'?{seed:run.config.seed,learning_rate:run.config.learning_rate}:{...run.config},profile:run.profile,kind:run.kind==='smoke'&&run.status==='completed'?'train':'smoke',...(run.skill?{skill:{...run.skill}}:{}),...(run.overrides&&Object.keys(run.overrides).length?{overrides:{...run.overrides}}:{})};
}
export function evaluationStats(result, demo=false) {
  if(demo||!Number.isInteger(result?.trials)||result.trials<=0||!Number.isInteger(result?.successes)||result.successes<0||result.successes>result.trials)return null;
  return {trials:result.trials,successes:result.successes,success_rate:result.successes/result.trials};
}
export function advancedChanges(config, defaults) {
  return CONFIG_FIELDS.filter(f => Number(config[f.key]) !== Number(defaults[f.key])).map(f=>({...f,value:Number(config[f.key]),original:Number(defaults[f.key])}));
}
export function effectiveConfig(form, defaults) {
  const config = Object.fromEntries(CONFIG_FIELDS.map(({key})=>[key,Number(form.config?.[key] ?? defaults[key])]));
  return form.kind === 'smoke' ? {...config,num_envs:64,iterations:5,save_interval:1} : config;
}
function canonical(value) { return JSON.stringify(value, function(key, v) {return v && typeof v==='object' && !Array.isArray(v) ? Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])) : v;}); }
function canonicalOverrides(value) {
  if(!value||typeof value!=='object'||Array.isArray(value)||!Object.keys(value).length)return null;
  return canonical(Object.fromEntries(Object.keys(value).sort().map(key=>{
    const v=value[key];
    return [key,Array.isArray(v)?v.map(Number):typeof v==='number'?Number(v):v];
  })));
}
export function normalizeOverrides(schema, values) {
  const overrides={},errors={};
  for(const group of schema?.groups||[]) for(const param of group.params) {
    const raw=values?.[param.key],key=param.key;
    if(param.type==='number') {
      const n=Number(raw);
      if(raw===''||raw===null||raw===undefined||!Number.isFinite(n)||n<param.min||n>param.max||(param.integer&&!Number.isInteger(n))) { errors[key]=param.integer?`请输入 ${param.min}–${param.max} 的整数`:`请输入 ${param.min}–${param.max} 之间的数值`; continue; }
      if(key.startsWith('goal.')&&Math.abs(n*50-Math.round(n*50))>1e-6){errors[key]='时长需要是 0.02 秒的整数倍';continue;}
      if(n!==Number(param.default))overrides[key]=n;
    } else if(param.type==='range') {
      const lo=Number(raw?.[0]),hi=Number(raw?.[1]);
      if(raw?.[0]===""||raw?.[1]===""||!Number.isFinite(lo)||!Number.isFinite(hi)||lo<param.min||hi>param.max||lo>hi) { errors[key]=`下限需不大于上限，且在 ${param.min}–${param.max} 之间`; continue; }
      if(lo!==Number(param.default?.[0])||hi!==Number(param.default?.[1]))overrides[key]=[lo,hi];
    } else if(param.type==='select') {
      if(!(param.options||[]).some(option=>option.value===raw)) { errors[key]='请选择一个有效选项'; continue; }
      if(raw!==param.default)overrides[key]=raw;
    } else if(param.type==='vector') {
      const parts=String(raw??'').split(',').map(part=>part.trim()).filter(Boolean),nums=parts.map(Number);
      const valid=parts.length>0&&(!param.length||nums.length===param.length)&&nums.every(n=>Number.isInteger(n)&&n>=param.min&&n<=param.max);
      if(!valid) { errors[key]=`用逗号填写 ${param.length||'若干'} 个 ${param.min}–${param.max} 的整数`; continue; }
      if(nums.join(',')!==(param.default||[]).join(','))overrides[key]=nums;
    }
  }
  return {overrides,errors};
}
export function hasMatchingSmoke(runs,recipeId,mode,config,profile=null,skill=null,overrides=null) {
  const goal=s=>s?canonical({...s,lift_height_m:Number(s.lift_height_m),hold_seconds:Number(s.hold_seconds)}):null;
  const params=canonicalOverrides(overrides);
  return runs.some(r=>r.recipe_id===recipeId&&r.mode===mode&&r.kind==='smoke'&&r.status==='completed'&&Number(r.config?.seed)===Number(config.seed)&&Number(r.config?.learning_rate)===Number(config.learning_rate)&&canonical(r.profile??null)===canonical(profile)&&goal(r.skill)===goal(skill)&&canonicalOverrides(r.overrides)===params);
}
export function runActions(run, environment={}) {
  const status=run?.status, ready=['stopped','completed','failed','interrupted'].includes(status);
  const busy=run?.operation?.status==='running', checkpoints=run?.checkpoints?.length>0;
  return {pause:!busy && status==='running' && (run?.mode==='demo'||environment.pause_supported===true),
    resume:!busy && (status==='paused'||(ready&&checkpoints)),stop:!busy&&['starting','running','paused'].includes(status),
    evaluate:!busy&&ready&&checkpoints,export:!busy&&ready&&checkpoints};
}
export function actionPayload(run,action,checkpoint) {
  return checkpoint&&(['evaluate','export'].includes(action)||(action==='resume'&&run.status!=='paused'))?{checkpoint_id:checkpoint.id}:{};
}
export function comparisonCandidates(runs, base) {
  return runs.filter(r=>r.id!==base?.id&&r.task_id===base?.task_id&&r.mode===base?.mode&&r.kind!=='smoke');
}
export function metricPoints(metrics=[], key='reward') {
  return metrics.filter(m=>Number.isFinite(m.iteration)&&Number.isFinite(m[key])).map(m=>({x:m.iteration,y:m[key]}));
}
export function profileSummary(profile) {
  if (!profile||profile.schema!=='microduck-studio-duck-profile/v1') throw new Error('请选择 Studio 导出的鸭子档案（JSON）');
  return {label:profile.duck?.label||profile.duck?.name_on_duck||'未命名鸭子',mass:profile.body?.total_g??profile.body?.mass_g??null,
    joints:Array.isArray(profile.joints)?profile.joints.length:0,imu:profile.imu?.chip||'未记录',verified:profile.imu?.verified===true};
}
export const STATUS = {starting:'准备中',running:'训练中',paused:'已暂停',stopping:'正在停止',stopped:'已停止',completed:'已完成',failed:'失败',interrupted:'已中断'};
export function statusText(run) { return STATUS[run?.status]||run?.status||'等待训练'; }
export function formatNumber(value, digits=1) { return Number.isFinite(Number(value))&&value!==null&&value!==undefined?Number(value).toLocaleString('zh-CN',{maximumFractionDigits:digits}):'—'; }
export function elapsed(seconds=0) { const n=Math.max(0,Math.floor(seconds||0)); return n>=3600?`${Math.floor(n/3600)}小时 ${Math.floor(n%3600/60)}分`:n>=60?`${Math.floor(n/60)}分 ${n%60}秒`:`${n}秒`; }
export function dateText(value) { if(!value)return '—';const d=new Date(typeof value==='number'&&value<1e12?value*1000:value);return Number.isNaN(d.valueOf())?'—':new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}).format(d); }
export function resourceNumber(value,digits=1,suffix='') { return typeof value==='number'&&Number.isFinite(value)&&value>=0?`${formatNumber(value,digits)}${suffix}`:'—'; }
export function resourceMemory(used,total,unit='bytes') {
  const divisor=unit==='mib'?1024:1024**3;
  const gib=value=>typeof value==='number'?value/divisor:null;
  return `${resourceNumber(gib(used),1)} / ${resourceNumber(gib(total),1)} GiB`;
}
export function resourceStatus(snapshot,error='',secondsSinceReceipt=0) {
  if(!snapshot)return {label:error?'暂不可读取':'正在采集',tone:error?'amber':'neutral',stale:!!error};
  // Remote sampled_at is display-only: the execution host may have a different clock.
  const validAge=typeof snapshot.age_seconds==='number'&&Number.isFinite(snapshot.age_seconds)&&snapshot.age_seconds>=0;
  const localAge=Number.isFinite(secondsSinceReceipt)?Math.max(0,secondsSinceReceipt):0;
  const stale=!!error||snapshot.stale===true||(validAge&&snapshot.age_seconds+localAge>10);
  if(stale)return {label:'更新中断 · 上次采样',tone:'amber',stale:true};
  if(snapshot.status==='pending')return {label:'正在采集',tone:'neutral',stale:false};
  if(snapshot.status==='unavailable')return {label:'暂不可读取',tone:'amber',stale:false};
  if(!validAge)return {label:'采样时间未知',tone:'amber',stale:true};
  if(snapshot.status==='partial')return {label:'部分指标可用',tone:'neutral',stale:false};
  return {label:'实时更新',tone:'green',stale:false};
}
export function safeExternalUrl(value) {
  if(typeof value!=='string'||!/^https:\/\//i.test(value))return null;
  try { const url=new URL(value);return url.protocol==='https:'&&!url.username&&!url.password?url.href:null; } catch { return null; }
}
export function filterPretrained(models=[],{query='',category='全部',source='all'}={}) {
  const terms=String(query).trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return models.filter(model=>{
    const text=[model.title,model.description,model.category,model.servos,model.source_label,model.author,model.version,...(model.tags||[])].filter(value=>typeof value==='string').join(' ').toLocaleLowerCase();
    return (category==='全部'||category===model.category)&&(source==='all'||source===model.source_kind)&&terms.every(term=>text.includes(term));
  });
}

// Compare within one real training run. Ranks keep differently scaled metrics comparable.
export function recommendCheckpoint(run) {
  if (run.mode !== 'real' || run.kind !== 'train') return null;
  const metrics = new Map((run.metrics || []).map(m => [m.iteration, m]));
  const candidates = [];
  for (const checkpoint of run.checkpoints || []) {
    const rows = Array.from({length:50}, (_, i) => metrics.get(checkpoint.iteration - i));
    if (!rows.every(m => Number.isFinite(m?.reward) && Number.isFinite(m?.episode_length))) continue;
    const mean = fn => rows.reduce((sum,m) => sum + fn(m), 0) / rows.length;
    const reward = mean(m => m.reward);
    candidates.push({checkpoint, reward, length:mean(m => m.episode_length),
      deviation:Math.sqrt(mean(m => (m.reward - reward) ** 2)), score:0});
  }
  if (candidates.length < 2) return null;
  for (const [key,weight,direction] of [['reward',60,1],['length',25,1],['deviation',15,-1]]) {
    candidates.sort((a,b) => direction * (a[key] - b[key]));
    let rank = 0;
    candidates.forEach((item,i) => {
      if (i && item[key] !== candidates[i-1][key]) rank = i;
      item.score += weight * rank;
    });
  }
  candidates.sort((a,b) => b.score-a.score || b.reward-a.reward || b.checkpoint.iteration-a.checkpoint.iteration);
  return {...candidates[0], count:candidates.length};
}

export function modelGroups(runs, favorites) {
  return runs.filter(r=>r.kind==='train' && r.checkpoints?.length).map(run=>{
    const best=recommendCheckpoint(run)?.checkpoint;
    const final=run.status==='completed'?run.checkpoints.at(-1):null;
    const items=run.checkpoints.map(cp=>{
      const key=run.id+'/'+cp.id, tags=[];
      if(cp===best) tags.push('推荐模型');
      if(cp.export_url) tags.push('已导出');
      if(cp===final) tags.push('最终模型');
      if(favorites.has(key)) tags.push('我的收藏');
      return {run,cp,key,tags};
    }).reverse();
    return {run,items};
  });
}

export function sourceFamilies(ids,recipes) {
  const names={Velocity:'行走',VelStand:'行走与倒地恢复',StandUp:'独立起立',SitStand:'坐下与站起',
    GroundPick:'低头捡取',BallKick:'踢球',Roulade:'前滚翻',RollerCrouch:'滑轮下蹲',
    RollerSlope:'滑轮下坡',RollerStandUp:'滑轮起身',Spin:'滑轮原地旋转',Swizzle:'葫芦滑行',Rollers:'滑轮滑行'};
  const groups=new Map();
  for(const id of ids){
    const family=id.endsWith('-Rollers')?'Rollers':id.includes('-Swizzle-')?'Swizzle':id.split('-')[1];
    if(!groups.has(family))groups.set(family,{family,title:names[family]||family,
      roller:/^(Roller|Swizzle|Spin)/.test(family),variants:[]});
    if(family==='BallKick'&&id==='Mjlab-BallKick-Flat-MicroDuck'){
      for(const [foot,terrain] of [['Left','左脚'],['Right','右脚']]){
        const task=id+'-'+foot+'-HD1910';
        groups.get(family).variants.push({id,task,terrain,recipe:recipes.find(r=>r.task_id===task)});
      }
      continue;
    }
    const recipe=recipes.find(r=>r.task_id===id+'-HD1910');
    groups.get(family).variants.push({id,recipe,terrain:id.includes('-Rough-')?'起伏地形':id.includes('-Flat-')?'平地':'专项',backlash:id.includes('-Backlash-')});
  }
  return [...groups.values()].sort((a,b)=>Number(b.variants.some(v=>v.recipe))-Number(a.variants.some(v=>v.recipe)));
}
