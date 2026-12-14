// 所有视图都从同一份求解轨迹读取，导出 SVG 无外部资源依赖。
window.clusterColor = i => i<0?'#8592a5':['#2364cc','#e47731','#119579','#8959c5','#d04d77','#b69315','#0088af','#804438'][i] || `hsl(${(i*137)%360},68%,40%)`;
window.plot = function(view,r,t,angle=0){
  const ink='#172b45',grid='#dee6f0',quiet='#516783',blue='#2364cc',color=window.clusterColor;
  const f=r.steps[t], lab=view==='truth'?r.y:view==='silhouette'?r.labels:f.labels;
  const ids=Array.from(new Set(lab)).sort((a,b)=>a-b), groups=ids.filter(i=>i>=0);
  const members=g=>lab.flatMap((x,i)=>x===g?[i]:[]);
  const avg=a=>a.reduce((s,x)=>s+x,0)/a.length;
  const fmt=v=>Number(v.toPrecision(3)), pt=x=>Number(x.toFixed(2));
  const text=(x,y,s,a='middle',size=14,c=quiet)=>`<text x="${x}" y="${y}" font-size="${size}" text-anchor="${a}" fill="${c}">${s}</text>`;
  const line=(x,y,u,v,c=grid,w=1)=>`<line x1="${pt(x)}" y1="${pt(y)}" x2="${pt(u)}" y2="${pt(v)}" stroke="${c}" stroke-width="${w}"/>`;
  const dot=(x,y,c,d=4,title='')=>`<circle cx="${pt(x)}" cy="${pt(y)}" r="${d}" fill="${c}" fill-opacity=".88" stroke="white" stroke-width=".65">${title?`<title>${title}</title>`:''}</circle>`;
  const rect=(x,y,w,h,c)=>`<rect x="${pt(x)}" y="${pt(y)}" width="${pt(w)}" height="${pt(h)}" fill="${c}"/>`;
  const label=g=>g<0?'噪声':`C${g+1}`;
  let body='';
  function legend(){
    let x=35,y=24;
    for(const g of ids){
      if(x>755){x=35;y+=23;}
      if(y>47)break;
      body+=dot(x,y-5,color(g),5)+text(x+11,y,`${label(g)} · ${members(g).length}`,'start',13,ink);
      x+=96;
    }
  }
  // 重放分裂记录，子节点保留真实父子关系；不能另跑一次凝聚聚类。
  function treeLayout(){
    const root={id:0}, leaves=[root];
    r.steps.slice(1,t+1).forEach(({split},step)=>{
      if(split==null)return;
      const node=leaves[split];
      node.children=[{id:split},{id:leaves.length}]; node.step=step+1;
      leaves[split]=node.children[0];leaves.push(node.children[1]);
    });
    return root;
  }
  function tree(heat){
    const n=r.X.length, root=treeLayout(), order=[], d=r.names.length;
    const binary=['route','bisect'].includes(r.method);
    const left=heat?212:670, x=node=>node.children?28+(left-58)*(node.step-1)/Math.max(1,t):left;
    const height=heat?350:380, top=heat?64:41;
    const row=j=>top+height*j/n;
    function walk(node){
      const start=order.length;
      if(node.children){
        const [a,b]=node.children.map(walk);
        const mid=(a+b)/2;
        body+=line(x(node),a,x(node),b,'#8098b6',1.6);
        node.children.forEach((kid,j)=>body+=line(x(node),[a,b][j],x(kid),[a,b][j],'#8098b6',1.6));
        body+=dot(x(node),mid,blue,5,`第 ${node.step} 次分裂`);
        if(!heat)body+=text(x(node)+7,mid-8,`第 ${node.step} 次 · ${order.length-start} 点`,'start',12);
        return mid;
      }
      order.push(...members(node.id));
      const pos=heat?row((start+order.length)/2):top+height*(leafNo++ + .5)/groups.length;
      if(heat){
        body+=rect(left-5,row(start),9,row(order.length)-row(start),color(node.id));
        body+=text(left-12,pos-3,label(node.id),'end',11,ink);
      }else{
        body+=dot(left,pos,color(node.id),6)+text(left+15,pos+5,`${label(node.id)} · ${order.length-start} 点`,'start',14,ink);
      }
      return pos;
    }
    let leafNo=0;
    if(binary)walk(root);else groups.forEach(id=>walk({id}));
    if(!heat){body+=text(28,24,'从左到右为分裂顺序，节点标注为分裂次数和父簇大小','start');return;}
    const begin=order.length;order.push(...members(-1));
    if(begin<n)body+=rect(left-5,row(begin),9,row(n)-row(begin),color(-1));
    const w=598/d;
    for(let j=0;j<d;j++){
      const col=r.X.map(v=>v[j]), mean=avg(col), sd=Math.sqrt(avg(col.map(x=>(x-mean)**2)))||1;
      const x=left+12+j*w;
      body+=`<g transform="translate(${x+w/2-9},55) rotate(-33)">${text(0,0,r.names[j],'start',12,ink)}</g>`;
      order.forEach((id,i)=>{
        const z=(col[id]-mean)/sd;
        body+=rect(x,row(i),w-1,height/n+.35,`hsl(${z>0?24:212},72%,${97-Math.min(2.5,Math.abs(z))*21}%)`);
      });
    }
    body+=text(418,446,'按当前簇排列 · 蓝色低于特征均值，橙色高于均值 · 灰条为噪声');
  }
  function radar(){
    legend();
    const features=[...r.names];
    if(features.length===2)features.push('横向标准差','纵向标准差');
    const profiles=groups.map(g=>{
      const rows=members(g).map(i=>r.X[i]);
      const values=r.names.map((_,i)=>avg(rows.map(row=>row[i])));
      if(values.length===2)values.push(...values.map((mu,j)=>Math.sqrt(avg(rows.map(v=>(v[j]-mu)**2)))));
      return values;
    });
    const position=(i,v)=>{const a=i*2*Math.PI/features.length;return [420+v*145*Math.sin(a),245-v*145*Math.cos(a)];};
    const polygon=(values,c,opacity)=>`<polygon points="${values.map((v,i)=>position(i,v).join(',')).join(' ')}" fill="${c}" fill-opacity="${opacity}" stroke="${c}" stroke-width="1.5"/>`;
    for(let s=1;s<=4;s++)body+=polygon(features.map(()=>s/4),grid,0);
    features.forEach((name,i)=>{body+=line(420,245,...position(i,1))+text(...position(i,1.15),name,'middle',13,ink);});
    profiles.forEach((values,j)=>{
      const norm=values.map((v,i)=>{
        const a=r.X.map(x=>x[i%r.names.length]);
        const lo=Math.min(...a),range=Math.max(...a)-lo||1;
        return i>=r.names.length?2*v/range:(v-lo)/range;
      });
      body+=polygon(norm,color(j),.085);
      norm.forEach((v,i)=>body+=dot(...position(i,v),color(j),3.8,`${label(groups[j])} ${features[i]}: ${fmt(values[i])}`));
    });
    body+=text(420,448,groups.length?'各轴按全样本极差归一化，悬停查看原值':'没有可展示的有效簇');
  }
  function costs(){
    const a=r.steps.map(s=>s.cost), max=Math.max(...a)||1;
    const x=i=>95+690*i/(a.length-1), y=v=>398-325*v/max;
    for(let i=0;i<=5;i++){const v=max*i/5;body+=line(86,y(v),797,y(v))+text(78,y(v)+5,fmt(v),'end',12);}
    a.forEach((v,i)=>{
      const c=i<=t?blue:'#abbbce';
      if(i)body+=line(x(i-1),y(a[i-1]),x(i),y(v),c,2.6);
      body+=dot(x(i),y(v),i===t?'#e47731':c,i===t?7:4,`步骤 ${i+1}: ${fmt(v)}`);
      if(i%Math.ceil(a.length/22)===0)body+=text(x(i),422,i+1);
    });
    body+=text(30,28,'训练空间 SSE（启用加权时为加权值）','start')+text(420,449,'回放步骤');
  }
  function silhouette(){
    const x=v=>440+340*v;
    for(const v of [-1,-.5,0,.5,1])body+=line(x(v),45,x(v),405)+text(x(v),427,v);
    const gap=Math.min(4,80/groups.length), h=(353-gap*groups.length)/lab.length;let y=45;
    for(const id of groups){
      const list=members(id).map(i=>r.silhouette[i]).sort((a,b)=>b-a);
      body+=text(80,y+list.length*h/2+5,label(id),'end',13);
      for(const s of list){body+=rect(Math.min(x(0),x(s)),y,Math.abs(s*340),h+.4,color(id));y+=h;}
      y+=gap;
    }
    body+=line(x(r.metrics.sil),37,x(r.metrics.sil),407,ink,1.5)+text(40,24,`最终轮廓系数 · 均值 ${fmt(r.metrics.sil)} · 已排除噪声`,'start');
  }
  function scatter(){
    const density=view==='density', graph=view==='graph', embed=view==='embed', three=view==='three';
    const spectral=r.embedding;
    let points=r.xy,axes=r.variance.length?r.variance.slice(0,2).map((v,i)=>`PC${i+1} · ${(v*100).toFixed(1)}%`):r.names;
    if(three){
      points=r.xyz.map(([x,y,z])=>[x*Math.cos(angle)-y*Math.sin(angle),z*.86+.5*(x*Math.sin(angle)+y*Math.cos(angle))]);
      axes=['PC1 / PC2 旋转投影','含 PC3'];
    }
    if(embed){
      // 特征向量按特征值升序返回，最后一个通常为平凡向量。
      points=spectral.map(v=>[v[0],v[1]]);axes=['谱坐标 1','谱坐标 2'];
    }
    if(density)body+=text(35,24,'局部密度 = 1 / 第 k 近邻距离 · 颜色越深，密度越高','start');
    else if(graph)body+=text(35,24,`近邻图 · ${r.edges.length} 条边 · 深色边连接更强`,'start');
    else legend();
    const a=points.map(p=>p[0]),b=points.map(p=>p[1]);
    const range=v=>Math.max(...v)-Math.min(...v),mid=v=>(Math.max(...v)+Math.min(...v))/2;
    const cx=mid(a),cy=mid(b),scale=Math.min(672/(range(a)||1),312/(range(b)||1));
    const xy=([u,v])=>[445+(u-cx)*scale,229-(v-cy)*scale];
    for(let j=-2;j<=2;j++){
      const x=445+j*177,y=229-j*85;
      body+=line(x,59,x,399)+text(x,422,fmt(cx+177*j/scale),'middle',12)+line(91,y,799,y)+text(79,y+4,fmt(cy+85*j/scale),'end',12);
    }
    body+=text(445,450,axes[0])+`<g transform="translate(20 229) rotate(-90)">${text(0,0,axes[1])}</g>`;
    if(graph)for(const [i,j,w] of r.edges)body+=line(...xy(points[i]),...xy(points[j]),`rgba(28,92,172,${(.07+.65*w).toFixed(2)})`,1.15);
    const high=density?Math.max(...r.density):0;
    points.forEach((p,i)=>{
      const c=density?`hsl(215,78%,${84-55*r.density[i]/high}%)`:graph?blue:color(lab[i]);
      const [x,y]=xy(p);
      if(lab[i]===-1&&!density)body+=line(x-3,y-3,x+3,y+3,quiet,1.6)+line(x-3,y+3,x+3,y-3,quiet,1.6);
      else body+=dot(x,y,c,graph?2.6:4.5,`#${i+1} · ${density?fmt(r.density[i]):label(lab[i])} · (${fmt(p[0])}, ${fmt(p[1])})`);
    });
    if(view==='scatter'){
      for(const path of f.paths){
        const coords=path.map(xy);
        body+=`<polyline points="${coords.map(pair=>pair.join(',')).join(' ')}" fill="none" stroke="${ink}" stroke-dasharray="4 3" stroke-width="1.8"/>`;
        body+=dot(...coords[0],ink,4,'初始中心');
      }
      f.centers.forEach((p,j)=>{
        const [x,y]=xy(p);
        body+=dot(x,y,ink,8,'质心 '+label(j))+line(x-4,y,x+4,y,'white',2)+line(x,y-4,x,y+4,'white',2);
      });
    }
  }
  if(view==='tree'||view==='heat')tree(view==='heat');
  else if(view==='radar')radar();else if(view==='sse')costs();else if(view==='silhouette')silhouette();else scatter();
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 460" font-family="Microsoft YaHei, Segoe UI, sans-serif">${rect(0,0,840,460,'#fff')}${body}</svg>`;
};
