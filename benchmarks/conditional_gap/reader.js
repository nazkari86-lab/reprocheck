(() => {
"use strict";
const el=id=>document.getElementById("gp"+id);
const data=JSON.parse(atob(el("Data").textContent));
const rows=data.panels, pick=el("Pick"), start="3913/6/0";
const check=c=>{if(!c) throw new Error("Несовпадение с контрольным расчётом");};
const text=(tag,s)=>{const node=document.createElement(tag);node.textContent=s;return node;};
const known=()=>Number(document.querySelector('input[name="gpKnown"]:checked').value);
const label=id=>{
  const [t,f,j]=id.split("/");
  return data.tasks[t]+" · "+f+" · "+j;
};
const ids=Object.keys(rows).sort((a,b)=>label(a).localeCompare(label(b),"en",{numeric:true}));
pick.replaceChildren(...ids.map(k=>new Option(label(k),k)));
const ratio=s=>{
  if(s==="infinite")return "∞";
  const [a,b=1]=s.split("/").map(Number);
  return "×"+(a/b).toLocaleString("ru-RU",{maximumFractionDigits:3});
};
const choose=(n,k)=>{
  let z=1;
  for(let i=1;i<=k;i++) z=z*(n+1-i)/i;
  return z;
};
const memo=new Map();
function verify(d,s){
  const id=d+"/"+s;
  if(memo.has(id)) return memo.get(id);
  const levels=[];
  for(let g=2+d%2;g<=d;g+=2)levels.push(g);
  const L=1<<levels.length, mass=new Float64Array(L);
  const weights=levels.map(g=>2*choose(d,(d-g)/2));
  for(let i=1;i<L;i++)mass[i]=mass[i&(i-1)]+weights[31-Math.clz32(i&-i)];
  const cases=[];
  for(let k=0;k<=Math.min(s,d-1);k++){
    const n=d-k-1, total=3**n;
    check(Number.isSafeInteger(5*total));
    for(let h=0;h<=n;h++){
      const ways=Array(n+1).fill(0);
      for(let t=0;t<=h;t++) for(let v=0;v<=n-h;v++) ways[t+v]+=choose(h,t)*choose(n-h,v)*2**(t+n-h-v);
      for(let j=0;j<=k;j++){
        const cols=[0,1].map(bit=>{
          const hist=Array(d+1).fill(0);
          ways.forEach((x,t)=>{hist[Math.abs(d-2*(j+t+bit))]+=x;});
          return levels.map(g=>hist[g]);
        });
        cases.push([total,...cols]);
      }
    }
  }
  function risk(mask,early){
    let top=1n,base=1n;
    for(const [total,u,v] of cases){
      let x=0,y=0;
      for(let m=mask;m;m&=m-1){
        const bit=31-Math.clz32(m&-m);
        x+=u[bit];y+=v[bit];
      }
      const a=Math.max(x,y),b=Math.min(x,y);
      if(early){
        if(4*a>5*b||4*(total-b)>5*(total-a))return false;
      }else{
        for(const [p,q] of [[a,b],[total-b,total-a]]){
          const f=BigInt(p),g=BigInt(q);
          if(f*base>g*top){top=f;base=g;}
        }
      }
    }
    return early?true:[top,base];
  }
  const specs=data.rules[id];
  const maskOf=gaps=>levels.reduce((m,g,i)=>m+(gaps.includes(g)?1<<i:0),0);
  const preferred=(a,b)=>mass[a]>mass[b]||(mass[a]===mass[b]&&a<b);
  const optimal=maskOf(specs.optimal.gaps);
  for(let m=0;m<L;m++)if(preferred(m,optimal))check(!risk(m,true));
  let modular=0,parity=0;
  for(let q=2;q<=Math.max(d,2);q++){
    const weak=new Set();
    for(let t=0;t<=d;t++)if(Math.abs(2*t-d)<2)weak.add(t%q);
    const m=maskOf(levels.filter(g=>!weak.has(((d+g)/2)%q)));
    const feasible=risk(m,true)?m:0;
    if(q===2)parity=feasible;
    if(preferred(feasible,modular))modular=feasible;
  }
  for(const [name,m] of Object.entries({modular,optimal,parity,silent:0,direct:L-1})){
    const v=specs[name], [p,q]=risk(m,false);
    check(v.gaps.join()===levels.filter((_,i)=>m>>i&1).join() && v.fair_keys===mass[m]);
    check(v.admissible===(4n*p<=5n*q) && (name==="direct"||v.admissible));
    if(!q)check(v.worst_odds_factor==="infinite");
    else{
      const [x,y=1n]=v.worst_odds_factor.split("/").map(BigInt);
      check(p*y===q*x);
    }
  }
  memo.set(id,specs);
  return specs;
}
let current;
function show(gap){
  const [n,d,blocks,actual]=rows[pick.value];
  const v=verify(d,known()),ok=v.optimal.gaps.includes(gap);
  current=gap;
  el("Label").textContent=gap===actual?"Из архива":"Сценарий";
  el("Scope").textContent="Строк "+n+" · Разногласий "+d+(blocks>1?" · Часть выборки":" · Вся выборка");
  el("Reset").disabled=gap===actual;
  for(const b of el("Choices").children)b.setAttribute("aria-pressed",String(Number(b.value)===gap));
  el("Message").textContent=ok?"Сообщение судьи — разница не меньше двух баллов.":"Сообщение судьи — без подтверждения. Ничья из этого не следует.";
  el("Message").dataset.ok=Number(ok);
  el("Direct").textContent=ratio(v.direct.worst_odds_factor);
  el("Optimal").textContent=ratio(v.optimal.worst_odds_factor);
  el("Detail").textContent=!v.direct.admissible?
    "Если всегда сообщать, достигла ли разница двух баллов, читатель может узнать слишком много. "+(v.optimal.gaps.length?"Алгоритм заранее выбирает, при каких разрывах дать подтверждение.":"Здесь допустимо только воздержаться от ответа."):
    "Здесь по прогнозам уже ясно, что нужная разница невозможна. Сообщение не меняет шансы.";
  el("Message").dataset.state="ok";
  pinned();
}
function load(restore){
  const [,d,,actual]=rows[pick.value],v=verify(d,known());
  el("Choices").replaceChildren();
  for(let g=d%2;g<=d;g+=2){
    const b=text("button",String(g));
    b.type="button";b.value=g;
    const yes=v.optimal.gaps.includes(g);
    b.setAttribute("aria-label","Разрыв "+g+(yes?", подтверждение":", пропуск"));
    b.prepend(text("span",yes?"✓":"○"));
    b.dataset.ok=Number(yes);
    b.onclick=()=>show(g);
    el("Choices").append(b);
  }
  show(restore?actual:current);
}
pick.onchange=()=>load(true);
document.querySelectorAll('input[name="gpKnown"]').forEach(e=>e.onchange=()=>load(false));
el("Reset").onclick=()=>show(rows[pick.value][3]);
el("Next").onclick=()=>{pick.selectedIndex=(pick.selectedIndex+1)%ids.length;load(true);};
el("Toy").onclick=()=>{
  pick.value=start;
  document.querySelector('input[name="gpKnown"][value="1"]').checked=true;
  load(true);pick.focus();el("Title").scrollIntoView();
};
el("Run").onclick=async()=>{
  const out=el("Replay");el("Run").disabled=true;out.dataset.state="running";
  try{
    memo.clear();
    for(let d=0;d<=32;d++){
      out.textContent="Проверка "+d+" / 32";
      await new Promise(r=>setTimeout(r,0));
      for(let s=0;s<=2;s++)verify(d,s);
    }
    for(let s=0;s<=2;s++){
      const totals={direct:0,optimal:0,modular:0,parity:0};
      for(const [,d,,g] of Object.values(rows)){
        const v=verify(d,s);
        for(const m of Object.keys(totals))totals[m]+=Number(v[m].gaps.includes(g));
      }
      check(Object.keys(totals).every(k=>totals[k]===data.totals[s][k]));
    }
    out.textContent="Проверены 99 правил и 346 тестов. Все расчёты совпали.";out.dataset.state="ok";
  }catch(e){out.textContent=e.message;out.dataset.state="error";throw e;}
  finally{el("Run").disabled=false;}
};
for(const [name,title] of Object.entries({parity:"Чётность",modular:"Остатки",optimal:"ReproCheck",direct:"Без ограничения"})){
  const n=data.totals[1][name],node=text("div",""),bar=text("i","");
  bar.style.width=n/ids.length*100+"%";
  if(name==="direct")bar.style.background="#91654d";
  node.append(text("span",title),bar,text("b",n));
  el("Chart").append(node);
}
let prepared=null,receipt=null,generation=0;
function clear(){
  generation++;prepared=null;receipt=null;
  el("Private").hidden=true;
  el("Public").disabled=true;el("Receipt").disabled=true;
  el("Key").value="";el("Issued").textContent="";el("Plan").textContent="";
}
function save(name,source){
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([source],{type:"application/json"}));
  a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
const bits=x=>el(x).value.replace(/\s/g,"");
el("First").oninput=el("Second").oninput=clear;
el("Fill").onclick=()=>{
  clear();
  el("First").value="001011010101";
  el("Second").value="110100101101";
  el("Decide").focus();
};
el("Decide").onclick=async()=>{
  clear();
  const a=bits("First"),b=bits("Second"),version=generation;
  if(!/^[01]+$/.test(a)||!/^[01]+$/.test(b)||a.length!==b.length||a.length>20000){
    el("Plan").textContent="Введите две строки из 0 и 1 одинаковой длины от 1 до 20 000.";return;
  }
  const rows=Array.from(a,(x,i)=>x+b[i]);
  const d=rows.filter(x=>x[0]!==x[1]).length;
  if(d>32){el("Plan").textContent="В этом тесте больше 32 разногласий. Расчёт недоступен.";return;}
  const source=JSON.stringify({models:["A","B"],rows})+"\n";
  if(!window.crypto?.subtle){el("Plan").textContent="Для отпечатка файла нужен браузер с поддержкой Web Crypto.";return;}
  const bytes=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(source));
  if(version!==generation)return;
  const sha=Array.from(new Uint8Array(bytes),x=>x.toString(16).padStart(2,"0")).join("");
  const spec=verify(d,1).optimal;
  prepared={source,rows,sha,gaps:spec.gaps};
  el("Plan").textContent="Разногласий "+d+". Максимальное изменение шансов "+ratio(spec.worst_odds_factor)+". "+
    (spec.gaps.length?"Подтверждение при следующих разрывах — "+spec.gaps.join(", ")+".":"Для всех ключей сообщение остаётся без подтверждения.");
  el("Private").hidden=false;el("Public").disabled=false;
};
el("Public").onclick=()=>{if(prepared)save("panel.json",prepared.source);};
el("Issue").onclick=()=>{
  if(!prepared||receipt)return;
  const key=bits("Key");
  el("Key").value="";
  if(!/^[01]+$/.test(key)||key.length!==prepared.rows.length){
    el("Issued").textContent="Проверьте длину ключа. Нужны только 0 и 1 для всех позиций теста.";return;
  }
  const diff=prepared.rows.reduce((sum,x,i)=>sum+Number(x[0]===key[i])-Number(x[1]===key[i]),0);
  const certified=prepared.gaps.includes(Math.abs(diff));
  receipt=JSON.stringify({schema:"reprocheck.gap.v1",panel_sha256:prepared.sha,known:1,min_gap:2,odds_factor:"5/4",certified})+"\n";
  el("Issued").textContent=certified?"Разница не меньше двух баллов.":"Без подтверждения.";
  for(const id of ["Key","First","Second","Decide","Fill","Issue"])el(id).disabled=true;
  el("Receipt").disabled=false;
};
el("Receipt").onclick=()=>{if(receipt)save("report.json",receipt);};
// pinned-gap
pick.value=start;load(true);
})();
