(()=>{
"use strict";
const el=k=>document.getElementById("rcWgt"+k);
const data=JSON.parse(atob(el("Data").textContent));
const fmt=(x,d=0)=>x.toLocaleString("ru-RU",{minimumFractionDigits:d,maximumFractionDigits:d});
const make=(tag,text)=>{const x=document.createElement(tag);x.textContent=text;return x;};
const name=key=>{
  if(key==="toy")return "Учебный пример · A и B";
  const [judge,group]=key.split("/");
  if(judge==="v0.1")return "v0.1 · "+group;
  return "v2.0 · "+(group==="hard_prompt"?"сложные задания":"тексты")+" · "+judge;
};
for(const key of Object.keys(data))el("Select").add(new Option(name(key),key));
let r, toy, colors, names;
const pick=(arr,id)=>arr[Math.floor(id/2)][id%2?"after":"at"];
function score(m,w){
  let p=0,d=0;
  for(const c of r.panel.first[m]+r.second[m]){
    const z=(c==="4"||c==="0")?w:1;
    d+=z;p+=c==="2"?0.5:(c>="3"?z:0);
  }
  return 100*p/d;
}
function graph(w,tiers){
  const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
  const extra=names.length>r.panel.top;
  const h=toy?99:extra?163:140;
  svg.setAttribute("viewBox","0 0 430 "+h);
  const x=t=>31+(t-1)*194;
  const y=i=>18+i*(toy?55:25);
  const draw=(tag,props,text)=>{
    const a=document.createElementNS(svg.namespaceURI,tag);
    for(const [k,v] of Object.entries(props))a.setAttribute(k,v);
    if(text)a.textContent=text;
    svg.append(a);
  };
  for(let i=0;i<r.panel.top+(extra?1:0);i++){
    draw("text",{x:1,y:y(i)+5,fill:"#43544c","font-size":15},i===r.panel.top?"↓":String(i+1));
    draw("line",{x1:31,x2:419,y1:y(i),y2:y(i),stroke:"#b6baae"});
  }
  for(const m of names){
    const path=[];
    for(let j=0;j<r.events.length-1;j++){
      const i=r.events[j].after.flat().indexOf(m);
      const at=y(i<0?r.panel.top:i);
      path.push((j?"V"+at:"M31 "+at)+"H"+x(r.marks[j+1].x));
    }
    draw("path",{d:path.join(" "),fill:"none",stroke:colors[m],"stroke-width":3.5,"stroke-linejoin":"round"});
  }
  for(const {x:t} of r.marks.slice(1,-1))draw("line",{x1:x(t),x2:x(t),y1:2,y2:h-7,stroke:"#52685c","stroke-dasharray":"3 4"});
  draw("line",{x1:x(w),x2:x(w),y1:2,y2:h-6,stroke:"#142720","stroke-width":1.6});
  let i=0;
  for(const g of tiers){
    g.forEach((m,j)=>draw("circle",{cx:x(w)+(j-(g.length-1)/2)*8,cy:y(i),r:5.4,fill:colors[m],stroke:"#fff","stroke-width":1.6}));
    i+=g.length;
  }
  el("Plot").replaceChildren(svg);
}
function paint(mark=-1){
  const offset=Number(el("Range").value)-1000;
  const exact=mark>=0;
  const id=exact?2*mark:r.grid[offset];
  const w=exact?r.marks[mark].x:1+offset/1000;
  const tiers=pick(r.events,id);
  const status=pick(r.missing.events,exact?r.marks[mark].status:r.safety[offset]);
  if(exact)el("Range").value=String(Math.round(w*1000));
  const val=(exact&&Math.abs(w*1000-Math.round(w*1000))>1e-9?"≈ ":"")+fmt(w,exact&&w!==1&&w!==3?6:3);
  el("Value").textContent=val;
  el("Range").setAttribute("aria-valuetext",val);
  Array.from(el("Marks").children).forEach((b,i)=>b.setAttribute("aria-pressed",String(id===2*i)));
  el("Exact").textContent=id%2?"Выбран вес внутри интервала.":"Точный вес · "+r.events[id/2].weight;
  graph(w,tiers);
  el("Ranking").replaceChildren();
  let place=1;
  for(const group of tiers){
    for(const m of group){
      const row=make("div","");row.className="rcWgtRow";row.setAttribute("role","listitem");
      const number=make("strong",place+(group.length>1?"=":""));
      number.style.color=colors[m];
      const model=make("b",m);
      row.append(number,model,make("span",fmt(score(m,w),3)+" %"));
      el("Ranking").append(row);
    }
    place+=group.length;
  }
  let message=toy?(tiers[0].length>1?"При этом весе A и B делят первое место.":tiers[0][0]==="B"?"B побеждает только между 7/3 и 5/2. На обоих концах диапазона лидирует A.":"Побеждает A. Попробуйте вес 2,4."):
    (!status.winner?"При заполнении пропусков может измениться победитель.":!status.members?"Победитель устойчив, состав пятёрки может измениться.":!status.order?"Состав пятёрки устойчив. Пропуски могут изменить порядок мест.":r.missing.count?"При этом весе пропуски не меняют ни одного из первых пяти мест.":"В этих данных нет пропущенных оценок.");
  if(!toy&&tiers.some(g=>g.length>1))message="Равенство баллов. "+message;
  el("Status").classList.toggle("rcWgtWarn",!status.order);
  el("Status").textContent=message;
}
function load(key){
  el("Select").value=key;r=data[key];toy=key==="toy";
  names=Array.from(new Set(r.events.flatMap(e=>e.at.flat().concat((e.after||[]).flat()))));
  colors=Object.fromEntries(names.map((m,i)=>[m,["#165d47","#953e22","#4d559d","#86580a","#713f73","#245d7b","#825443"][i%7]]));
  el("Rank").textContent=toy?"Первое место":"Места при выбранном весе";
  el("About").textContent=toy?"Две вымышленные модели и шесть заданий. На концах диапазона лидер один и тот же.":"Моделей — "+r.names.length+". Общих заданий — "+r.panel.uids.length+". "+(key.startsWith("v0.1")?"Архив Arena-Hard v0.1.":"Ответ для сравнения — "+key.split("/")[2]+".");
  el("Prompt").textContent="Линии показывают места. "+(names.length>r.panel.top?"Стрелка означает выход за границу рейтинга. ":"")+(r.events.length>2?"Кнопки открывают точные границы, даже если число округлено.":"На всём промежутке порядок сохраняется.");
  el("Marks").replaceChildren();
  r.marks.forEach((a,i)=>{
    const b=make("button",toy?r.events[i].weight:fmt(a.x,a.x===1||a.x===3?0:4));
    b.type="button";b.title=r.events[i].weight;b.addEventListener("click",()=>paint(i));el("Marks").append(b);
  });
  el("Count").textContent=fmt(r.cost)+" из "+fmt(r.full);
  el("Saving").textContent=fmt(50*(1-r.cost/r.full),2)+" %";
  el("Absent").textContent=fmt(r.missing.count);
  el("Bars").replaceChildren();
  for(const [k,title] of [["winner","Победитель"],["members",toy?"Состав лидеров":"Состав пятёрки"],["order",toy?"Порядок лидеров":"Порядок мест"]]){
    const p=r.missing.stable_ppm[k]/10000;
    const bar=make("div","");bar.className="rcWgtTrack";
    const fill=make("i","");fill.style.width=p+"%";bar.append(fill);
    el("Bars").append(make("span",title+" · "+fmt(p,2)+" %"),bar);
  }
  const u=r.union;
  let s="Без сортировки по исходам первого тура нужно открыть "+fmt(r.neutral)+" оценок. В объединении проверок при весах 1 и 3 их "+fmt(u.count)+". ";
  s+=u.finished?"Для доказательства на всём промежутке этого достаточно.":"Эти данные допускают разные рейтинги внутри диапазона.";
  if(!u.finished&&r.repair)s+=" Чтобы устранить неопределённость, алгоритм добавляет "+r.repair.loss+". Если знать все ответы заранее, минимум составит "+r.repair.minimum+".";
  el("Cost").textContent=s;
  el("Range").value=toy?"2400":"1000";paint();
}
function download(filename,obj){
  const link=make("a","");
  link.href=URL.createObjectURL(new Blob([JSON.stringify(obj)+"\n"],{type:"application/json"}));
  link.download=filename+".json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}
el("Range").addEventListener("input",()=>paint());
el("Select").addEventListener("change",e=>load(e.target.value));
el("Example").addEventListener("click",()=>load(toy?"gpt-4.1/hard_prompt/o3-mini-2025-01-31":"toy"));
el("Select").addEventListener("change",()=>el("Example").textContent=toy?"Вернуться к архиву":"Пример со сменой победителя");
el("Example").addEventListener("click",()=>el("Example").textContent=toy?"Вернуться к архиву":"Пример со сменой победителя");
el("Panel").addEventListener("click",()=>download("panel",r.panel));
el("Reverse").addEventListener("click",()=>download("reverse",{panel_sha256:r.stamp,second:r.second}));
el("Report").addEventListener("click",()=>{
  const view=new DataView(Uint8Array.from(atob(r.trace),c=>c.charCodeAt(0)).buffer);
  const replies=[],n=r.panel.uids.length;
  for(let j=0;j<view.byteLength;j+=4){
    const cell=view.getUint32(j),m=r.names[Math.floor(cell/n)],i=cell%n;
    replies.push([m,r.panel.uids[i],r.second[m][i]]);
  }
  const session={schema:"reprocheck.weight.v1",panel_sha256:r.stamp,prior:null,replies,policy:"loss"};
  download("report",{session,domain:[1,3],previous_calls:0,total_calls:r.cost,reverse_calls:r.cost,finished:true,next:null,events:r.events,witness:null});
});
load("gpt-4.1/hard_prompt/o3-mini-2025-01-31");
})();
