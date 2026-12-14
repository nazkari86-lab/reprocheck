(() => {
"use strict";
const el = id => document.getElementById("hc"+id);
const data = JSON.parse(atob(el("Data").textContent));
const pairs = [[0,1],[0,2],[0,3],[1,2],[1,3],[2,3]];
const show = n => n.toLocaleString("ru-RU");
const check = flag => { if (!flag) throw new Error("Несовпадение при проверке"); };
const text = (tag,s) => { const e = document.createElement(tag); e.textContent=s; return e; };
const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
const sign = x => x < 0n ? -1 : x > 0n ? 1 : 0;
const columns = i => [...i.toString(2).padStart(4,"0")].map(Number);
const equal = x => pairs.map(([a,b]) => +(x[a]===x[b])).join("");
function compute(name) {
  const [counts,cert] = data.panels[name];
  const types = [], records=[], totals=counts.map(x=>x[0]+x[1]);
  for (let j=1;j<8;j++) if (totals[j]) {
    const bits=columns(j), c=totals[j], votes=1+bits.reduce((a,b)=>a+b);
    const terms=[];
    let n=1n;
    for (let t=0;t<=c;t++) {
      terms.push([t,n,n * BigInt(votes)**BigInt(t) * BigInt(6-votes)**BigInt(c-t)]);
      n=n*BigInt(c-t)/BigInt(t+1);
    }
    types.push({bits,c,terms,prior:Math.sign(votes-3),actual:counts[j][1]});
  }
  const status = ts => equal([0,1,2,3].map(j => types.reduce((s,x,i)=>s+(x.bits[j]?ts[i]:x.c-ts[i]),0)));
  const truth=status(types.map(x=>x.actual));
  check(cert.actual===truth);
  function walk(ts,n,w) {
    if (ts.length===types.length) {
      records.push({ts,n,w,answer:status(ts)});
      return;
    }
    for (const [t,q,r] of types[ts.length].terms) walk([...ts,t],n*q,w*r);
  }
  walk([],2n**BigInt(totals[0]),1n);
  const patterns = pairs.map((_,i)=>records.map(x=>x.answer[i]).join(""));
  const variable = pairs.map((_,i)=>i).filter(i=>patterns[i].includes("1") && patterns[i].includes("0"));
  const subsets=variable.reduce((a,j)=>a.concat(a.map(x=>x.concat(j))),[[]]);
  subsets.sort((a,b)=>b.length-a.length || a.join("").localeCompare(b.join(""),"en"));
  const found=[];
  for(const qs of subsets) {
    const groups=new Map();
    for (const rec of records) {
      const answer=qs.map(j=>rec.answer[j]).join("");
      if(!groups.has(answer)) groups.set(answer,[]);
      groups.get(answer).push(rec);
    }
    const states=[];
    let upper=0;
    for (const [answer,items] of groups) {
      const size=items.reduce((s,x)=>s+x.n,0n), weight=items.reduce((s,x)=>s+x.w,0n);
      const diff=types.map((t,i)=>{
        const imbalance = key => items.reduce((s,x)=>s+BigInt(2*x.ts[i]-t.c)*x[key],0n);
        check(imbalance("n")===0n);
        const d=imbalance("w");
        check(d<BigInt(t.c)*weight && d>-BigInt(t.c)*weight);
        return sign(d)-t.prior;
      });
      let risk=0;
      for (const x of items) {
        const score=diff.reduce((s,d,i)=>{
          const t=x.ts[i],c=types[i].c;
          return s + [c-2*t,c-t,0,t,2*t-c][d+2];
        },0);
        risk=Math.max(risk,score);
      }
      upper=Math.max(upper,risk);
      states.push([answer,Number(size),risk]);
    }
    states.sort((a,b)=>a[0]<b[0]?-1:1);
    for (let cap=0;cap<=1;cap++) if (upper<=cap && !found[cap]) {
      check(same(cert[cap],[qs.map(i=>pairs[i]),states]));
      found[cap]={qs,states,upper,distinct:new Set(qs.map(i=>patterns[i])).size};
    }
    if (found[0]) break;
  }
  return {counts,truth,variable,found,n:totals.reduce((a,b)=>a+b)};
}
const names=Object.keys(data.panels).sort((a,b)=>a.localeCompare(b,"en",{numeric:true}));
const pick=el("Pick");
pick.replaceChildren(...names.map(n=>new Option(n.replace("/"," · "),n)));
pick.value="ElectricDevices/112";
let current,idx=0,archive=0;
const limit=()=>Number(document.querySelector('input[name="hcLimit"]:checked').value);
function render(reset) {
  const {found,truth,variable,n}=current;
  const {qs,states}=found[limit()];
  const observed=qs.map(i=>truth[i]).join("");
  archive=states.findIndex(s=>s[0]===observed);
  check(archive>=0);
  if(reset) idx=archive;
  const [vector,keys,risk]=states[idx];
  el("Status").textContent=idx===archive?"По ответам архива":"Возможный исход · симуляция";
  el("Next").disabled=states.length===1;
  el("Original").disabled=idx===archive;
  el("Scope").textContent="Заданий "+show(n)+" · Возможных исходов "+show(states.length);
  el("Badge").textContent="Известно заранее "+show(pairs.length-variable.length);
  el("Pairs").replaceChildren(...pairs.map(([a,b],i)=>{
    const j=qs.indexOf(i),known=!variable.includes(i);
    const li=text("li","");
    li.append(text("span",data.models[a]+" / "+data.models[b]));
    const tied=(known?truth[i]:vector[j])==="1";
    const shown=j>=0||known;
    const value=text("b",!shown?"Скрыто":known?"Известно":tied?"Ничья":"Разные");
    value.prepend(text("i",!shown?"?":tied?"=":"≠"));
    li.dataset.hc=known?"known":shown?"visible":"held";
    li.append(value);
    return li;
  }));
  el("Fraction").textContent=variable.length?qs.length+" из "+variable.length:"—";
  el("Summary").textContent=variable.length?"Столько пар с заранее неизвестным результатом можно проверить на равенство баллов.":"Все равенства и различия уже следуют из прогнозов.";
  el("Bound").textContent="Максимум по голосам моделей   +"+risk;
  el("Size").textContent="При равных шансах   +0. Совместимых ключей   "+show(keys)+".";
  el("Hint").textContent="«Разные» означает, что баллы различаются, но кто впереди, неизвестно. Лимит действует на один тест и одну публикацию для двух описанных ниже способов угадывания. Повторная выдача или дополнительные сведения могут изменить результат.";
  el("Fraction").dataset.state="ok";
}
function change(){current=compute(pick.value);render(true);}
pick.onchange=change;
document.querySelectorAll('input[name="hcLimit"]').forEach(e=>e.onchange=()=>render(true));
el("Original").onclick=()=>render(true);
el("Next").onclick=()=>{idx=(idx+1)%current.found[limit()].states.length;render(false);};
el("Download").onclick=()=>{
  const rows=current.counts.flatMap((v,i)=>Array(v[0]+v[1]).fill(columns(i).join("")));
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([JSON.stringify({models:data.models,rows})],{type:"application/json"}));
  link.download="public-panel.json";
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1500);
};
el("Run").onclick=async()=>{
  const out=el("Replay");el("Run").disabled=true;out.dataset.state="working";
  try {
    let total=0,opps=0;
    const sums=[[0,0,0,0],[0,0,0,0]];
    for(let j=0;j<names.length;j++){
      if(j%60===0){out.textContent=show(j)+" / 940";await new Promise(r=>setTimeout(r,0));}
      const v=compute(names[j]);total+=v.n;opps+=v.variable.length;
      v.found.forEach(({qs,distinct},c)=>{
        sums[c][0]+=qs.length;sums[c][1]+=distinct;sums[c][2]+=Number(qs.length>0);
        sums[c][3]+=qs.reduce((a,i)=>a+Number(v.truth[i]),0);
      });
    }
    check(total===29782&&opps===1390&&same(sums,[[199,183,167,70],[745,599,427,246]]));
    out.textContent="Проверено 940 тестов. При нулевом лимите доступны 199 пар, при единичном — 745.";
    out.dataset.state="ok";
  }catch(e){out.dataset.state="error";out.textContent=e.message;throw e;}
  finally{el("Run").disabled=false;}
};
for(const [label,value] of data.chart) {
  const row=text("div",""),bar=text("i","");
  bar.style.width=value*2+"%";
  row.append(text("span",label),bar,text("b",value.toFixed(2).replace(".",",")+" %"));
  el("Chart").append(row);
}
change();
})();
