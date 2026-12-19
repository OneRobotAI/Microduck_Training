import {html,useState,useEffect,useRef} from '/shared/vendor/preact-htm.module.js';
import {Icon} from './ui.js';
import {request} from './client.js';
import {normalizeOverrides} from './state.js';

const tips = {
  'agent.algorithm.num_learning_epochs': '同一批经验重复学习的次数。增加能更充分利用数据，但更慢且容易过拟合。减少会更快进入下一批。',
  'agent.algorithm.num_mini_batches': '每轮把样本分成多少批来更新。并行环境数须能被批数整除。份数越多，每份越小，梯度波动可能更大。份数越少，单次计算更耗显存。',
  'agent.algorithm.gamma': '决定未来奖励的分量。调高更重视连续多步的表现，调低更看重眼前得分。',
  'agent.algorithm.lam': '估计动作好坏时参考多少后续经验。调高可减少偏差，但波动更大。调低更依赖价值网络的预测。',
  'agent.algorithm.entropy_coef': '鼓励探索新动作。调高可能延缓步态稳定，调低容易过早固定在已有动作上。',
  'agent.algorithm.desired_kl': '自适应学习率用它判断策略变化是否过快。调高允许更大变化，调低通常让更新更保守。',
  'agent.algorithm.clip_param': '控制新旧策略概率比的裁剪范围。调大允许更激进的更新，调小可能放慢学习。',
  'agent.algorithm.value_loss_coef': '决定多重视未来回报的预测误差。调高会增加预测对总损失的影响，调低可能使预测跟不上策略变化。',
  'agent.algorithm.max_grad_norm': '限制梯度大小。调低能压制异常更新，但可能拖慢学习。调高允许更大梯度，也可能增加波动。',
  'agent.actor.hidden_dims': '按层填写神经元数量，用英文逗号分隔，如 512,256,128。加宽能表达更复杂的动作，但更耗显存。缩小能节约资源，也可能降低表现。',
  'agent.actor.activation': '决定神经元如何转换信号。ELU 保留部分负值，ReLU 将负值置零，Tanh 把输出压到 −1 至 1 之间。切换会改变梯度。',
  'agent.num_steps_per_env': '每次更新前每只鸭子采集的步数。增加能观察更长的动作片段，但更耗显存。减少会更快开始更新。',
  'env.rewards.track_linear_velocity.weight': '奖励按指令前进或侧移。调高更重视速度准确性，可能牺牲平稳性。调低可能跟不上指令。目标速度本身不变。',
  'env.rewards.track_angular_velocity.weight': '奖励按指令转向。调高更重视转速跟踪，调低可能让转弯响应变慢。',
  'env.rewards.upright.weight': '奖励躯干直立。调高更倾向保持竖直，过高可能限制迈步时必要的倾斜。调低允许更多倾斜。',
  'env.rewards.pose.weight': '鼓励接近默认站姿。调高可能缩短步幅，调低允许更自由的姿势。',
  'env.rewards.body_ang_vel.weight': '抑制躯干快速晃动。越负抑制越强，但也可能影响快速纠偏。靠近零允许更多晃动。',
  'env.rewards.angular_momentum.weight': '限制全身旋转动量。越负越抑制大幅旋转，也可能限制转身。靠近零会放宽约束。',
  'env.rewards.dof_pos_limits.weight': '减少关节接近行程边界的情况。越负越倾向保留余量，可能缩小步幅。靠近零会减弱约束。',
  'env.rewards.action_rate_l2.weight': '限制相邻两步的动作突变。从 −0.1 改到 −0.15 会加强平滑，但纠偏可能变慢。靠近零允许更快变化。',
  'env.rewards.air_time.weight': '鼓励抬脚迈步。调高可能延长腾空时间，过高可能出现跳步。调低可能更倾向小碎步。',
  'env.rewards.foot_clearance.weight': '约束脚与目标离地高度的偏差。越负越重视达到目标，靠近零时偏差可能增大。改变权重不会直接抬高目标。',
  'env.rewards.foot_swing_height.weight': '约束摆腿高度偏差。越负越倾向按目标高度摆腿，靠近零允许更多变化，可能出现拖脚。',
  'env.rewards.foot_slip.weight': '抑制支撑脚滑动。越负越重视落脚稳固，过强可能影响转向。靠近零允许更多滑动。',
  'env.rewards.self_collisions.weight': '减少身体部件互相碰撞。越负越倾向避开碰撞，可能限制大幅动作。靠近零会减弱避让。',
  'env.rewards.head_pose_tracking.weight': '奖励头部跟随目标姿态。调高更重视头部朝向，调低给平衡动作留出更多自由度。',
  'env.rewards.body_pose_tracking.weight': '控制身体跟随目标姿态的优先级。零表示关闭，调为正值会鼓励跟随，过高可能限制自主平衡。',
  'env.rewards.head_pose_bias.weight': '控制头部偏置项对总奖励的贡献。零表示关闭，绝对值越大影响越强，正负号会改变优化方向。',
  'env.events.push_robot.params.velocity_range.x': '模拟前后方向的速度扰动，单位为米/秒。扩大范围能练习更强的前后纠偏，但初期更容易跌倒。缩小范围更容易起步。',
  'env.events.push_robot.params.velocity_range.y': '模拟左右方向的速度扰动，单位为米/秒。扩大范围增加侧向平衡难度，缩小范围减少侧向纠偏练习。',
  'env.events.foot_friction.params.ranges': '模拟地面抓地力。降低下限会遇到更滑的地面，提高上限会遇到抓地更强的地面。范围越宽，适应难度越高。',
  'env.events.encoder_bias.params.bias_range': '模拟关节零点误差，单位为弧度。扩大范围可覆盖更大的校准偏差，但精确控制更难。缩小范围更依赖准确校准。',
  'env.events.randomize_com.params.ranges': '模拟装配引起的重心变化。扩大范围增加平衡难度，缩小范围更容易学会固定重心下的步态。0.003 米等于 3 毫米。',
  'env.events.randomize_mass_inertia.params.alpha_range': '按比例改变质量和转动惯量，1 表示原值。扩大范围会让同样的动作产生更多种加速度，缩小范围更容易学到一致的响应。',
  'env.events.randomize_joint_friction.params.scale_range': '模拟关节阻力。低于 1 减小摩擦，高于 1 增大摩擦。范围越宽，越需要适应不同阻力。',
  'env.events.randomize_armature.params.ranges': '模拟电机转子惯量差异。比例越大，相同力矩下关节加速越慢。比例越小，响应越快。扩大范围增加控制难度。',
};

function parameterInfo(param) {
  const value = Array.isArray(param.default)
    ? param.default.join(param.type === 'range' ? ' 至 ' : ', ')
    : param.default;
  const limits = param.min != null && param.max != null
    ? `，允许范围 ${param.min} 至 ${param.max}` : '';
  return `默认值 ${value}${limits}。`;
}

function initialValues(schema, overrides) {
  const values = {};
  for (const group of schema?.groups || []) for (const param of group.params) {
    const saved = overrides && Object.hasOwn(overrides, param.key) ? overrides[param.key] : undefined;
    if (param.type === 'vector') values[param.key] = Array.isArray(saved) ? saved.join(',') : String(saved ?? (param.default || []).join(','));
    else if (param.type === 'range') values[param.key] = Array.isArray(saved) ? [...saved] : [...(param.default || [])];
    else values[param.key] = saved ?? param.default;
  }
  return values;
}

export function ParamsFields({recipeId, motion, overrides, onChange}) {
  const [loadError,setLoadError]=useState('');
  const [schema, setSchema] = useState(null);
  const [values, setValues] = useState({});
  const [errors, setErrors] = useState({});
  const saved = useRef(overrides);
  saved.current = overrides;

  useEffect(() => {
    let live = true;
    const controller = new AbortController();
    setSchema(null);setLoadError('');
    const query=new URLSearchParams({recipe:recipeId});
    if(motion){
      query.set('task',motion.goal||'tracking');
      if(motion.goal==='invert')query.set('hold',motion.hold);
    }
    request(`/api/schema?${query}`, {signal: controller.signal})
      .then(data => {
        if (!live) return;
        setSchema(data);
        setValues(initialValues(data, saved.current));
        setErrors({});
      })
      .catch(e => { if (live) setLoadError(e.message); });
    return () => { live = false; controller.abort(); };
  }, [recipeId,motion?.id]);

  const activeTip = useRef(null);
  const hide = () => {
    activeTip.current?.hidePopover();
    activeTip.current = null;
  };
  const show = event => {
    const button = event.currentTarget;
    const box = button.querySelector('[role=tooltip]');
    if (!box.showPopover || activeTip.current === box) return;
    hide();
    activeTip.current = box;
    const anchor = button.getBoundingClientRect();
    box.showPopover();
    box.style.left = Math.max(8, Math.min(anchor.left, innerWidth - box.offsetWidth - 8)) + 'px';
    box.style.top = (anchor.bottom + box.offsetHeight + 8 < innerHeight
      ? anchor.bottom : anchor.top - box.offsetHeight) + 'px';
  };
  useEffect(() => {
    const dismiss = e => {
      if (e.key === 'Escape' && activeTip.current) {
        e.stopPropagation();
        hide();
      }
    };
    window.addEventListener('keydown', dismiss, true);
    window.addEventListener('scroll', hide, true);
    window.addEventListener('resize', hide);
    return () => {
      hide();
      window.removeEventListener('keydown', dismiss, true);
      window.removeEventListener('scroll', hide, true);
      window.removeEventListener('resize', hide);
    };
  }, [recipeId,motion?.id]);

  if(loadError)return html`<div role="alert" class="notice red">训练参数未加载 · ${loadError}</div>`;
  if (!schema?.groups?.length) return null;
  const total = schema.groups.reduce((sum, group) => sum + group.params.length, 0);

  const change = (key, value) => {
    const updated = {...values, [key]: value};
    setValues(updated);
    const result = normalizeOverrides(schema, updated);
    setErrors(result.errors);
    onChange(result.overrides, Object.keys(result.errors).length > 0);
  };
  const reset = () => {
    setValues(initialValues(schema, null));
    setErrors({});
    onChange({}, false);
  };
  const control = param => {
    const value = values[param.key];
    const numeric = (current, update, upper = false) => html`<input aria-describedby=${'note-'+param.key} id=${upper ? param.key + "-max" : param.key} aria-label=${param.type === "range" ? param.label + (upper ? "上限" : "下限") : param.label} type="number" inputmode="decimal" value=${current} min=${param.min} max=${param.max} step="any" onInput=${e => update(e.target.value)}/>`;
    if (param.type === 'number') return numeric(value, next => change(param.key, next));
    if (param.type === 'range') return html`<div class="param-range">${numeric(value?.[0], next => change(param.key, [next, value?.[1]]))}<span aria-hidden="true">–</span>${numeric(value?.[1], next => change(param.key, [value?.[0], next]), true)}</div>`;
    if (param.type === 'select') return html`<select aria-describedby=${'note-'+param.key} id=${param.key} value=${value} onChange=${e => change(param.key, e.target.value)}>${(param.options || []).map(option => html`<option value=${option.value}>${option.label}</option>`)}</select>`;
    if (param.type === 'vector') return html`<input aria-describedby=${'note-'+param.key} id=${param.key} type="text" inputmode="numeric" value=${value} placeholder=${(param.default || []).join(',')} onInput=${e => change(param.key, e.target.value)}/>`;
    return null;
  };

  return html`<div class="params-box">
    <div class="params-head"><div><span class="field-label">训练参数</span><small>问号可查看默认值和取值范围。双输入框左侧为下限，右侧为上限。改动后需用相同设置通过短试跑。</small></div><span class="params-count">${Object.keys(overrides || {}).length} / ${total} 项已修改</span></div>
    <div class="param-groups">${schema.groups.map(group => html`<details class="param-group" open=${!motion||group.id==='timing'||group.id==='rewards'} key=${group.id}><summary><span>${group.title}</span><small>${group.params.length} 项</small></summary><div class="param-grid">${group.params.map(param => html`<div class="advanced-field param-field">
      <span><label for=${param.key}>${param.label}</label>
        <button type="button" class="param-help" aria-label=${param.label + '默认值与范围'}
          aria-describedby=${'tip-' + param.key} title=${'showPopover' in HTMLElement.prototype ? undefined : parameterInfo(param)}
          onMouseEnter=${show} onMouseLeave=${hide} onFocus=${show} onBlur=${hide} onClick=${show}>
          <${Icon} name="help" size=${16}/>
          <span popover="manual" role="tooltip" id=${'tip-' + param.key}>${parameterInfo(param)}</span>
        </button>${errors[param.key] && html`<i class="custom-mark"/>`}</span>${control(param)}<small id=${'note-'+param.key}>${tips[param.key] || param.help}</small>${errors[param.key] && html`<small class="param-error" role="alert">${errors[param.key]}</small>`}</div>`)}</div></details>`)}</div>
    <div class="advanced-bottom"><span>修改 ${Object.keys(overrides || {}).length} 项 · 共 ${total} 项</span><button class="text-button" type="button" onClick=${reset}>恢复默认</button></div>
  </div>`;
}
