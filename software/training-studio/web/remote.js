import {html,useState,useEffect} from '/shared/vendor/preact-htm.module.js';
import {request} from './client.js';
import {Badge} from './ui.js';

const pref='studio-ssh-connection';
function initial(){
  try{return JSON.parse(localStorage.getItem(pref))||{};}catch{return {};}
}
export function Remote(){
  const [form,setForm]=useState(initial),[status,setStatus]=useState(null),[busy,setBusy]=useState(''),[error,setError]=useState('');
  const [secret,setSecret]=useState('');
  const pending=!!busy||!!status?.stage;
  useEffect(()=>{
    if(busy&&busy!=='deploy')return;
    let live=true;
    const poll=()=>request('/api/ssh/status').then(s=>{if(live)setStatus(s);}).catch(e=>{if(live)setError(e.message);});
    poll();const timer=setInterval(poll,busy?1200:5000);
    return ()=>{live=false;clearInterval(timer);};
  },[busy]);
  async function action(kind){
    if(pending)return;
    if(kind==='deploy'&&!confirm('向 '+form.host+' 上传当前 Studio、训练源码及机器人资源，安装依赖并后台启动服务？请确认服务器可信，家目录有足够的持久化空间。'))return;
    setBusy(kind);setError('');setSecret('');
    try{
      const target={host:(form.host||'').trim(),user:(form.user||'').trim(),port:form.port?Number(form.port):null,studio_port:Number(form.studio_port||18094)};
      const result=await request('/api/ssh/'+kind,{method:'POST',body:['connect','deploy'].includes(kind)?target:{},blob:kind==='package'});
      if(kind==='package'){
        const url=URL.createObjectURL(result),a=document.createElement('a');
        a.href=url;a.download='microduck-remote.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
      }else{
        const {worker_token,...connection}=result;
        setSecret(worker_token||'');
        setStatus(connection);
        if(kind==='connect'||kind==='deploy'){try{localStorage.setItem(pref,JSON.stringify(target));}catch{}}
      }
    }catch(e){setError(e.message);}finally{setBusy('');}
  }
  const field=(name,title,placeholder,number=false)=>html`<label>${title}<input type=${number?'number':'text'} min=${number?(name==='port'?1:1024):undefined} max=${number?65535:undefined} required=${name==='host'} placeholder=${placeholder} value=${form[name]??''} onInput=${e=>setForm({...form,[name]:e.target.value})}/></label>`;
  const target=status?.target;
  return html`<div class="page-enter"><div class="page-heading"><div><h1>SSH 训练</h1><p>在自己的服务器或租用的 GPU 实例上运行 Studio。</p></div><${Badge}>${target?'隧道已连接':'本机控制台'}<//></div>
    <div class="ssh-grid">
      <section class="panel teach-input">
        <h2>${target?'远端训练台':'连接服务器'}</h2>
        ${target?html`<b>${target.user?target.user+'@':''}${target.host} · Studio ${target.studio_port}</b>
          ${secret&&html`<details><summary>查看本次部署的登录令牌</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">${secret}</pre><button class="btn" onClick=${()=>setSecret('')}>清除页面中的令牌</button></details>`}
          <a class="btn primary full" href=${'http://127.0.0.1:'+target.studio_port+'/'} target="_blank" rel="noopener noreferrer">打开远端训练台 ↗</a>
          <p>在新标签页输入访问令牌。请确认顶部显示「SSH 远端」，再创建实验。</p>
          <button class="btn" disabled=${pending} onClick=${()=>action('disconnect')}>断开 SSH 隧道</button>`:
        html`<form class="ssh-form" onSubmit=${e=>{e.preventDefault();action(e.submitter?.value==='deploy'?'deploy':'connect');}}>
          ${field('host','服务器地址或 SSH 别名','gpu-server 或服务器 IP')}
          ${field('user','SSH 用户名','留空使用 SSH 默认用户')}
          ${field('port','SSH 端口','默认 22 或 SSH 配置',true)}
          ${field('studio_port','Studio 端口','默认 18094，两端一致',true)}
          <button type="submit" value="connect" class="btn full" disabled=${pending||!status?.available}>${busy==='connect'?'正在连接…':'连接 SSH'}</button>
          <button type="submit" value="deploy" class="btn primary full" disabled=${pending||!status?.available}>${busy==='deploy'?'部署中…':'一键部署并连接'}</button>
        </form>`}
        ${status?.stage&&html`<p role="status">${status.stage}</p>`}
        <p>自动部署目录与令牌位置</p>
        <pre>~/.local/share/onerobot-ssh/${target?.studio_port||form.studio_port||18094}/
cat ~/.local/share/onerobot-ssh/${target?.studio_port||form.studio_port||18094}/state/worker.token</pre>
        ${status&&!status.available&&html`<p role="alert">请在运行本地 Studio 的系统中安装 OpenSSH 客户端。</p>`}
        ${(error||status?.error)&&html`<p role="alert">${error||status.error}</p>`}
        <p>使用本机 SSH 密钥、Agent 或配置文件。仅在浏览器保存上次连接的地址、用户名和端口。</p>
        <p>实验、机器人模型和检查点分别保存在各自主机。断开隧道不会停止远端训练或云端计费。用完请在云平台确认关机或释放实例。</p>
      </section>
      <section class="panel teach-input">
        <h2>首次使用</h2>
        <b>1　准备 Linux GPU 服务器</b>
        <p>准备 NVIDIA 驱动、Bash、uv、flock 和 unzip。先在本机终端登录一次 SSH，核对服务器指纹，确保使用密钥即可登录。服务器只需开放 SSH 端口。</p>
        <b>2　选择「一键部署并连接」</b>
        <p>自动上传源码、安装 Python 3.12 和训练依赖并后台启动。首次安装需要联网。完成后展开登录令牌，复制到远端训练台。服务仍在运行时直接选「连接 SSH」。</p>
        <p>每个端口单独保存环境和实验。请确认服务器家目录可持久保存。需要指定数据盘时可手动部署。</p>
        <h2>手动部署（可选）</h2>
        <b>上传运行包</b>
        <button class="btn full" disabled=${pending} onClick=${()=>action('package')}>${busy==='package'?'正在打包…':'下载远端运行包 ZIP'}</button>
        <p>包含当前 Studio、训练引擎源码、机器人资源和依赖清单。使用云平台文件管理器或 scp 上传到服务器的持久化目录。</p>
        <b>在服务器解压并启动</b>
        <pre>unzip microduck-remote.zip
cd microduck-remote/software/training-studio
bash ssh-worker.sh</pre>
        <p>首次启动会安装训练依赖。记下终端显示的访问令牌，再回到本页连接。默认数据目录为 ~/.local/share/onerobot-studio。云实例请先把 STUDIO_STATE 指向持久化磁盘。</p>
      </section>
    </div></div>`;
}
