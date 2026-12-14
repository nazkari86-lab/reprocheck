(() => {
"use strict";
const $=id=>document.getElementById("sp"+id);
const text=(el,t)=>{el.textContent=t;return el};
const tag=(parent,name,cls,t="")=>{
  const el=document.createElement(name);el.className=cls;text(el,t);parent.append(el);return el;
};
const src=JSON.parse(atob($("Data").textContent));
const methods=["full","local","fixed","tree","pool"];
const titles=["Весь рейтинг","Локальная проверка","Фиксированная длина","Все продолжения","Объединение ветвей"];
const bits=i=>i.toString(2).padStart(4,"0");
const fmt=n=>n.toLocaleString("ru-RU");
const order=h=>h.map(x=>h.filter(y=>y>x).length).join("");
const cut=(o,k)=>[...o].map(ch=>Math.min(+ch,k)).join("");
const utility=(o,k)=>{const n=[...o].filter(v=>+v>=k).length;return 6-n*(n-1)/2};
const empty=()=>({n:0,w:0n,z:0,y:0});
function add(a,b){a.n+=b.n;a.w+=b.w;a.z|=b.z;a.y|=b.y;return a}
const choose=(n,i)=>{let v=1;for(let j=1;j<=i;j++)v=v*(n-j+1)/j;return v};
function compute(counts){
  const cols=[],rows=[],truth=[],events=new Map(),h=[0,0,0,0];
  let all=0;
  for(let i=1;i<8;i++){
    const [a,b]=counts[i],n=a+b;if(!n)continue;
    const x=[...bits(i)].map(Number);
    all|=1<<i;
    const q=1+x.reduce((s,v)=>s+v,0);
    const factors=Array.from({length:n+1},(_,j)=>[choose(n,j),BigInt(choose(n,j))*BigInt(q)**BigInt(j)*BigInt(6-q)**BigInt(n-j)]);
    cols.push({n,i,x,factors});
    for(let j=0;j<n;j++){rows.push(i);truth.push(+(j>=a))}
  }
  function enumerate(t,n,w,z,y){
    if(t===cols.length){
      const o=order(h);
      if(!events.has(o))events.set(o,empty());
      add(events.get(o),{n,w,z,y});return;
    }
    const c=cols[t];
    for(let j=0;j<=c.n;j++){
      const [num,weight]=c.factors[j],delta=2*j-c.n;
      for(let b=1;b<=3;b++)h[b]+=c.x[b]*delta;
      enumerate(t+1,n*num,w*weight,j<c.n?z|(1<<c.i):z,j>0?y|(1<<c.i):y);
      for(let b=1;b<=3;b++)h[b]-=c.x[b]*delta;
    }
  }
  enumerate(0,1,1n,0,0);
  const pass=x=>x.z===all&&x.y===all;
  const orders=[...events.keys()].sort();
  const levels=[0,1,2,3].map(k=>{
    const m=new Map();
    for(const o of orders){
      const id=cut(o,k);
      if(!m.has(id))m.set(id,{...empty(),id,k,children:new Set(),stop:new Set()});
      const node=m.get(id);add(node,events.get(o));if(k<3)node.children.add(cut(o,k+1));
    }
    return m;
  });
  const root=levels[0].get("0000");
  if(root.n!==2**rows.length||root.w!==6n**BigInt(rows.length))throw Error("Нарушен подсчёт вариантов");
  function optimize(node){
    const u=BigInt(utility(node.id,node.k));
    if(node.k===3)return u*node.w;
    const stop=empty(),costs=[];
    for(const id of [...node.children].sort()){
      const c=levels[node.k+1].get(id);
      if(!pass(c)){node.stop.add(id);add(stop,c)}
      else costs.push([id,optimize(c)-u*c.w]);
    }
    if(node.stop.size&&!pass(stop)){
      const best=costs.reduce((best,v)=>v[1]<best[1]?v:best);
      node.stop.add(best[0]);
    }
    return costs.reduce((s,[id,price])=>node.stop.has(id)?s:s+price,u*node.w);
  }
  optimize(root);
  const fixed=[3,2,1,0].find(k=>[...levels[k].values()].every(pass));
  const results={};
  for(const method of methods){
    const route=new Map(),groups=new Map();
    for(const o of orders){
      let k=3;
      if(method==="fixed")k=fixed;
      if(method==="local")while(!pass(levels[k].get(cut(o,k))))k--;
      if(method==="tree"||method==="pool"){
        k=0;
        while(k<3){
          const node=levels[k].get(cut(o,k));
          if(method==="pool"?node.stop.has(cut(o,k+1)):node.stop.size>0)break;
          k++;
        }
      }
      const id=cut(o,k),key=k+":"+id;
      if(!groups.has(key))groups.set(key,{...empty(),id,k,shown:utility(o,k),alone:levels[k].get(id).n});
      const g=groups.get(key);add(g,events.get(o));route.set(o,g);
    }
    for(const g of groups.values()){
      g.values=rows.map(i=>(g.y&(1<<i))?(g.z&(1<<i))?"?":"1":"0");
      g.known=g.values.filter(x=>x!=="?").length;
      if(["tree","pool","fixed"].includes(method)&&g.known)throw Error("Обнаружено раскрытие");
    }
    results[method]=route;
  }
  const lookup=labels=>{
    const score=[0,0,0,0];
    rows.forEach((i,j)=>[...bits(i)].forEach((b,k)=>score[k]+=+(+b===labels[j])));
    const o=order(score);
    return Object.fromEntries(methods.map(m=>[m,results[m].get(o)]));
  };
  return {lookup,rows,truth,inert:counts[0][0]+counts[0][1],orders:orders.length};
}
function nameOf(s){if(s==="toy")return "Учебный тест · 8 заданий";
 const [task,id]=s.split("/");return task+" · группа "+(+id+1)}
function ranking(g,names){
  if(!g.k)return "Места скрыты";
  const groups=[];
  for(let i=0;i<g.k;i++){
    const tied=names.filter((s,j)=>+g.id[j]===i);
    if(tied.length)groups.push(tied.join(" = "));
  }
  return groups.join("  ›  ")||"Места скрыты";
}
const word=(n,a,b,c)=>n%100>=11&&n%100<=14?c:n%10===1?a:n%10>=2&&n%10<=4?b:c;
function displaySide(group,j){
  const target=tag($("Compare"),"div","spSide");
  target.style.setProperty("--tone",j?"#10563f":"#98351e");
  target.style.setProperty("--tint",j?"#e1eee3":"#f8e5d8");
  tag(target,"div","spMethod",j?"С объединением ветвей":"Локальная проверка");
  tag(target,"div","spOrder",ranking(group,current==="toy"?["A","B","C","D"]:src.models));
  tag(target,"div","spDesc","Сравнения моделей — "+group.shown+" из 6");
  const row=tag(target,"div","spCount");
  tag(row,"b","",group.known);
  tag(row,"span","",word(group.known,"однозначный ответ","однозначных ответа","однозначных ответов"));
  const grid=tag(target,"div","spCells");
  grid.setAttribute("aria-label","Значения по заданиям, где прогнозы различаются");
  for(const [idx,value] of group.values.entries()){
    const cell=tag(grid,"i",value==="?"?"":"spKnown",value);
    cell.setAttribute("aria-label","Задание "+(idx+1)+", "+(value==="?"?"оба варианта":value));
  }
  tag(target,"div","spDesc","Наборов для спорных заданий — "+fmt(group.n)+" из "+fmt(group.alone));
}
const example=$("Example");
example.replaceChildren();
const affected=src.affected;
for(const [title,ids] of [["Быстрый разбор",["FordB/13","toy"]],["Остальные случаи раскрытия",affected.filter(v=>v!=="FordB/13")],["Остальные тесты",Object.keys(src.hist).filter(v=>!affected.includes(v))]]){
  const group=document.createElement("optgroup");group.label=title;
  ids.forEach(id=>group.append(new Option(id!=="toy"&&id.split("/")[0].length>11?"№ "+(+id.split("/")[1]+1)+" · "+id.split("/")[0]:nameOf(id),id)));
  example.append(group);
}
let current,calc,labels,focus;
function rowView(state){
  $("Rows").replaceChildren();
  $("Flip").disabled=!labels.length;
  if(!labels.length){text($("Selected"),"Все модели согласны по всем заданиям.");return}
  labels.forEach((v,i)=>{
    const b=tag($("Rows"),"button","",String(i+1));b.type="button";
    b.setAttribute("aria-label","Выбрать задание "+(i+1)); b.setAttribute("aria-pressed",String(focus===i));
    b.onclick=()=>{focus=i;rowView(state);$("Rows").children[i].focus({preventScroll:true})};
  });
  const read=v=>v==="?"?"0 или 1":v;
  text($("Selected"),"Задание "+(focus+1)+". Прогнозы моделей по порядку — "+[...bits(calc.rows[focus])].join(" · ")+". Ответ в опыте — "+labels[focus]+". При локальной проверке остаётся "+read(state.local.values[focus])+", с объединением — "+read(state.pool.values[focus])+".");
}
function render(){
  const state=calc.lookup(labels),a=state.local,b=state.pool;
  const changed=labels.join("")!==calc.truth.join("");
  $("Reset").disabled=!changed;
  text($("Meta"),(changed?"Изменённый пример":current==="toy"?"Учебный пример":"Архив HIVE-COTE 2.0 · "+nameOf(current))+" · "+(labels.length+calc.inert)+" "+word(labels.length+calc.inert,"задание","задания","заданий")+", расхождений — "+labels.length);
  $("Compare").replaceChildren();displaySide(a,0);displaySide(b,1);
  const same=a.k===b.k&&a.id===b.id;
  text($("Note"),same&&a.known?"Места совпали. Правило остановки выдало "+a.known+" "+word(a.known,"ответ","ответа","ответов")+".":a.known?"Длина первого отчёта раскрывает часть ответов.":"В этом примере обе проверки сохранили неоднозначность.");
  let line=a.alone>a.n?"Сами места допускают "+fmt(a.alone)+" "+word(a.alone,"вариант","варианта","вариантов")+". При локальной проверке в "+fmt(a.alone-a.n)+" "+word(a.alone-a.n,"случае","случаях","случаях")+" длина отчёта была бы другой. ":"";
  line+="При объединении несколько возможных продолжений могут давать один короткий отчёт. «?» означает, что подходят оба ответа.";
  text($("Why"),line);
  text($("Factors"),"Учтены все "+fmt(2**labels.length)+" "+word(2**labels.length,"вариант","варианта","вариантов")+" для спорных заданий. Задания с одинаковыми прогнозами всех моделей ("+calc.inert+") не влияют на места. Плитки идут в порядке нормализованных прогнозов. "+(current==="toy"?"Модели — A, B, C, D.":"Модели — BOSS, ROCKET, STC, TSF."));
  rowView(state);
  $("Compare").dataset.state="ok";
}
function select(){
  current=example.value;calc=compute(current==="toy"?src.toy:src.hist[current]);
  labels=calc.truth.slice();
  const first=calc.lookup(labels).local.values.findIndex(v=>v!=="?");
  focus=Math.max(0,first);render();
}
example.onchange=select;
$("Next").onclick=()=>{example.value=affected[(affected.indexOf(current)+1)%affected.length];select()};
$("Flip").onclick=()=>{labels[focus]^=1;render()};
$("Reset").onclick=select;
$("Save").onclick=()=>{
  const payload={models:current==="toy"?["A","B","C","D"]:src.models,rows:[...Array(calc.inert).fill("0000"),...calc.rows.map(bits)]};
  const a=document.createElement("a");
  a.download="public-panel.json";
  a.href=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)+"\n"],{type:"application/json"}));
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
function bars(data,target="Bars"){
  $(target).replaceChildren();
  methods.forEach((method,i)=>{
    const [cov,num]=data[method];
    const line=tag($(target),"div","spBar");
    tag(line,"span","",titles[i]);
    const bar=tag(tag(line,"i",""),"em","");
    bar.style.width=cov+"%";if(num)bar.style.background="#a63a21";
    tag(line,"b","",cov.toFixed(2).replace(".",",")+" %");
    tag(line,"span","",fmt(num)+" "+word(num,"точный ответ","точных ответа","точных ответов"));
  });
}
async function replay(second){
  const msg=$(second?"Again":"Replay"),expected=second?src.again:src.summary;
  const button=$(second?"RunMore":"Run");button.disabled=true;msg.dataset.state="running";
  try{
    const sums={},bads=Object.fromEntries(methods.map(m=>[m,0]));
    let count=0,orders=0,leaks=0;
    for(const [name,counts] of Object.entries(second?src.transfer:src.hist)){
      const c=compute(counts),report=c.lookup(c.truth);
      orders+=c.orders;leaks+=+(report.local.known>0);
      const task=name.split("/")[0];
      if(!sums[task])sums[task]={n:0,...Object.fromEntries(methods.map(m=>[m,0]))};
      sums[task].n++;
      for (const p of methods){sums[task][p]+=report[p].shown;bads[p]+=report[p].known}
      if(++count%50===0){text(msg,"Проверено "+count);await new Promise(r=>setTimeout(r,0))}
    }
    const tasks=Object.values(sums),stats={};
    for(const m of methods){
      const cov=100*tasks.reduce((s,r)=>s+r[m]/(6*r.n),0)/tasks.length;
      stats[m]=[cov,bads[m]];
      if(Math.abs(cov-expected[m][0])>1e-8||bads[m]!==expected[m][1])throw Error("Ошибка сверки");
    }
    if(second?(count!==480||orders!==4308||leaks!==5||tasks.length!==12||tasks.filter(x=>x.pool>x.fixed).length!==6):(count!==883||orders!==13331||leaks!==21||tasks.length!==38))throw Error("Ошибка числа групп");
    bars(stats,second?"OtherBars":"Bars");
    text(msg,"Совпали все 5 итогов. Проверено "+fmt(orders)+" возможных порядков. Тестов с раскрытием при локальной проверке — "+leaks+".");
    msg.dataset.state="ok";
  }catch(err){text(msg,err.message);msg.dataset.state="error"}finally{button.disabled=false}
};
$("Run").onclick=()=>replay(false);
$("RunMore").onclick=()=>replay(true);
bars(src.again,"OtherBars");
bars(src.summary);select();
})();
