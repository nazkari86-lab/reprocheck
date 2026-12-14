"use strict";
(() => {
  const el = id => document.getElementById("dr"+id);
  const put = (id,text) => { el(id).textContent = text; };
  const decode = b64 => Uint8Array.from(atob(b64), c=>c.charCodeAt(0));
  const data = JSON.parse(new TextDecoder().decode(decode(el("Payload").textContent)));
  const names = ["A","B","AB"];
  const pct = (a,b) => {
    const value=Number(a)/Number(b)*100;
    return value.toLocaleString("ru-RU",value>0 && value<0.1?{maximumSignificantDigits:3}:{maximumFractionDigits:2})+" %";
  };
  const cards = [...document.querySelectorAll("#drPick button")];
  let mode="A",full=true,swapped=false,mod;
  const status=(value,msg)=>{el("Status").dataset.state=value;put("Status",msg);};
  const require=ok=>{if(!ok) throw Error("invalid ranking data");};
  function info(){
    const key=el("Data").value,t=key==="toy",row=data[key],f=row.files;
    const panels=["A","B"].map(s=>JSON.parse(f[s+".json"]));
    const a=panels[0], k=t||!full?1:a.models.length;
    const pair=["A","B"].map((s,i)=> {
      const use=swapped&&i===1;
      return {panel:f[s+".json"],top:k,anchor:f[use?"other.anchor":s+".anchor"],
        report:f[use?"other.proof":s+"-"+k+".proof"],pin:use?f["other.pin"].trim():JSON.parse(f["pins.json"])[s]};
    });
    const view={classes:3,models:a.models,rows:a.rows};
    for(const [i,s] of ["A","B"].entries()){
      view[s]={fixed:panels[i].fixed,top:k,order:JSON.parse(pair[i].report).groups};
    }
    return {t,key,row,view,pair,counts:row.counts[k].map(BigInt)};
  }
  function compatible(x,scores){
    const scoresAll=x.fixed.map((n,i)=>n+scores[i]);
    let seen=0, last=Infinity;
    for(const group of x.order){
      const current=scoresAll[group[0]];
      if(last<=current || group.some(i=>scoresAll[i]!==current)) return false;
      seen+=group.length;
      last=current;
    }
    return seen>=x.top && scoresAll.filter(n=>n>=last).length===seen;
  }
  function toyMatches(v){
    return [[0,0],[0,1],[1,0],[1,1]].map(key=>{
      const hits=v.models.map((_,i)=>v.rows.reduce((n,x,k)=>n+Number(x[2][i]===key[k]),0));
      const a=compatible(v.A,hits),b=compatible(v.B,hits);
      return {key,A:a,B:b,AB:a&&b};
    });
  }
  function render(){
    const {key,row,view:v,t,counts}=info(), n=v.rows.length;
    el("Real").hidden=t;el("Pick").hidden=!t;
    el("Swap").hidden=!t||swapped;el("Reset").hidden=!swapped;
    el("Save").disabled=swapped;
    el("Win").setAttribute("aria-pressed",String(!full));
    el("Full").setAttribute("aria-pressed",String(full));
    const label=x=>x.replace("bert-base-uncased_","BERT ").replace("roberta-base_","RoBERTa ");
    for(const [s,title] of [["A","A · Весь тест"],["B","B · Спорные задания"]]){
      put("View"+s,title+" — "+v[s].order.map(g=>g.map(i=>label(v.models[i])).join(" = ")).join(" › "));
    }
    if(t){
      put("Lead","В двух заданиях изменились ответы. В каждом осталось по два варианта, 0 и 1. Посмотрите, какие пары подходят к спискам победителей.");
      const keys=toyMatches(v), keep=keys.filter(x=>x[mode]);
      cards.forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.dr===mode)));
      el("Keys").replaceChildren(...keys.map(x=>{
        const box=document.createElement("div"),b=document.createElement("b"),l=document.createElement("span");
        box.className="drKey";box.dataset.match=String(x[mode]);b.textContent=x.key.join(" · ");
        l.textContent=x[mode]?"подходит":"отпадает";box.append(b,l);return box;
      }));
      put("Legend","Первая цифра задаёт ответ на первое задание, вторая — на второе. Нажмите «Оба», чтобы пересечь списки.");
      put("Measure","Подходящих пар ответов");put("Number",keep.length+" из 4");
      put("Meaning",mode==="AB"?"Первый ответ равен 1, второй — 0. По отдельности ни один рейтинг не давал однозначного ответа.":"У каждого задания ещё возможны оба ответа. Сравните варианты при разных публикациях.");
      put("How","До пересчёта у North, West и East на неизменённых заданиях было 1, 3 и 3 балла в A и 1, 0 и 2 в B. В первом спорном задании они выбрали 0, 1 и старый ответ. Во втором первые две модели выбрали старый ответ, East выбрала 0. За совпадение начисляется один балл.");
      put("Source","Учебный пример подобран для демонстрации. Переключитесь на SNLI или MNLI, чтобы увидеть результат на реальных данных.");
    }else{
      const tighter=counts[0]<counts[1]?counts[0]:counts[1], total=1n<<BigInt(n);
      put("Lead","Всего заданий в тесте — "+row.all.toLocaleString("ru-RU")+". Для "+row.joined+" из них собрали повторные оценки и составили отдельный рейтинг. В обеих таблицах изменились одни и те же ответы. Всего изменений — "+n+".");
      el("Bars").replaceChildren(...counts.map((c,i)=>{
        const box=document.createElement("div"),bar=document.createElement("i"),fill=document.createElement("b");
        const top=document.createElement("span"),size=document.createElement("strong");
        size.textContent=pct(c,total);top.append(["Только A","Только B","Оба рейтинга"][i],size);
        fill.style.width=(Number(c)/Number(total)*100)+"%";bar.append(fill);box.append(top,bar);return box;
      }));
      put("Legend","Доля возможных наборов ответов, которые согласуются с рейтингом. Для каждого пересмотренного задания есть две альтернативы. Каждое сочетание учитывается один раз.");
      put("Measure","Дополнительно исключено");put("Number",pct(tighter-counts[2],tighter));
      put("Meaning",tighter===counts[2]?"Одна таблица уже исключает все варианты, которые исключает вторая.":"За 100 % здесь взяты варианты, оставшиеся после более информативной из двух таблиц. Часть из них отпадает, когда известны обе.");
      put("How","У каждого задания 100 повторных оценок. Ответ меняется при большинстве свыше 50 голосов за другой класс. Кнопка проверки запускает пересчёт по разностям баллов моделей. Включены все места с равными баллами.");
      put("Source",key.split("_")[0]+" · ChaosNLI, Nie и др. Повторные оценки отражают разногласия. Прогнозы взяты из архива Baan и др. Цифры после названий моделей обозначают запуски. По расчёту на Python ни один ответ здесь нельзя определить однозначно.");
    }
    el("Exact").replaceChildren(...counts.map((c,i)=>{
      const item=document.createElement("div");item.textContent=names[i]+" · "+c;return item;
    }));
    if(swapped) status("bad","Для B загружено другое доказательство с теми же местами. Запустите проверку ещё раз.");
    else status("idle",t?"Проверьте, что для обеих таблиц использован один набор ответов. Затем попробуйте подмену.":"На графике сохранённые результаты. Кнопка выше проверит доказательства и пересчитает числа без сети.");
  }
  async function verify(x){
    if(!mod) mod=WebAssembly.compile(decode(document.getElementById("srModule").textContent));
    const raw=new TextEncoder().encode(JSON.stringify(x));
    let instance;
    const mem=(p,n)=>new Uint8Array(instance.exports.memory.buffer,p,n);
    instance=await WebAssembly.instantiate(await mod,{env:{
      random_fill(p,n){crypto.getRandomValues(mem(p,n));},
      read_request(p,n){require(n===raw.length);mem(p,n).set(raw);}
    }});
    return instance.exports[Array.isArray(x)?"verify_pair_request":"verify_request"](raw.length)===1;
  }
  const paint=()=>new Promise(done=>setTimeout(done,12));
  // Independent browser replay. Encode margins against the last model in
  // base 2n+1. The old class in every normalized row is 2.
  async function recount(v){
    const n=v.rows.length,m=v.models.length,r=2*n+1;
    require(n<=256 && m<=5 && r**(m-1)<Number.MAX_SAFE_INTEGER);
    const weights=Array.from({length:m-1},(_,j)=>r**j);
    let start=weights.reduce((s,w)=>s+n*w,0),free=0;
    const shifts=[],freq=new Map();
    for(const [,old,x] of v.rows){
      require(old===2);
      const code=a=>weights.reduce((s,w,j)=>s+w*(Number(x[j]===a)-Number(x[m-1]===a)),0);
      const a=code(0),b=code(1),step=Math.abs(b-a);
      start+=Math.min(a,b);
      if(!step) free++;
      else{shifts.push(step);freq.set(step,1+(freq.get(step)||0));}
    }
    shifts.sort((a,b)=>freq.get(b)-freq.get(a)||a-b);
    let dist=new Map([[start,1n]]);
    for(const [i,w] of shifts.entries()){
      const next=new Map(dist);
      for(const [s,h] of dist)next.set(s+w,(next.get(s+w)||0n)+h);
      require(next.size<=1000000);
      dist=next;
      if(i%6===0) await paint();
    }
    let a=0n,b=0n,ab=0n,all=0n;
    for(const [s,h] of dist){
      const z=weights.map(w=>Math.floor(s/w)%r-n);z.push(0);
      const l=compatible(v.A,z),q=compatible(v.B,z);
      if(l)a+=h;if(q)b+=h;if(l&&q)ab+=h;all+=h;
    }
    require(all<<BigInt(free)===1n<<BigInt(n));
    return [a,b,ab].map(c=>c<<BigInt(free));
  }
  el("Verify").onclick=async()=>{
    const inputs=[...document.querySelectorAll("#double button,#double select")];
    inputs.forEach(x=>x.disabled=true);
    try{
      const {pair,view,counts}=info();
      status("wait","Проверяются оба доказательства…");await paint();
      const accepted=await verify(pair);
      if(swapped){
        require(!accepted && await verify(pair[0]) && await verify(pair[1]));
        status("bad","Подмена обнаружена. Оба рейтинга проходят отдельную проверку, но ответы для них зафиксированы раздельно.");
      }else{
        require(accepted);status("wait","Совпадение подтверждено. Пересчитываются варианты ключа…");await paint();
        const sizes=await recount(view);
        require(sizes.every((v,i)=>v===counts[i]));
        status("ok","Обе таблицы построены по одному зафиксированному набору ответов. Все три числа совпали при пересчёте.");
      }
    }catch{status("error","Проверка не завершена. Доверять результату пока нельзя.");}
    finally{inputs.forEach(x=>x.disabled=false);el("Save").disabled=swapped;}
  };
  el("Data").onchange=()=>{swapped=false;full=true;mode="A";render();};
  for(const b of cards)b.onclick=()=>{mode=b.dataset.dr;render();};
  el("Win").onclick=()=>{full=false;render();};
  el("Full").onclick=()=>{full=true;render();};
  el("Swap").onclick=()=>{swapped=true;render();};
  el("Reset").onclick=()=>{swapped=false;render();};
  el("Save").onclick=()=>{
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob([JSON.stringify(info().view)+"\n"],{type:"application/json"}));
    link.download="views.json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000);
  };
  render();
})();
