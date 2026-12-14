"use strict";
(() => {
  const el = id => document.getElementById("ks"+id);
  const put = (id,value) => {el(id).textContent=value;};
  const modes={joint:"Joint",linked:"Linked",pairs:"Pairs",open:"Open",extended:"Extended"};
  const check=(ok,why)=>{if(!ok) throw new Error("Key sets: "+why);};
  const notes={
    joint:"Возможны два целых ключа. Выбор одного из них определяет все ответы.",
    pairs:"У каждого скрытого ответа два варианта. Их можно выбирать независимо.",
    linked:"Некоторые задания могут быть связаны попарно. Выбор в одной группе не влияет на другие.",
    open:"Часть ответов указана точно. Для остальных подходит любой класс, кроме исходного.",
    extended:"Три разных ключа дают одинаковую пятёрку. Некоторые ответы позволяют выбрать один ключ из трёх."
  };
  function audit(panel,blocks) {
    // The simulation's reference vector is deliberately absent from the checker.
    const rows=new Map(panel.rows.map(([i,old,pred])=>[i,{old,pred}]));
    const found=new Set();
    const parts=blocks.map(({items,options})=>{
      for(const id of items) {
        check(rows.has(id)&&!found.has(id),"partition");
        found.add(id);
      }
      check(options.length && items.length && new Set(options.map(o=>JSON.stringify(o))).size===options.length,"choices");
      return options.map(opt=>{
        check(opt.length===items.length,"width");
        const scores=panel.fixed.map(()=>0);
        items.forEach((id,i)=>{
          const {old,pred}=rows.get(id),v=opt[i];
          check(Number.isInteger(v)&&v>=0&&v<panel.classes&&v!==old,"invalid class");
          pred.forEach((x,j)=>{if(x===v) scores[j]++;});
        });
        return scores;
      });
    });
    check(found.size===rows.size,"missing item");
    const sample=panel.fixed.map((base,j)=>parts.reduce((s,g)=>s+g[0][j],base));
    const sorted=sample.map((v,j)=>j).sort((a,b)=>sample[b]-sample[a]||a-b);
    const top=sorted.filter(j=>sample[j]>=sample[sorted[4]]);
    let edges=0,min=Infinity,critical;
    for(const j of top) for(const b of sorted) {
      if(j===b||sample[j]<sample[b]) continue;
      const gap=parts.reduce((s,g)=>s+Math.min(...g.map(v=>v[j]-v[b])),panel.fixed[j]-panel.fixed[b]);
      const t=Number(sample[j]>sample[b]);
      check(gap>=t,"unproven ranking");
      if(t && gap<min){min=gap;critical=[j,b];}
      edges++;
    }
    return {top,sample,edges,min,critical};
  }
  function state(blocks,opened,value) {
    const known=new Map();
    let worlds=1n;
    for(const {items,options} of blocks) {
      const r=items.indexOf(opened);
      const valid=r===-1?options:options.filter(v=>v[r]===value);
      check(valid.length,"impossible answer");
      worlds*=BigInt(valid.length);
      items.forEach((id,i)=>{
        if(valid.every(v=>v[i]===valid[0][i])) known.set(id,valid[0][i]);
      });
    }
    return {known,worlds};
  }
  const symbols=["A","B","C","D"];
  const short=(n)=> {
    if(n<1000000n) return n.toLocaleString("ru-RU");
    if((n&(n-1n))===0n) return "2 в степени "+(n.toString(2).length-1);
    const digits=n.toString();
    return digits[0]+","+digits.slice(1,3)+" × 10 в степени "+(digits.length-1)+" (примерно)";
  };
  let data,kind,mode,selected,opened,ids,base,blocks,values;
  function render() {
    const current=state(blocks,opened?selected:null,values.get(selected));
    const n=ids.length;
    const inferred=current.known.size-base.known.size-Number(opened);
    const label=v=>kind==="redux"?symbols[v]:String(v);
    const display=opened?"Открыли №"+selected+" · ответ "+label(values.get(selected)):"Выбрано задание №"+selected;
    put("Selected",display);
    put("Question",opened?"Выберите другую ячейку для отдельного опыта.":"Выберите ячейку со знаком вопроса или откройте выделенную.");
    put("Stats",current.known.size+" из "+n);
    put("Story",opened?(inferred===0?"Остальные ответы по-прежнему скрыты.":"Дополнительно определено ответов — "+inferred+".") + " Известно до открытия — "+base.known.size+".":notes[mode]);
    const block=blocks.find(b=>b.items.includes(selected));
    const j=block.items.indexOf(selected);
    const peer=block.items.length===1?-1:block.items.findIndex((id,i)=>i!==j&&!base.known.has(id));
    if(peer<0) {
      put("Relation","До открытия для №"+selected+" допустимы классы "+block.options.map(x=>label(x[j])).join(", ")+".");
    } else {
      const pairings=block.options.map(x=>"("+label(x[j])+", "+label(x[peer])+")");
      put("Relation","Для №"+selected+" и №"+block.items[peer]+" в таком порядке разрешены сочетания "+Array.from(new Set(pairings)).join(" или ")+".");
    }
    put("Worlds","Число допустимых полных ключей — "+short(current.worlds)+".");
    el("Stats").dataset.count=String(current.known.size);
    el("Worlds").dataset.count=String(current.worlds);
    el("Reveal").disabled=opened;
    el("Undo").disabled=!opened;
    Array.from(el("Grid").children).forEach((btn,j)=>{
      const id=ids[j],chosen=selected===id,visible=current.known.has(id);
      btn.className=base.known.has(id)?"known":!visible?"":chosen?"selected":"new";
      btn.setAttribute("aria-pressed",String(chosen));
      btn.setAttribute("aria-disabled",String(base.known.has(id)));
      btn.tabIndex=chosen?0:-1;
      btn.textContent=visible?label(current.known.get(id)):"?";
      const category=base.known.has(id)?"известно сразу":!visible?"неизвестно":chosen?"открыто":"следует из ответа";
      btn.title="№"+id+" · "+category+(visible?" · "+btn.textContent:"");
      btn.setAttribute("aria-label",btn.title);
    });
  }
  function activate(id,focus) {
    if(base.known.has(id)) return;
    selected=id;
    opened=false;
    render();
    if(focus) el("Grid").children[ids.indexOf(id)].focus();
  }
  function vote(panel,description) {
    const rows=new Map(panel.rows.map(([id,old,pred])=>[id,pred]));
    return description.map(({items,options})=>{
      const support=options.map(v=>items.reduce((sum,id,j)=>
        sum+rows.get(id).filter(pred=>pred===v[j]).length,0));
      const best=Math.max(...support);
      return {items,options:options.filter((v,j)=>support[j]===best)};
    });
  }
  function agreement(description,reference) {
    return description.reduce((s,{items,options})=>s+options.reduce((z,v)=>
      z+items.filter((id,j)=>v[j]===reference.get(id)).length,0)/options.length,0);
  }
  function votes() {
    const all=data.panel.rows.map(([id,old])=>({
      items:[id],options:Array.from({length:data.panel.classes},(_,x)=>[x]).filter(v=>v[0]!==old)
    }));
    const methods=[blocks,vote(data.panel,all),vote(data.panel,blocks)];
    const labels=["Случайно из вариантов","Голоса без публикации","Голоса с публикацией"];
    put("Caption","Среднее число совпадений с эталоном до открытия ответа. Выбран способ «"+el(modes[mode]).textContent+"».");
    el("Bars").replaceChildren(...methods.map((m,j)=>{
      const x=agreement(m,values);
      const bar=document.createElement("div"),track=document.createElement("i");
      bar.className="ksBar";
      bar.dataset.hits=String(x);
      const fill=document.createElement("span"),number=document.createElement("b");
      track.setAttribute("aria-hidden","true");
      fill.style.width=(100*x/ids.length)+"%";
      track.append(fill);
      number.textContent=x.toLocaleString("ru-RU",{maximumFractionDigits:2})+" из "+ids.length;
      bar.append(labels[j],track,number);
      return bar;
    }));
  }
  function choose(method,reset=false) {
    mode=method;
    blocks=data.methods[mode].blocks;
    const proof=audit(data.panel,blocks);
    votes();
    base=state(blocks,null,null);
    for(const [key,id] of Object.entries(modes)){
      el(id).hidden=!(key in data.methods);
      el(id).setAttribute("aria-pressed",String(mode===key));
    }
    if(reset||!ids.includes(selected)||base.known.has(selected)) {
      const pair=data.methods.linked.blocks.find(b=>b.items.length===2 && !base.known.has(b.items[0]));
      selected=pair?pair.items[0]:ids.find(id=>!base.known.has(id));
    }
    if(reset) opened=false;
    check(selected!==undefined,"no hidden label in example");
    put("Status","Порядок первых пяти мест подтверждён для всех вариантов.");
    const names=data.panel.models;
    el("Ranks").replaceChildren(...proof.top.map(j=>{
      const li=document.createElement("li");
      li.value=1+proof.sample.filter(x=>x>proof.sample[j]).length;
      li.textContent=names[j];return li;
    }));
    const [a,b]=proof.critical;
    put("Gap","Проверено сравнений — "+proof.edges+". Самый малый гарантированный отрыв — "+proof.min+" ("+names[a]+" и "+names[b]+").");
    render();
  }
  function intersect(a,b) {
    // Here one block partition always refines the other.
    const inside=(part,group)=>part.items.every(id=>group.items.includes(id));
    const finer=(left,right)=>left.every(part=>right.some(g=>inside(part,g)));
    if(!finer(b,a)) [a,b]=[b,a];
    check(finer(b,a),"crossing partitions");
    return a.map(({items,options})=>{
      const rules=b.filter(t=>inside(t,{items}));
      const accepted=options.filter(v=>rules.every(rule=>rule.options.some(
        other=>rule.items.every((id,j)=>other[j]===v[items.indexOf(id)])
      )));
      check(accepted.length,"incompatible publications");
      return {items,options:accepted};
    });
  }
  function combine() {
    const [a,b]=el("Merge").value.split("+").map(m=>data.methods[m].blocks);
    for(const view of [a,b]) audit(data.panel,view);
    const x=state(a),y=state(b),both=state(intersect(a,b));
    put("Separate","Однозначных ответов в первом описании — "+x.known.size+", во втором — "+y.known.size+". Допустимых ключей по отдельности — "+short(x.worlds)+" и "+short(y.worlds)+".");
    put("Bundle","Вместе определено "+both.known.size+" из "+ids.length+" ответов. "+(both.worlds===1n?"Подходит ровно один ключ.":"Допустимых ключей осталось "+short(both.worlds)+"."));
    el("Bundle").dataset.fixed=String(both.known.size);
    el("Bundle").dataset.worlds=String(both.worlds);
  }
  function dataset() {
    kind=el("Data").value;
    data=demo.keysets[kind];
    ids=data.panel.rows.map(r=>r[0]);
    values=new Map(ids.map((id,i)=>[id,data.reference[i]]));
    const m=data.panel.models.length;
    put("Intro","В рейтинге "+m+" моделей. Исправленных заданий — "+ids.length+". Откройте один ответ и переключитесь на «Связанные пары». Сколько ответов можно узнать, если первая пятёрка остаётся той же?");
    const source=kind==="redux"?"Взяты 42 запуска Stanford HELM и однозначно прочитанные замены ключей MMLU-Redux. Остальные 33 спорных задания исключены. Буквы обозначают варианты ответов.":kind==="mnist"?"Двадцать настроек метода ближайших соседей на одних и тех же 10 000 цифрах MNIST. Замена производится при строгом большинстве голосов за предложенный ответ Cleanlab.": "Взяты 80 столбцов оценок DS3Lab на 10 000 изображениях CIFAR-10. "+(kind.startsWith("human")?"Заменены метки, для которых большинство голосов CIFAR-10H отдано другому классу.":"Заменены метки, для которых большинство голосов отдано предложенной замене Cleanlab.")+" Числа в ячейках соответствуют номерам классов от 0 до 9.";
    put("Source",source);
    el("Grid").replaceChildren(...ids.map((id,i)=>{
      const b=document.createElement("button");
      b.type="button";
      b.onclick=()=>activate(id,true);
      b.onkeydown=event=>{
        const step={ArrowDown:9,ArrowUp:-9,ArrowRight:1,ArrowLeft:-1}[event.key];
        if(!step) return;
        event.preventDefault();
        let j=i+step;
        while(j>=0&&j<ids.length&&base.known.has(ids[j])) j+=step;
        if(j>=0&&j<ids.length) activate(ids[j],true);
      };
      return b;
    }));
    choose("joint",true);
    const keys=Object.keys(modes).filter(k=>k in data.methods);
    el("Merge").replaceChildren(...keys.flatMap((a,i)=>keys.slice(i+1).map(b=>
      new Option(el(modes[a]).textContent+" + "+el(modes[b]).textContent,a+"+"+b)
    )));
    el("Merge").value="joint+linked";
    combine();
  }
  for(const [mode,id] of Object.entries(modes)) el(id).onclick=()=>choose(mode);
  el("Data").onchange=dataset;
  el("Merge").onchange=combine;
  el("Reveal").onclick=()=>{opened=true;render();el("Undo").focus();};
  el("Undo").onclick=()=>{opened=false;render();el("Reveal").focus();};
  dataset();
})();
