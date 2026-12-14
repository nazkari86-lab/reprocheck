/* Paired tests recomputed from the two observed discordance counts per peer.
 * No image-level labels or predictions are embedded. */
"use strict";
(() => {
  const el=id=>byId("code"+id), put=(id,value)=>write("code"+id,value);
  const fmt=n=>n.toLocaleString("ru-RU"), percent=(x,n)=>(100*x/n).toFixed(3).replace(".",",")+"%";
  const data=demo.reassessment, d=data.diagnostic, c=d.audit.candidates[0], peers=c.comparisons;
  const bars=d.totals.map(()=>el("Chart").appendChild(document.createElement("i")));
  const lines=peers.map((q,i)=>{
    el("Peer").add(new Option((q.peer+1)+". "+d.models[q.peer],String(i)));
    return el("Line").appendChild(document.createElement("i"));
  });
  const levels=new Map();
  let alternative=false;
  function decision([left,right],need){
    return left>=need[right]?1:right>=need[left]?-1:0;
  }
  function compare(){
    const factor=Number(el("Level").value);
    if(!levels.has(factor)) levels.set(factor,reviewThresholds(d.audit.rows,factor).need);
    const need=levels.get(factor);
    let reversed=0, changed=0;
    const selected=Number(el("Peer").value);
    peers.forEach((q,i)=>{
      const raw=decision(q.literal,need), alt=decision(q.alternative,need);
      const swapped=raw*alt===-1, moved=Boolean(raw)!==Boolean(alt);
      if(swapped) reversed++;
      if(moved) changed++;
      lines[i].className=(swapped?"reverse":moved?"change":"")+(selected===i?" pick":"");
    });
    const q=peers[selected], r=alternative?q.alternative:q.literal;
    const sign=decision(r,need);
    put("Winner",sign===0?"Различие незначимо":sign>0?"Впереди ResNet 50":"Впереди соперник");
    put("Score","Только ResNet 50 ответил верно на "+fmt(r[0])+
        " из 50 000 изображений. Только соперник — на "+fmt(r[1])+".");
    put("Reverse","Смена лидера · "+reversed);
    put("Changes","Смена значимости · "+changed);
  }
  function show(alt){
    alternative=alt;
    el("Raw").setAttribute("aria-pressed",String(!alt));
    el("Alt").setAttribute("aria-pressed",String(alt));
    const hits=c.hits[Number(alt)], totals=d.totals.slice();
    totals[c.index]=hits;
    const ordered=totals.map((v,i)=>[v,i]).sort((a,b)=>b[0]-a[0]);
    ordered.forEach(([v,i],j)=>{
      bars[j].style.height=(100*v/d.audit.rows)+"%";
      bars[j].className=i===c.index?"active":"";
    });
    put("Acc",percent(hits,d.audit.rows));
    put("Rank",1+totals.filter(v=>v>hits).length);
    put("Story",fmt(hits)+" из "+fmt(d.audit.rows)+" верных ответов. "+
      (alt?"Это результат пробного сдвига. Предсказания модели не пересчитывались.":
           "Такой же результат указан в опубликованной таблице."));
    compare();
  }
  function transfer(){
    const key=el("Group").value, mode=el("Rule").value;
    const result=data.summary.panels[key][mode];
    const info=data.summary.offset[mode], pool=data.rank.panels[key].pairs;
    const hit=result.methods.exclusion.hits;
    put("Transfer","При смене правила изменилось решений — "+fmt(result.changed)+
      " из "+fmt(pool)+". Стали значимыми — "+result.to_reject+
      ", перестали — "+result.to_retain+".");
    put("Support",key==="named"?"Имена изображений известны. Здесь всего шесть пар, поэтому результат описательный.":
        key==="omitted"?"Спорный столбец исключён, осталась 101 модель.":
        "У ResNet 50 на "+fmt(info.size)+" изображениях точность "+
        percent(info.literal.hits,info.size)+" без сдвига и "+
        percent(info.shifted.hits,info.size)+" со сдвигом.");
    put("Budget","Первые "+result.budget+" из "+fmt(pool)+" пар · 5% с округлением вверх");
    const table=el("Rows");
    table.replaceChildren();
    const names={exclusion:"Число исключений",revision:"Число правок",p:"Близость p к 0,05",
      log_p:"Близость по log p",gap:"Разрыв в баллах",input:"Порядок столбцов"};
    for(const [key,name] of Object.entries(names)){
      const scores=result.methods[key], line=table.insertRow();
      for(const cell of [name,scores.hits,scores.missed]) line.insertCell().textContent=cell;
    }
    put("Verdict",result.changed===0?"Ни одно решение не изменилось. Доля найденных изменений не определена.":
       key==="named"?"Такой размер группы не позволяет сравнить способы сортировки.":
       "Очередь по исключениям нашла "+hit+" из "+result.changed+". "+
       (result.methods.log_p.hits>hit?"По log p найдено больше.":"По log p найдено столько же.")+
       (result.minimum?" Медиана длины кратчайшего доказательства одной пары — "+
       fmt(result.minimum.median)+" строк.":""));
  }
  el("Raw").onclick=()=>show(false);
  el("Alt").onclick=()=>show(true);
  el("Peer").onchange=compare;
  el("Level").onchange=compare;
  el("Rule").onchange=transfer;
  el("Group").onchange=transfer;
  show(false); transfer();
})();
