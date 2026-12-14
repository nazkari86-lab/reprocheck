"use strict";
(() => {
  const el=id=>document.getElementById("pl"+id);
  const put=(id,value)=>{el(id).textContent=value;};
  const hide=(id,flag)=>{el(id).hidden=flag;};
  const require=ok=>{if(!ok) throw Error("invalid public inputs");};
  const decode=s=>Uint8Array.from(atob(s),v=>v.charCodeAt(0));
  const utf8=new TextDecoder("utf-8",{fatal:true});
  const db=JSON.parse(utf8.decode(decode(el("Data").textContent)));
  const toy={classes:3,models:["North","West","East"],fixed:[[1,3,3],[1,0,2]],rows:[["q1",2,[0,1,2]],["q2",2,[2,2,0]]]};
  const max=(x,y)=>x>y?x:y;
  const fraction=s=>{const [n,d=1n]=s.split("/").map(BigInt);return {n,d};};
  const ratio=x=>Number(x.n)/Number(x.d);
  const compare=(x,y)=>Number(x.n*y.d-y.n*x.d>0n)-Number(x.n*y.d-y.n*x.d<0n);
  const fmt=x=>{
    if(!x||Math.abs(x)>=0.001)return x.toLocaleString("ru-RU",{maximumFractionDigits:3});
    const [m,e]=x.toExponential(2).split("e");
    const superscript=[...e].map(c=>"⁰¹²³⁴⁵⁶⁷⁸⁹⁻"["0123456789-".indexOf(c)]).join("");
    return m.replace(".",",")+" × 10"+superscript;
  };
  const priorNames=["uniform","votes"];
  const cache=new Map();
  let table,example,options=[],best,tick=0;
  const size=()=>table.models.length;
  const cap=()=>({n:BigInt(el("Cap").value),d:1000n});
  const allowed=t=>compare(t.max,cap())<=0&&(!el("Strict").checked||!t.forced);
  const depth=k=>!k?"скрыть":k===size()-1?"все места":k===1?"победитель":"топ-"+k;
  const brief=t=>"A — "+depth(t.a)+", B — "+depth(t.b);

  // Public channels carry exact unnormalized masses. No reference key enters this calculation.
  function summarize(rows,weights,a,b){
    const bins=new Map();
    for(const [left,right,v] of rows){
      const key=left.map(x=>Math.min(x,a)).join(",")+"/"+right.map(x=>Math.min(x,b)).join(",");
      if(!bins.has(key))bins.set(key,v.slice());
      else{
        const old=bins.get(key);
        for(let j=0;j<v.length;j++)old[j]+=v[j];
      }
    }
    let mass=0n,correct=0n,withForced=0n,worst=0;
    for(const v of bins.values()){
      mass+=v[0];
      let count=0;
      for(let j=1;j<v.length;j++){
        correct+=weights[j-1]*max(v[j],v[0]-v[j]);
        if(v[j]===0n||v[j]===v[0])count+=Number(weights[j-1]);
      }
      if(count)withForced+=v[0];
      worst=Math.max(worst,count);
    }
    return {mass,correct,worst,outputs:bins.size,prob:{n:withForced,d:mass}};
  }

  function plan(channel,expected){
    const m=channel.m, result=[];
    const base=channel.arrays.map(rows=>summarize(rows,channel.weights,0,0));
    for(let a=0;a<m;a++)for(let b=0;b<m;b++){
      const r=channel.arrays.map((rows,j)=>{
        const summary=summarize(rows,channel.weights,a,b);
        require(summary.mass===base[j].mass&&summary.correct>=base[j].correct);
        const gain={n:summary.correct-base[j].correct,d:summary.mass};
        if(expected){
          const col=expected[a*m+b],pr=col[priorNames[j]];
          require(col.cuts[0]===a&&col.cuts[1]===b&&summary.worst===col.max_forced&&summary.outputs===col.outcomes);
          require(compare(gain,fraction(pr.extra))===0&&compare(summary.prob,fraction(pr.forced_probability))===0);
        }
        return {...summary,gain};
      });
      require(r[0].worst===r[1].worst&&r[0].outputs===r[1].outputs);
      const gain=compare(r[0].gain,r[1].gain)>=0?r[0].gain:r[1].gain;
      result.push({a,b,r,max:gain,forced:r[0].worst,relations:(a*(2*m-a-1)+b*(2*m-b-1))/2});
    }
    return result;
  }

  async function unpack(item){
    const bytes=decode(item.bin);
    const h=await crypto.subtle.digest("SHA-256",bytes);
    require([...new Uint8Array(h)].map(x=>x.toString(16).padStart(2,"0")).join("")===item.pin);
    // The four fixed channel field names have no digits. Quote integer
    // literals before parsing to avoid rounding in Number.
    const raw=JSON.parse(utf8.decode(bytes).replace(/-?\d+/g,'"$&"'));
    const weights=[];
    for(const [type] of raw.layout)if(Number(type)>=0)weights[type]=(weights[type]||0n)+1n;
    return {m:Number(raw.models),weights,arrays:priorNames.map(p=>raw.tables[p].map(
      ([a,b,v])=>[a.map(Number),b.map(Number),v.map(BigInt)]))};
  }

  function brute(t){
    const valid=(x,min,limit)=>Number.isSafeInteger(x)&&x>=min&&x<=limit;
    const name=x=>typeof x==="string"&&x.length>0&&x.length<=256&&x===x.trim();
    require(t&&typeof t==="object"&&Object.keys(t).sort().join()==="classes,fixed,models,rows"&&t.classes===3);
    require(Array.isArray(t.models)&&t.models.every(name)&&new Set(t.models).size===t.models.length);
    const m=t.models.length;
    require(valid(m,2,5)&&Array.isArray(t.rows)&&valid(t.rows.length,1,12));
    require(Array.isArray(t.fixed)&&t.fixed.length===2&&t.fixed.every(f=>Array.isArray(f)&&f.length===m&&f.every(x=>valid(x,0,1e9))));
    const ids=new Set();
    for(const row of t.rows){
      require(Array.isArray(row)&&row.length===3);
      const [id,old,x]=row;
      require(name(id)&&!ids.has(id)&&valid(old,0,2)&&Array.isArray(x)&&x.length===m&&x.every(v=>valid(v,-1,2)));
      ids.add(id);
    }
    const n=t.rows.length,all=[[],[]];
    for(let mask=0;mask<2**n;mask++){
      const hit=Array(m).fill(0);
      let v=1n;
      for(const [i,[,old,x]] of t.rows.entries()){
        const c=[0,1,2].filter(z=>z!==old)[(mask>>i)&1];
        v*=BigInt(1+x.filter(z=>z===c).length);
        x.forEach((z,j)=>{if(z===c)hit[j]++;});
      }
      const ranks=t.fixed.map(f=>{
        const scores=f.map((x,i)=>x+hit[i]);
        return scores.map(x=>scores.filter(y=>y>x).length);
      });
      [1n,v].forEach((w,j)=>all[j].push([...ranks,[w,...t.rows.map((_,i)=>((mask>>i)&1)?w:0n)]]));
    }
    return {m,arrays:all,weights:Array(n).fill(1n)};
  }

  function inspect(t){
    const all=t.a===size()-1&&t.b===size()-1;
    const cells=el("Matrix").querySelectorAll("button");
    for(const cell of cells)cell.setAttribute("aria-pressed",String(cell.dataset.a==t.a&&cell.dataset.b==t.b));
    put("Option",brief(t)+" · "+(allowed(t)?"в пределах условий":"выходит за пределы условий"));
    put("Uniform","+"+fmt(ratio(t.r[0].gain)));
    put("Votes","+"+fmt(ratio(t.r[1].gain)));
    put("Worst",t.forced+" из "+table.rows.length);
    put("Explain","Первые два числа — средняя прибавка к числу верных догадок при двух предположениях. Последнее — максимум однозначно определяемых ответов среди всех возможных исходов.");
    const odds=t.r.map(x=>fmt(100*ratio(x.prob))+" %");
    put("Prob",!t.forced?"В каждом возможном исходе для любого задания остаются допустимыми оба ответа.":"Вероятность однозначно узнать хотя бы один ответ при равных шансах — "+odds[0]+", по голосам моделей — "+odds[1]+".");
    if(all&&example){
      const tiny=ratio(fraction(example.check.votes_exact_event_mass));
      el("Prob").textContent+=" По второй модели вероятность одного из порядков с максимальным раскрытием равна "+fmt(tiny)+".";
    }
  }

  function update(){
    if(!options.length)return;
    const candidates=options.filter(allowed);
    candidates.sort((x,y)=>y.relations-x.relations||compare(x.max,y.max)||y.a-x.a||y.b-x.b);
    best=candidates[0];
    const v=ratio(cap()).toLocaleString("ru-RU",{minimumFractionDigits:2});
    put("Amount",v);
    el("Cap").setAttribute("aria-valuetext",v+" ответа");
    put("Choice",best.a||best.b?brief(best):"Скрыть оба рейтинга");
    put("Quality","Будет видно как минимум "+best.relations+" из "+(size()*(size()-1))+" парных сравнений. Подходят "+candidates.length+" из "+options.length+" вариантов.");
    put("Command","reprocheck order-plan --tables tables.json --max-extra-milli "+el("Cap").value+" --max-forced "+(el("Strict").checked?0:table.rows.length));
    const grid=el("Matrix");
    grid.style.setProperty("--plSize",String(size()));
    grid.replaceChildren();
    function label(text){const o=document.createElement("span");o.textContent=text;grid.append(o);}
    const axis=k=>k===size()-1?"все":String(k);
    label("B / A");
    for(let i=0;i<size();i++)label(axis(i));
    for(let b=0;b<size();b++){
      label(axis(b));
      for(let a=0;a<size();a++){
        const t=options[a*size()+b],button=document.createElement("button");
        button.textContent=t.forced;
        button.dataset.a=a;button.dataset.b=b;button.dataset.ok=allowed(t)?"yes":"no";
        button.setAttribute("aria-label",brief(t)+". Максимум "+t.forced+". "+(allowed(t)?"Допустимо":"Превышение"));
        button.onclick=()=>inspect(t);
        grid.append(button);
      }
    }
    inspect(best);
  }

  async function load(name){
    const id=++tick;
    options=[];
    hide("Main",true);hide("Inspect",true);hide("Actual",true);hide("Go",true);
    el("Save").disabled=true;
    put("Audit","");put("Command","");put("Info","Проверяем данные и пересчитываем варианты…");
    el("Info").dataset.state="loading";
    try{
      const item=name==="own"?null:db[name], t=db[name]?.table||toy;
      let ready=cache.get(name);
      if(!ready){
        const c=item?await unpack(item):brute(t);
        ready=plan(c,item?.expected);
        cache.set(name,ready);
      }
      if(id!==tick)return;
      options=ready;example=item;table=t;
      const reports=ready.at(-1).r[0].outputs;
      put("Info","A — весь тест, B — спорные задания. Изменённых ответов — "+t.rows.length+". Возможных пар полных рейтингов — "+reports+".");
      put("Audit",item?"Браузер проверил SHA-256 исходной сводки и пересчитал все варианты публикации целочисленно. Сводка получена в Python до сопоставления с итоговыми рейтингами. Реальные результаты показаны отдельно.":"В браузере проверены все "+(2**table.rows.length).toLocaleString("ru-RU")+" сочетания ответов без использования скрытого ключа.");
      hide("Sources",!item);
      hide("Main",false);hide("Inspect",false);
      if(item){
        const x=item.measured,[low,high]=item.check.tie_ranges.full;
        const signed=n=>n>0?"+"+n:String(n).replace("-","−");
        put("Result","Без рейтингов по голосам моделей — "+fmt(x.prior_hits)+" верных ответов. С обоими рейтингами — "+fmt(x.after_hits)+" из "+t.rows.length+". Изменение — "+signed(x.delta)+". Однозначно восстановлено — "+x.forced+".");
        put("Ties","При равенстве шансов начислено полбалла. Если при ничьей выбирать один ответ, прибавка может составить от "+signed(low)+" до "+signed(high)+". В обоих расчётах одинаковую ничью разрешаем одинаково. Средний прогноз отдельный результат не ограничивает.");
        hide("Actual",false);hide("Go",!document.getElementById("drData"));
      }
      update();
      el("Save").disabled=false;
      el("Info").dataset.state="ok";
    }catch{
      if(id!==tick)return;
      options=[];el("Info").dataset.state="bad";
      put("Info","Невозможно проверить данные. Расчёт скрыт.");
      hide("Main",true);hide("Inspect",true);hide("Actual",true);
      put("Audit","");put("Command","");
    }
  }
  el("Cap").oninput=update;el("Strict").onchange=update;
  el("Best").onclick=()=>inspect(best);el("All").onclick=()=>inspect(options.at(-1));
  el("Source").onchange=()=>{put("Status","");load(el("Source").value);};
  el("Go").onclick=()=>{
    const picker=document.getElementById("drData");
    if(picker&&example){
      picker.value=el("Source").value;
      picker.dispatchEvent(new Event("change"));
      document.getElementById("double").scrollIntoView();picker.focus({preventScroll:true});
    }
  };
  const save=(obj)=>{
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob([JSON.stringify(obj)+"\n"],{type:"application/json"}));
    link.download="tables.json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000);
  };
  el("Save").onclick=()=>save(table);el("Example").onclick=()=>save(toy);
  el("File").onchange=async()=>{
    const file=el("File").files[0];if(!file)return;
    const id=tick;
    put("Status","Проверяем файл…");
    try{
      require(file.size<=64000);
      const raw=utf8.decode(await file.arrayBuffer());
      if(id!==tick)return;
      require((raw.match(/"(?:[^"\\]|\\.)*"\s*:/g)||[]).length===4);
      const obj=JSON.parse(raw);
      const preview=brute(obj);
      let extra=el("Source").querySelector('option[value="own"]');
      if(!extra){extra=document.createElement("option");extra.value="own";extra.textContent="Свой файл";el("Source").append(extra);}
      db.own={table:obj};
      cache.set("own",plan(preview));
      el("Source").value="own";
      await load("own");
      if(el("Info").dataset.state!=="ok")return;
      put("Status","Готово. Перебраны все сочетания из вашего файла.");
      el("Status").dataset.state="ok";
    }catch{
      if(id!==tick)return;
      el("Status").dataset.state="bad";
      put("Status","Файл отклонён. Показанный выше расчёт не менялся. Нужны три класса, от 2 до 5 моделей, от 1 до 12 заданий и только поля из примера.");
    }finally{el("File").value="";}
  };
  load(el("Source").value);
})();
