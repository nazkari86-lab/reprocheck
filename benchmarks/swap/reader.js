(()=>{
"use strict";
const el=id=>document.getElementById("sw"+id);
const input=JSON.parse(atob(el("Data").textContent)), uids=input.uids, n=uids.length;
const judges={"gpt-4-1106-preview":"GPT-4 Turbo · 1106","claude-3-5-sonnet-20240620":"Claude 3.5 Sonnet","claude-3-opus-20240229":"Claude 3 Opus","gemini-1.5-pro-api-0514":"Gemini 1.5 Pro · папка 0514","llama-3-70b-instruct":"Llama 3 70B"};
const rules={
 sided:"В первой пятёрке начинаем с уверенных побед. У остальных начинаем с уверенных поражений. Берём исходы из первого тура.",
 neutral:"Не используем первый вердикт для сортировки вопросов внутри одной модели. Порядок задаёт хеш номера задания.",
 loss:"У всех моделей начинаем с самых сильных поражений в первом туре.",
 peers:"При одинаковой силе поражения сначала открываем задания, на которых и другие модели получили мало баллов. Этот вариант появился после первого опыта."
};
const fmt=x=>new Intl.NumberFormat("ru-RU").format(x);
const pct=x=>x.toFixed(1).replace(".",",")+"%";
const labels=["уверенное поражение","поражение","ничья","победа","уверенная победа"];
function node(t,s){const x=document.createElement(t);x.textContent=s;return x}
let source,stats,rows,cells,path,rank0,policy,step=el("Step");
const compare=(a,b)=>a<b?-1:a>b?1:0;
const rank=list=>{const order=[...rows].sort((a,b)=>compare(list[b],list[a])||compare(a,b)),r=[];
 for(const m of order){
   const t=r[r.length-1];
   if(t&&list[m]===list[t[0]])t.push(m);
   else if(order.indexOf(m)<5)r.push([m]);else break;
 }
 return r;
};
function positions(order){
 const p={};let i=1;
 for(const g of order){for(const m of g)p[m]=i;i+=g.length}return p
}
function update(){
 const count=Number(step.value);
 const state=cells.map(x=>x.slice());
 for(let j=0;j<count;j++){
   const id=path[j], r=Math.floor(id/n), code=source.second[rows[r]][id%n];
   state[r][0]+=[0,0,1,2,6][code];state[r][1]+=[6,2,2,2,6][code];state[r][2]--;
 }
 const lo={},hi={};
 for(const [r,m] of rows.entries()){
    const [p,d,t]=state[r];lo[m]=p/(d+6*t);hi[m]=(p+6*t)/(d+6*t)
 }
 const a=rank(lo),base=JSON.stringify(a);
 let alt=null,other="";
 for(const m of rows)if(hi[m]!==lo[m]){
    const test=rank({...lo,[m]:hi[m]});
    if(JSON.stringify(test)!==base){alt=test;other=m;break}
 }
 if((!alt)!==(count===path.length)||(!alt&&base!==JSON.stringify(stats.tiers)))throw Error("State does not agree with trace");
 el("Total").textContent=fmt(count)+" из "+fmt(stats.costs.full);
 step.setAttribute("aria-valuetext",fmt(count)+" оценок");
 el("Saving").textContent=alt?"До доказательства ещё "+fmt(path.length-count)+".":"Пропущено "+fmt(stats.costs.full-count)+" повторов ("+pct(100*(1-count/stats.costs.full))+").";
 el("Back").disabled=count===0;el("Finish").disabled=count===path.length;
 el("Status").classList.toggle("swWait",!!alt);
 el("Status").textContent=alt?"Порядок ещё может измениться. Сравните два допустимых порядка.":"Порядок доказан. Даже самые неблагоприятные скрытые оценки уже ничего не изменят.";
 el("ListTitle").textContent=alt?"Два допустимых порядка":"Первая пятёрка";
 const dest=el("Rows");dest.replaceChildren();
 const x=positions(a),y=alt?positions(alt):rank0;
 const chosen=Array.from(new Set([...a.flat(),...(alt?alt.flat():[])]));
 for(const m of chosen){
   const r=node("div","");r.setAttribute("role","listitem");r.className="swPair";
   const name=node("b",m),side=node("span",alt?(x[m]||"—")+" / "+(y[m]||"—"):y[m]===x[m]?"без смены":(y[m]||"вне")+" → "+x[m]);
   if(x[m]!==y[m])side.className="swMark";
   r.append(node("span",alt?"·":String(x[m])),name,side);dest.append(r)
 }
 el("Hint").textContent=alt?"Первое число — место при уверенных поражениях всех моделей в закрытых ячейках. Во втором варианте только "+other+" получает во всех своих скрытых ячейках уверенную победу. Прочерк означает место за пределами пятёрки.":"Стрелка показывает переход от первого тура к полному подсчёту. Все ничьи на границе сохраняются. Пропуск засчитан за половину балла.";
}
function risk(toggle){
 const flag=source.ambiguity,e=flag.example;
 el("Risk").textContent="Пропусков в обеих очередностях — "+fmt(stats.missing)+". Если дать каждому пропуску любую из пяти оценок, "+(flag.membership_fixed?"состав пятёрки сохранится":"может измениться даже состав пятёрки")+(flag.membership_fixed?(flag.order_fixed?" вместе с порядком мест.":", но порядок мест меняется.") : ".")+(el("Judge").value.startsWith("gemini")?" В образце этой папки судья подписан как gemini-1.5-pro-api-preview.":"");
 el("Alt").hidden=!e;el("Alt").setAttribute("aria-pressed",String(!!toggle));
 el("Alt").textContent=toggle?"Вернуть половину балла":"Изменить одну оценку";
 const changed=toggle&&e;
 const shown=changed?e.order:stats.tiers;
 el("Change").textContent=(changed?"Для "+e.model+" один пропуск заменён на "+labels[e.code]+". ":"По полному архиву. ")+shown.map(g=>g.join(" = ")).join("  ›  ")+". Это отдельная проверка после открытия всех оценок.";
}
function select(){
 source=input.judges[el("Judge").value];policy=el("Policy").value;
 rows=source.names;stats=source.results;rank0=positions(stats.first);
 const raw=atob(source.traces[policy]);path=[];
 for(let i=0;i<raw.length;i+=2)path.push(raw.charCodeAt(i)*256+raw.charCodeAt(i+1));
 cells=rows.map(m=>{let p=0,d=0;for(const c of source.first[m]){p+=[0,0,1,2,6][c];d+=[6,2,2,2,6][c]}return[p,d,n]});
 step.max=path.length;step.value=path.length;
 el("Sample").textContent="Моделей — "+rows.length+" · Заданий — "+n;
 const bars=el("Bars");bars.replaceChildren();
 for(const [key,name] of [["full","Открыть всё"],["neutral","Без подсказки"],["loss","Сначала поражения"],["sided","По месту"],["peers","С учётом других моделей"]]){
    const val=stats.costs[key],r=node("div","");r.className="swCompare";
    r.append(node(key===policy?"b":"span",name),node("b",fmt(val)));
    const rail=node("div",""),fill=node("div","");rail.className="swTrack";fill.style.width=100*val/stats.costs.full+"%";if(key===policy)fill.className="swSelected";
    rail.append(fill);bars.append(r,rail)
 }
 el("Rules").textContent=rules[policy]+" Во всех четырёх очередях проверка останавливается, когда ни одна возможная оценка не изменит порядок. С учётом первого тура текущая очередь сокращает общее число оценок на "+pct(50*(1-path.length/stats.costs.full))+".";
 el("Optimal").textContent="Если заранее знать весь второй тур, можно предъявить кратчайшее доказательство из "+fmt(stats.costs.hindsight)+" повторных оценок. Из ответов, открытых методом «По месту», достаточно предъявить "+fmt(stats.costs.disclosed)+".";
 risk(false);update();
}
function save(name,obj){
 const href=URL.createObjectURL(new Blob([JSON.stringify(obj)+"\n"],{type:"application/json"}));
 const a=document.createElement("a");a.download=name+".json";a.href=href;a.click();setTimeout(()=>URL.revokeObjectURL(href),3000);
}
for(const [id,title] of Object.entries(judges))if(input.judges[id])el("Judge").add(new Option(title,id));
el("Judge").onchange=select;el("Policy").onchange=select;step.oninput=update;
el("Back").onclick=()=>{step.stepDown();update()};
el("Finish").onclick=()=>{step.value=step.max;update()};
el("Alt").onclick=()=>risk(el("Alt").getAttribute("aria-pressed")!=="true");
el("First").onclick=()=>save("panel",{first:source.first,uids,weight:3,top:5});
el("All").onclick=()=>save("reverse",{second:source.second,panel_sha256:stats.panel_sha256});
el("Log").onclick=()=>save("session",{schema:"reprocheck.swap.v1",panel_sha256:stats.panel_sha256,policy,replies:path.slice(0,Number(step.value)).map(x=>{const m=rows[Math.floor(x/n)],i=x%n;return[m,uids[i],source.second[m][i]]})});
select();
})();
