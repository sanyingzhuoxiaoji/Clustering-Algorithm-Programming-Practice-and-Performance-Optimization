// 按同一数据、同一种子逐组求解；原始记录保留到导出的 CSV，不用最优一次代替平均值。
window.initExperiments = function(root, catalog, methods, getParams, run) {
  const metrics = {ari:'ARI ↑',nmi:'NMI ↑',sil:'轮廓系数 ↑',db:'DB ↓',ch:'CH ↑',sse:'原空间 SSE',
    coverage:'覆盖率',f1:'噪声 F1 ↑',noise:'噪声点',iterations:'迭代次数',ms:'用时 (ms)',mb:'峰值 (MiB)'};
  const modes = {compare:'算法对比',ablate:'模块消融',noise:'噪声比例',bridges:'桥接点数量',n:'数据规模'};
  const levels = {noise:[0,.05,.1,.2,.3,.4], bridges:[0,6,12,24,36,48], n:[120,240,480,720,960]};
  const short = {...methods,single:'单链接',ward:'Ward'};
  const opts = obj => Object.entries(obj).map(([key,text])=>`<option value="${key}">${text}</option>`).join('');
  root.innerHTML=`<h1>对比实验</h1><form class="expPick">
    <label>实验类型<select id="mode">${opts(modes)}</select></label>
    <label>测试样例<select id="dataset">${opts(Object.fromEntries(Object.entries(catalog).map(([k,v])=>[k,v[0]])))}<option value="all">全部样例</option></select></label>
    <label>重复次数<input type="number" id="runs" value="1" min="1" max="20" required></label>
    <label>观察指标<select id="metric">${opts(metrics)}</select></label>
    <button id="go">开始实验</button><button type="button" id="stop" disabled>停止</button></form>
    <p id="scope" class="muted"></p>
    <div class="expLine"><strong id="status" role="status">尚未运行</strong><div class="tools"><button id="saveChart" disabled>导出 SVG</button><button id="saveData" disabled>导出原始 CSV</button></div></div>
    <div id="expPlot"></div><div id="expTable"></div>`;
  const q=id=>root.querySelector('#'+id);
  let records=[], chart='', cancel=false, activeMode='';
  function scope(){
    const mode=q('mode').value;
    q('dataset').disabled=!!levels[mode];
    if(levels[mode])q('dataset').value={noise:'noisy',bridges:'bridge',n:'blobs'}[mode];
    q('metric').value=mode==='n'?'ms':'ari';
    q('scope').textContent=(mode==='ablate'?'M1 密度初始化、M2 最大分裂收益、M3 密度加权与拒分、M4 谱嵌入。':
      levels[mode]?'每个档位在同一批生成样本上对比 8 种方法。':'使用固定 CSV 样例。')+`使用样例建议的 K 和 Eps，其他参数取自过程回放页。${methods.route}${mode==='ablate'?'按不同模块组合运行':'默认启用全部模块'}。重复实验依次增加种子，图示首轮散点和均值 ± 总体标准差。`;
  }
  q('mode').onchange=scope;scope();
  const fmt=x=>x==null?'—':Number(x.toPrecision(4)).toString();
  function stats(list,key){
    const a=list.map(r=>r.metrics[key]).filter(Number.isFinite);
    if(!a.length)return [null,null];
    const mu=a.reduce((sum,x)=>sum+x,0)/a.length;
    return [mu, Math.sqrt(a.reduce((sum,x)=>sum+(x-mu)**2,0)/a.length)];
  }
  function draw(){
    if(!records.length)return;
    const metric=q('metric').value, sweep=!!levels[activeMode];
    const columns=[...new Set(records.map(r=>r.algorithm))];
    const groups=[...new Set(records.map(r=>r.group))];
    const table=groups.map(group=>columns.map(algorithm=>{
      const rows=records.filter(r=>r.group===group && r.algorithm===algorithm);
      return {rows,stats:Object.fromEntries(Object.keys(metrics).map(key=>[key,stats(rows,key)]))};
    }));
    const width=1140, left=151, cell=(width-left-17)/columns.length;
    const text=(x,y,str,size=13,anchor='middle',color='#203854')=>`<text x="${x}" y="${y}" font-size="${size}" text-anchor="${anchor}" fill="${color}">${str}</text>`;
    const line=(x,y,u,v,c='#dce5ef',w=1)=>`<line x1="${x}" y1="${y}" x2="${u}" y2="${v}" stroke="${c}" stroke-width="${w}"/>`;
    const rect=(x,y,w,h,c)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${c}"/>`;
    let s=text(18,28,modes[activeMode]+' · '+ metrics[metric],17,'start'), top=65;
    columns.forEach((label,j)=>{s+=text(left+cell*(j+.5),55,label)});
    const values=table.flatMap(row=>row.map(a=>a.stats[metric][0])).filter(Number.isFinite);
    const lo=Math.min(...values),hi=Math.max(...values);
    for(const [i,row] of table.entries()){
      const y=top+i*42;
      s+=text(16,y+25,groups[i],13,'start');
      row.forEach(({stats},j)=>{
        const [v,dev]=stats[metric], z=hi===lo?.6:(v-lo)/(hi-lo);
        s+=rect(left+cell*j,y,cell-3,39,v==null?'#f0f3f6':`hsl(216,70%,${96-z*55}%)`);
        s+=text(left+cell*(j+.5),y+24,fmt(v)+(dev?' ± '+fmt(dev):''),12,'middle',v!=null&&z>.59?'white':'#172b45');
      });
    }
    top+=groups.length*42+20;
    s+=text(16,top,'颜色越深表示数值越大，不代表一定更好。— 表示指标不适用。',12,'start','#526982');
    top+=38;
    if(sweep && values.length){
      const min=Math.min(lo,0), max=hi===min?min+1:hi;
      const x=i=>left+(width-left-50)*i/Math.max(1,groups.length-1), y=v=>top+240*(max-v)/(max-min);
      for(let i=0;i<=4;i++){
        const v=min+(max-min)*i/4;
        s+=text(left-14,y(v)+5,fmt(v),12,'end')+line(left,y(v),width-40,y(v));
      }
      groups.forEach((g,i)=>{s+=text(x(i),top+264,g)});
      columns.forEach((label,j)=>{
        const color=window.clusterColor(j);let previous=null;
        table.forEach((row,i)=>{
          const v=row[j].stats[metric][0];
          if(v==null){previous=null;return;}
          if(previous)s+=line(...previous,x(i),y(v),color,2);
          s+=`<circle cx="${x(i)}" cy="${y(v)}" r="4" fill="${color}"/>`;
          previous=[x(i),y(v)];
        });
        s+=rect(34+j*137,top+287,13,5,color)+text(53+j*137,top+294,label,13,'start');
      });
      top+=330;
    }
    // 选中的指标用柱形和误差线展示：每个样例独立缩放，允许 ARI 等为负值。
    for(const [i,row] of table.entries()){
      const bounds=row.flatMap(a=>{const [v,d]=a.stats[metric];return v==null?[]:[v-d,v+d]});
      if(!bounds.length)continue;
      const bottom=Math.min(...bounds,0), upper=Math.max(...bounds,0);
      const y=v=>top+105-90*(v-bottom)/(upper-bottom||1);
      s+=text(16,top+42,groups[i],13,'start')+text(16,top+65,metrics[metric],12,'start','#526982')+line(left,y(0),width-17,y(0));
      row.forEach(({stats},j)=>{
        const [v,d]=stats[metric], x=left+cell*(j+.5);
        if(v!=null){
          s+=rect(x-24,Math.min(y(v),y(0)),48,Math.abs(y(v)-y(0)),window.clusterColor(j));
          if(d>0)for(const u of [v-d,v+d])s+=line(x,y(v),x,y(u),'#192e4b',2)+line(x-7,y(u),x+7,y(u),'#192e4b',2);
        }
        s+=text(x,top+124,columns[j],12);
      });
      top+=147;
    }
    if(!sweep){
      for(const [i,row] of table.entries()){
        s+=text(16,top+52,groups[i],13,'start');
        row.forEach(({rows},j)=>{
          if(!rows.length)return;
          const {xy,labels}=rows[0];const x=left+j*cell;
          const a=xy.map(t=>t[0]),b=xy.map(t=>t[1]);
          const cx=(Math.max(...a)+Math.min(...a))/2,cy=(Math.max(...b)+Math.min(...b))/2;
          const scale=Math.min((cell-12)/(Math.max(...a)-Math.min(...a)||1),92/(Math.max(...b)-Math.min(...b)||1));
          s+=rect(x,top,cell-3,104,'#f3f6fb');
          xy.forEach(([u,v],r)=>{s+=`<circle cx="${(x+cell/2+(u-cx)*scale).toFixed(1)}" cy="${(top+52-(v-cy)*scale).toFixed(1)}" r="1.65" fill="${window.clusterColor(labels[r])}"/>`});
          s+=text(x+cell/2,top+121,columns[j],12);
        });top+=145;
      }
    }
    chart=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${top}" font-family="Microsoft YaHei, sans-serif">${rect(0,0,width,top,'white')}${s}</svg>`;
    q('expPlot').innerHTML=chart;
    q('expTable').innerHTML='<table><thead><tr><th>样例</th><th>方法</th>'+Object.values(metrics).map(t=>`<th>${t}</th>`).join('')+'</tr></thead><tbody>'+table.map((row,i)=>row.map((item,j)=>`<tr><td>${groups[i]}</td><td>${columns[j]}</td>${Object.values(item.stats).map(([v,d])=>`<td>${fmt(v)}${d?' ± '+fmt(d):''}</td>`).join('')}</tr>`).join('')).join('')+'</tbody></table>';
  }
  q('metric').onchange=draw;
  q('stop').onclick=()=>{cancel=true;q('stop').disabled=true;};
  root.querySelector('form').onsubmit=async event=>{
    event.preventDefault();
    const p=getParams(), mode=q('mode').value, dataset=q('dataset').value, repeats=+q('runs').value;
    activeMode=mode;records=[];cancel=false;
    q('expPlot').replaceChildren();q('expTable').replaceChildren();
    const jobs=[];
    const moduleSets=mode==='ablate'?['','1','12','123','1234','234','134','124']:['1234'];
    for(const key of dataset==='all'?Object.keys(catalog):[dataset]){
      const [name,k,eps]=catalog[key];
      for(const level of levels[mode]||[null])for(const modules of moduleSets){
        for(const method of mode==='ablate'?['route']:Object.keys(methods))for(let i=0;i<repeats;i++){
          const args={...p,key,k,eps,method,modules,compact:true,seed:(p.seed+i)>>>0};
          if(level!=null)args[mode]=level;
          jobs.push({args,group:level==null?name:mode==='noise'?`${Math.round(level*100)}%`:`${modes[mode]} ${level}`,
            algorithm:mode==='ablate'?modules?[...modules].map(x=>'M'+x).join('+'):'无模块':short[method]});
        }
      }
    }
    for(const id of ['go','saveChart','saveData','runs','dataset','mode'])q(id).disabled=true;
    q('stop').disabled=false;
    try{
      for(const job of jobs){
        if(cancel)break;
        q('status').textContent=`${records.length} / ${jobs.length} · ${job.group} · ${job.algorithm}`;
        const r=await run(job.args);
        records.push({...job,...r});
      }
      q('status').textContent=`${modes[mode]} · ${cancel?'已停止':'已完成'} ${records.length} / ${jobs.length}`;
    }catch(e){q('status').textContent='实验中断：'+e.message;}
    finally{
      for(const id of ['go','runs','mode'])q(id).disabled=false;
      q('dataset').disabled=!!levels[mode];q('stop').disabled=true;
      q('saveChart').disabled=q('saveData').disabled=!records.length;draw();
    }
  };
  q('saveChart').onclick=()=>window.saveFile(`${activeMode}_${q('metric').value}.svg`,chart);
  q('saveData').onclick=()=>{
    const cols=Object.keys(records[0].args), vals=Object.keys(records[0].metrics);
    const rows=[['group','algorithm',...cols,...vals],...records.map(r=>[r.group,r.algorithm,...cols.map(k=>k==='method'?methods[r.args[k]]:r.args[k]),...vals.map(k=>r.metrics[k])])];
    window.saveFile(activeMode+'.csv',rows.map(row=>row.join(',')).join('\r\n'));
  };
};
