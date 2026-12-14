"use strict";
(() => {
  const el = id=>document.getElementById("sr"+id);
  const put = (id,value)=>{el(id).textContent=value;};
  const status = (id,state,text)=>{el(id).dataset.state=state;put(id,text);};
  const decode = text=>Uint8Array.from(atob(text),x=>x.charCodeAt(0));
  const utf8 = new TextDecoder("utf-8",{fatal:true,ignoreBOM:true});
  const data = JSON.parse(utf8.decode(decode(el("Payload").textContent)));
  const require = cond=>{if(!cond) throw Error("Invalid rank example");};
  const sizes = n=>n.toLocaleString("ru-RU")+" Б";
  let module;
  async function verify(input) {
    const raw=new TextEncoder().encode(JSON.stringify(input));
    if(!module) module=WebAssembly.compile(decode(el("Module").textContent));
    let instance;
    const memory=(p,n)=>new Uint8Array(instance.exports.memory.buffer,p,n);
    instance = await WebAssembly.instantiate(await module,{env:{
      random_fill(p,n){crypto.getRandomValues(memory(p,n));},
      read_request(p,n){require(n===raw.length);memory(p,n).set(raw);}
    }});
    return instance.exports.verify_request(raw.length)===1;
  }

  function claims(p,groups) {
    const edges=[],present=new Set(groups.flat());
    groups.forEach((tier,i)=>{
      if(i) edges.push([groups[i-1][0],tier[0],1]);
      for(const b of tier.slice(1)) edges.push([tier[0],b,0],[b,tier[0],0]);
    });
    p.models.forEach((_,j)=>{if(!present.has(j)) edges.push([groups.at(-1)[0],j,1]);});
    return edges;
  }

  // Recompute the entire ball and one obstruction from public inputs.
  function analyze(p,groups,center) {
    const n=p.rows.length;
    const domains=p.rows.map(([,old])=>Array.from({length:p.classes},(_,v)=>v).filter(c=>c!==old));
    require(center.length===n && center.every((c,i)=>domains[i].includes(c)));
    let lower=n,upper=n,blocked=null,live=0;
    const all=claims(p,groups);
    for(const [a,b,t] of all) {
      let worst=p.fixed[a]-p.fixed[b]-t, best=worst,actual=worst;
      const rows=p.rows.map(([,old,vs],i)=>{
        const contribution=v=>Number(vs[a]===v)-Number(vs[b]===v);
        const options=domains[i].map(contribution);
        const low=Math.min(...options),high=Math.max(...options);
        const gain=contribution(center[i]);
        worst+=low;best+=high;actual+=gain;
        return {i,value:domains[i][options.indexOf(low)],loss:gain-low,width:high-low};
      });
      require(actual>=0);
      if(worst>=0) continue;
      live++;
      rows.sort((x,y)=>y.loss-x.loss);
      for(let j=0;j<n;j++) {
        actual-=rows[j].loss;
        if(actual<0){lower=Math.min(lower,j);break;}
      }
      rows.sort((x,y)=>y.width-x.width||x.i-y.i);
      for(let j=0;j<upper;j++){
        best-=rows[j].width;
        if(best<0){upper=j;blocked={a,b,t,best,rows:rows.slice(0,j+1)};break;}
      }
    }
    require(lower===upper);
    const path=blocked?blocked.rows:p.rows.map(([,old],i)=>({i,value:domains[i].find(c=>c!==center[i])??center[i]}));
    return {radius:lower,blocked,path,live,required:all.length};
  }

  function matches(p,key,tiers) {
    const hits=p.fixed.slice();
    p.rows.forEach(([,old,vs],i)=>vs.forEach((v,j)=>hits[j]+=Number(v===key[i])));
    return claims(p,tiers).every(([a,b,t])=>hits[a]-hits[b]>=t);
  }

  function draw(id,n,visible,bad=false) {
    el(id).replaceChildren(...Array.from({length:n},(_,i)=>{
      const bar=document.createElement("i");
      bar.className=i===visible-1 && bad?"bad":i<visible?"live":"";
      return bar;
    }));
  }

  const names={"human-4070":"CIFAR-10H · 4070","human-5592":"CIFAR-10H · 5592",
    "cleanlab-4070":"Cleanlab · CIFAR 4070","cleanlab-5592":"Cleanlab · CIFAR 5592",
    mnist:"Cleanlab · MNIST",redux:"MMLU-Redux"};
  let config,p,ticket,stats,swapped=false,revision=0,fileRevision=0;
  const waitPaint=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  function order() {
    const groups=ticket.groups.map(t=>t.slice());
    if(swapped) [groups[0],groups[1]]=[groups[1],groups[0]];
    return groups;
  }
  function showOrder() {
    revision++;
    el("Check").disabled=false;
    let rank=1;
    const rows=[];
    for(const tier of order()){
      for(const index of tier) {
        const li=document.createElement("li"),n=document.createElement("span");
        n.textContent=String(rank).padStart(2,"0");
        if(swapped&&rank<=2)li.className="changed";
        li.append(n,p.models[index]);rows.push(li);
      }
      rank+=tier.length;
    }
    el("List").replaceChildren(...rows);
    put("State",swapped?"Перестановка":"Исходный порядок");
    put("Swap",swapped?"Вернуть два места":"Поменять 1-е и 2-е места");
    el("Swap").setAttribute("aria-pressed",String(swapped));
    status("Result","idle",swapped?"Первые две строки изменены. Проверьте их с прежним доказательством.":"Проверка выполняется на устройстве. Затем попробуйте переставить две строки.");
  }

  function partial(){
    const count=Number(el("Range").value),d=stats.radius;
    const key=config.center.slice(),n=p.rows.length;
    const set=stats.path.slice(0,count);
    for(const {i,value} of set) key[i]=value;
    const bad=count>d;
    draw("Partial",n,count,bad);
    put("Count",count+" из "+n);
    el("Range").setAttribute("aria-valuetext",count+" из "+n);
    put("Chosen",set.length?set.map(({i,value})=>"№"+p.rows[i][0]+" → "+value).join("  ·  "):"Ответы ещё не заданы.");
    if(!bad) {
      require(matches(p,key,ticket.groups));
      status("Outcome","ok","Совместимо. Найден полный ключ, при котором сохраняются все пять мест. Осталось выбрать ответов — "+(n-count)+".");
    } else {
      const {a,b,best,t}=stats.blocked;
      require(best<0);
      status("Outcome","bad","Такое сочетание невозможно. Для "+p.models[a]+" против "+p.models[b]+" нужна разница не меньше "+t+". Даже в лучшем случае получится "+(best+t)+".");
    }
    put("Next",count===stats.path.length?"Начать с нуля":"Задать ещё один");
    put("Reset",stats.blocked?"Вернуться к границе":"Задать все ответы");
  }

  function custom(){
    const assigned=Array.from(el("Choices").querySelectorAll("select"),s=>{
      s.classList.toggle("set",s.value!=="");
      return s.value===""?null:Number(s.value);
    });
    const count=assigned.filter(x=>x!==null).length;
    const key=config.center.map((c,i)=>assigned[i]??c);
    const ok=matches(p,key,ticket.groups);
    const prefix="Задано "+count+" из "+p.rows.length+". ";
    el("Example").hidden=!ok;
    put("Vector",ok?JSON.stringify({center:key}):"");
    if(ok){
      status("Trial","ok",prefix+"Нашёлся полный ключ с тем же порядком. Его можно проверить командой order-radius.");
      return;
    }
    require(count>stats.radius);
    for(const [a,b,t] of claims(p,ticket.groups)){
      let best=p.fixed[a]-p.fixed[b];
      p.rows.forEach(([,old,vs],i)=>{
        const choices=assigned[i]===null?Array.from({length:p.classes},(_,j)=>j).filter(v=>v!==old):[assigned[i]];
        best+=Math.max(...choices.map(v=>Number(vs[a]===v)-Number(vs[b]===v)));
      });
      if(best<t){
        status("Trial","bad",prefix+"Совместить с пятёркой невозможно. Максимальная разница для "+p.models[a]+" против "+p.models[b]+" равна "+best+", требуется не меньше "+t+".");
        return;
      }
    }
    status("Trial","idle",prefix+"Ответ остаётся открытым. Подстановка в пробный ключ не сработала, но отдельные сравнения ещё не исключают другой вариант.");
  }
  function editor(){
    el("Choices").replaceChildren(...p.rows.map(([id,old])=>{
      const label=document.createElement("label"),select=document.createElement("select");
      label.append("№"+id,select);
      select.add(new Option("—",""));
      for(let j=0;j<p.classes;j++)if(j!==old)select.add(new Option(String(j),String(j)));
      select.onchange=custom;
      return label;
    }));
    el("Example").open=false;
    custom();
  }
  function fill(n){
    const elements=el("Choices").querySelectorAll("select");
    elements.forEach(s=>{s.value="";});
    for(const {i,value} of stats.path.slice(0,n))elements[i].value=String(value);
    custom();
  }
  el("Fill").onclick=()=>fill(Number(el("Range").value));
  el("Clear").onclick=()=>fill(0);
  function change(){
    config=data[el("Panel").value];
    p=JSON.parse(config.panel);ticket=JSON.parse(config.report);
    stats=analyze(p,ticket.groups,config.center);
    swapped=false;
    showOrder();
    put("Lead","В таблице "+p.models.length+" моделей. Исправленных заданий — "+p.rows.length+". Организатор зафиксировал исправления до выдачи доказательства. Проверьте пятёрку, а затем попробуйте поменять местами две модели.");
    put("Pin",config.pin);
    put("Numbers",stats.live+" из "+stats.required);
    draw("Cells",stats.required,stats.live);
    put("Explanation",stats.live?"Зелёным отмечены сравнения, зависящие от ключа. Остальные верны при любом допустимом выборе ответов.":"Все нужные сравнения уже следуют из открытой таблицы. Проверка того, что выбрано по одному новому ответу, сохраняется.");
    put("Old",sizes(config.directBytes));put("New",sizes(ticket.proof.length/2));
    put("SizeNote","Показаны байты доказательства порядка. Отдельно для обоих способов нужен файл фиксации ответов ("+sizes(config.anchor.length)+") и открытая таблица ("+sizes(new TextEncoder().encode(config.panel).length)+").");
    put("Question",stats.blocked?"Выберите любые "+stats.radius+" заданий. Для каждого подойдёт любой класс, кроме старого. Остальные ответы можно подобрать так, чтобы пятёрка сохранилась. Для "+(stats.radius+1)+" заданий уже есть несовместимый пример.":"Даже если заново выбрать ответы для всех заданий, порядок останется прежним. Старый класс на каждом задании исключён.");
    el("Range").max=stats.path.length;
    el("Range").value=stats.radius;
    partial();
    editor();
  }
  el("Panel").replaceChildren(...Object.keys(names).filter(k=>k in data).map(k=>new Option(names[k],k)));
  el("Panel").onchange=change;
  el("Swap").onclick=()=>{swapped=!swapped;showOrder();};
  el("Check").onclick=async()=>{
    const id=++revision;
    const entry={...ticket,groups:order()};
    const input={panel:config.panel,anchor:config.anchor,pin:config.pin,top:5,report:JSON.stringify(entry)};
    el("Check").disabled=true;
    status("Result","running","Проверяем фиксацию ответов и порядок мест…");
    try {
      await waitPaint();
      const ok=await verify(input);
      if(revision!==id)return;
      status("Result",ok?"ok":"bad",ok?"Подтверждено. Все пять мест согласуются с зафиксированными ответами.":"Отклонено. Доказательство не подтверждает такой порядок.");
    } catch {
      if(revision===id)status("Result","error","Не удалось выполнить WebAssembly. Результат проверки неизвестен.");
    } finally {if(revision===id)el("Check").disabled=false;}
  };
  el("Next").onclick=()=>{const r=el("Range");r.value=(Number(r.value)+1)%(stats.path.length+1);partial();};
  el("Reset").onclick=()=>{el("Range").value=stats.radius;partial();};
  el("Range").oninput=partial;

  el("Own").oninput=()=>{fileRevision++;el("FilesCheck").disabled=false;status("External","idle","");};
  el("FilesCheck").onclick=async()=>{
    const id=++fileRevision;
    const files=["InputPanel","InputAnchor","InputReport"].map(s=>el(s).files[0]);
    const pin=el("Expected").value.trim(),top=el("Top").valueAsNumber;
    if(files.some((x,i)=>!x||x.size>[512000,96000,16384][i])||!Number.isInteger(top)||top<1||top>128||!/^[a-f0-9]{64}$/.test(pin)){
      status("External","bad","Нужны три файла допустимого размера, 64 знака SHA-256 и число мест от 1 до 128.");return;
    }
    el("FilesCheck").disabled=true;
    status("External","running","Проверяем локальные файлы…");
    try {
      const [panel,anchor,report]=await Promise.all(files.map(async f=>utf8.decode(await f.arrayBuffer())));
      const ok=await verify({panel,anchor,report,pin,top});
      if(id!==fileRevision)return;
      if(!ok){status("External","bad","Отклонено. Проверьте файлы, контрольную сумму и число мест.");return;}
      const systems=JSON.parse(panel).models;
      const names=JSON.parse(report).groups.map(g=>g.map(i=>systems[i]).join(" = "));
      status("External","ok","Подтверждено. "+names.join(" → "));
    } catch {if(id===fileRevision) status("External","error","Ошибка чтения файлов или запуска WebAssembly. Проверка не завершена.");}
    finally {if(id===fileRevision)el("FilesCheck").disabled=false;}
  };
  change();
})();
