'use strict';
(() => {
  const el = id => document.getElementById(id);
  let catalog, methods, result, index = 0, timer, noticeTimer;
  const views = {scatter:'散点与质心轨迹',tree:'二分树状图',heat:'聚类热力图',radar:'群体雷达图',
    sse:'训练代价变化',density:'局部密度',graph:'近邻关系图',embed:'谱嵌入',three:'三维 PCA',
    silhouette:'最终轮廓系数',truth:'真实分组'};
  const hints = {
    km:'随机选择初始质心，随后交替分配样本和更新质心。',plus:'按距离平方选择分散的初始质心，再迭代更新。',
    bisect:'每次二分当前 SSE 最大的簇。播放时观察哪一簇被拆开，以及子簇中心的移动。',
    route:'从一个簇开始，每次只拆开一个簇。关闭部分改进模块，可观察它们对结果的影响。',
    dbscan:'邻域内样本数达到 MinPts 的点为核心点。灰色点是未归入任何簇的噪声。',
    spectral:'与改良二分K-Means 使用相同的噪声识别、近邻图和谱嵌入规则，最后用 K-Means++ 直接划分为 K 个簇。',
    single:'按两簇最近样本的距离合并。稀疏桥接点可能将不同簇串在一起。',ward:'每次优先合并使 SSE 增幅最小的两个簇。'};

  function notify(message, stay = false) {
    clearTimeout(noticeTimer);
    el('notice').textContent = message;
    el('notice').hidden = false;
    if (!stay) noticeTimer = setTimeout(() => el('notice').hidden = true, 5500);
  }
  async function request(path, data = {}) {
    const response = await fetch('/' + path, {method:'POST',headers:{'X-Cluster':'lab','Content-Type':'application/json'},body:JSON.stringify(data)});
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || '操作失败，请检查输入');
    return body;
  }
  window.saveFile = async (name,text) => {
    try { notify('已保存至 ' + (await request('save',{name,text})).file); }
    catch (e) { notify('保存失败：' + e.message); }
  };
  const run = p => request('run',p);
  function params() {
    const p = {key:el('key').value,method:el('method').value,
      modules:[...el('route').querySelectorAll(':checked')].map(i=>i.value).join('')};
    for (const input of el('params').querySelectorAll('input[type=number]')) p[input.id]=input.valueAsNumber;
    return p;
  }
  function options(select, values) {
    select.replaceChildren(...Object.entries(values).map(([value,text])=>new Option(text,value)));
  }
  function configure(changeData) {
    const {key,method:m} = params();
    if (changeData) { el('k').value = catalog[key][1]; el('eps').value = catalog[key][2]; }
    el('hint').textContent = hints[m];
    el('route').hidden = m !== 'route';
    el('kRow').hidden = m === 'dbscan';
    el('dbParams').hidden = m !== 'dbscan';
    el('advanced').hidden = ['single','ward','dbscan'].includes(m);
    for(const id of ['neighbors','alpha','cutoff']) {
      el(id).parentElement.hidden = m !== 'route' && !(m==='spectral' && id !== 'alpha');
    }
  }
  const fmt = v => v == null ? '—' : v!==0 && Math.abs(v)<.0001 ? v.toExponential(2) : Number(v.toPrecision(4)).toLocaleString('zh-CN',{maximumSignificantDigits:5});
  function display(r) {
    const prev = el('view').value;
    result = r;
    const valid = Object.entries(views).filter(([key])=>{
      switch(key){
        case 'tree':return ['route','bisect'].includes(r.method);
        case 'graph':return r.edges?.length;
        case 'embed':return r.embedding;
        case 'density':return r.density;
        case 'three':return r.names.length>2;
        case 'sse':return r.steps.length>1;
        case 'silhouette':return r.silhouette;
        default:return true;
      }
    });
    options(el('view'),Object.fromEntries(valid));
    if(valid.some(([key])=>key===prev)) el('view').value=prev;
    if(r.variance.length) el('view').options[0].text='二维 PCA 与质心轨迹';
    el('heading').textContent = r.name;
    const modules = ['密度初始化','最大分裂收益','密度加权与噪声识别','谱嵌入'];
    const desc = r.method==='route' ? ` · ${[...r.params.modules].map(x=>modules[x-1]).join(' + ') || '未启用改进模块'}` : '';
    el('meta').textContent = `${methods[r.method]}${desc} · ${r.X.length} 个样本 · ${r.names.length} 维 · 种子 ${r.params.seed}`;
    const scoreNames = {ari:'ARI ↑',nmi:'NMI ↑',sil:'轮廓系数 ↑',db:'DB ↓',ch:'CH ↑',sse:'原空间 SSE',
      coverage:'覆盖率',f1:'噪声 F1',noise:'噪声点',iterations:'迭代次数',ms:'用时 / ms',mb:'峰值 / MiB'};
    el('scores').replaceChildren(...Object.entries(scoreNames).map(([key,label])=>{
      const slot = document.createElement('span'), value=document.createElement('b');
      slot.textContent=label;
      value.textContent=key==='coverage' ? (r.metrics[key]*100).toFixed(1)+'%' : fmt(r.metrics[key]);
      slot.append(value);return slot;
    }));
    el('scrub').max=r.steps.length-1;
    el('picture').disabled=el('sheet').disabled=false;
    draw(r.steps.length-1);
  }
  function draw(i) {
    if(!result) return;
    const last = result.steps.length-1, v=el('view').value;
    const fixed = ['truth','silhouette','density','graph'].includes(v) || !last;
    index=Math.min(last,Math.max(i,0));
    const frame=result.steps[index];
    const count=new Set(frame.labels.filter(l=>l>=0)).size;
    el('scrub').value=index;
    el('position').value=`${index+1} / ${last+1}`;
    el('back').disabled = index===0;
    el('next').disabled = index===last;
    el('angleRow').hidden = v!=='three';
    el('play').parentElement.hidden=fixed;
    el('stage').textContent = fixed ? views[v] + (last ? '' : ` · ${count} 个簇`) :
      `${index===0?'初始化':frame.split==null?`迭代 ${index}`:`第 ${index} 次分裂`} · ${count} 个簇 · 代价 ${fmt(frame.cost)}`;
    el('canvas').innerHTML=window.plot(v,result,index,+el('angle').value*Math.PI/180);
  }
  function pause(){
    clearInterval(timer);timer=null;
    el('play').querySelector('path').setAttribute('d','M6 4L16 10L6 16Z');
    el('play').title='播放';el('play').setAttribute('aria-label','播放');
  }
  function play(){
    if(timer) return pause();
    const last=result.steps.length-1;
    if(index===last)draw(0);
    el('play').querySelector('path').setAttribute('d','M6 4H8V16H6Z M12 4H14V16H12Z');
    el('play').title='暂停';el('play').setAttribute('aria-label','暂停');
    timer=setInterval(()=>{ draw(index+1); if(index===last)pause(); },+el('speed').value);
  }
  async function apply(event){
    event?.preventDefault();pause();
    const p=params();
    el('params').inert=true;el('apply').textContent='计算中…';
    try { el('notice').hidden=true; display(await run(p)); }
    catch(e){notify('运行失败：'+e.message,true);}
    finally {el('params').inert=false;el('apply').textContent='运行聚类';}
  }
  function tab(compare){
    pause();el('labTab').setAttribute('aria-pressed',!compare);el('expTab').setAttribute('aria-pressed',compare);
    el('lab').hidden=compare;el('experiments').hidden=!compare;
  }
  el('key').onchange=()=>configure(true);
  el('method').onchange=()=>configure(false);
  el('params').onsubmit=apply;
  el('labTab').onclick=()=>tab(false);el('expTab').onclick=()=>tab(true);
  el('back').onclick=()=>{pause();draw(index-1);};el('next').onclick=()=>{pause();draw(index+1);};
  el('play').onclick=play;el('speed').onchange=()=>{if(timer){pause();play();}};
  el('scrub').oninput=e=>{pause();draw(+e.target.value);};
  el('view').onchange=()=>{pause();draw(index);};el('angle').oninput=()=>draw(index);
  const title=()=>`${result.key}_${methods[result.method]}_${el('view').value}_${index+1}`;
  el('picture').onclick=()=>window.saveFile(title()+'.svg',el('canvas').querySelector('svg').outerHTML);
  el('sheet').onclick=()=>{
    const r=result;
    const rows=[['样本',...r.names,'真实标签',...r.steps.map((_,i)=>`步骤${i+1}`),'最终标签','轮廓系数']];
    r.X.forEach((x,i)=>rows.push([i+1,...x,r.y[i],...r.steps.map(s=>s.labels[i]),r.labels[i],r.silhouette?.[i]]));
    window.saveFile(title()+'.csv',rows.map(row=>row.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\r\n'));
  };
  const keepAlive=setInterval(()=>request('ping').catch(()=>notify('本地服务已停止，请重新打开程序',true)),30000);
  el('exit').onclick=async()=>{
    pause();clearInterval(keepAlive);await request('exit');document.body.textContent='聚类实验室已退出，可以关闭此页面。';
  };
  async function start(){
    ({catalog,methods}=await request('config'));
    options(el('key'),Object.fromEntries(Object.entries(catalog).map(([k,v])=>[k,v[0]])));
    options(el('method'),methods);el('key').value='blobs';el('method').value='route';configure(true);
    el('apply').disabled=false;
    await apply();
    window.initExperiments(el('experiments'),catalog,methods,params,run);
    el('expTab').disabled=false;
  }
  start().catch(e=>notify('加载失败：'+e.message,true));
})();
