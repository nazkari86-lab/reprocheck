/* Paired tests recomputed from the two observed discordance counts per peer.
 * No image-level labels or predictions are embedded. */
"use strict";
(() => {
  const el=id=>byId("code"+id), put=(id,value)=>write("code"+id,value);
  const fmt=n=>n.toLocaleString("ru-RU"), percent=(x,n)=>(100*x/n).toFixed(3).replace(".",",")+"%";
  const data=demo.reassessment, d=data.diagnostic, c=d.audit.candidates[0], peers=c.comparisons;
  const trace=demo.lineage, released=trace.comparison.selector;
  const multiplicity=trace.multiplicity;
  multiplicity.raw_groups.forEach((g,i)=>{
    el("Twin").add(new Option("Столбцы "+g.columns.join(" и "),String(i)));
  });
  function collapse(){
    const analysis=multiplicity.sensitivity[el("Count").value];
    put("Ranks",analysis.rank.join(" → ")+" из "+analysis.models);
    put("Flips","Смена значимого лидера при сдвиге кода ResNet 50 в "+
        analysis.reversals+" из "+(analysis.models-1)+" сравнений.");
    put("Names",multiplicity.raw_groups[Number(el("Twin").value)].names.join(" и ")+".");
  }
  function sources(){
    const panel=trace.comparison.picker.cifar[el("Source").value];
    const [n,m]=panel.shape;
    put("File",fmt(panel.same_cells)+" из "+fmt(n*m));
    el("Share").style.width=(100*panel.same_cells/(n*m))+"%";
    put("Columns","Совпали целиком "+panel.same_columns+" из "+m+" столбцов и "+
        fmt(panel.same_rows)+" из "+fmt(n)+" строк.");
    const test=trace.stress.stress[el("Panel").value], stats=test.permuted;
    const unique=stats.forced_rows_lower, total=test.shape[0];
    put("Forced",fmt(unique)+" из "+fmt(total));
    el("Fraction").style.width=(100*unique/total)+"%";
    put("Twins","Сошлись все "+fmt(stats.verified_cells)+" ячеек. У "+fmt(total-unique)+
        " строк есть двойники с теми же ответами всех моделей.");
  }
  function illustrate(){
    const {left,right,example:{rows,columns}}=trace, order=rows.slice();
    const mode=el("Trial").value, twin=mode==="twins", start=twin?2:0;
    if(mode!=="valid") [order[start],order[start+1]]=[order[start+1],order[start]];
    const tbody=el("Mapping");
    tbody.replaceChildren();
    const forward=columns.map(()=>new Map()), reverse=columns.map(()=>new Map());
    let conflict="";
    left.forEach((row,i)=>{
      const tr=tbody.insertRow();
      if(mode!=="valid" && (i===start || i===start+1)) tr.className=twin?"hit":"miss";
      tr.insertCell().textContent=(i+1)+"→"+(order[i]+1);
      columns.forEach((k,j)=>{
        const a=row[j], b=right[order[i]][k], f=forward[j], r=reverse[j];
        tr.insertCell().textContent=a+"→"+b;
        if(!conflict && ((f.has(a)&&f.get(a)!==b)||(r.has(b)&&r.get(b)!==a))){
          conflict="Противоречие в столбце "+String.fromCharCode(65+j)+
            ". "+(f.has(a)?"Коду "+a+" соответствуют и "+f.get(a)+", и "+b+".":
            "Два разных кода переходят в "+b+".");
        }
        f.set(a,b); r.set(b,a);
      });
    });
    el("Proof").classList.toggle("alert",!!conflict);
    put("Proof",conflict || "Проверены все 40 пар кодов. "+
      (twin?"Перестановка двойников тоже допустима.":"Каждая замена обратима."));
  }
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
    const total=d.audit.rows*d.totals.length;
    const same=alt?released.matches_after_shift:total-released.changed_cells;
    put("Match",fmt(same)+" из "+fmt(total)+" совпадений");
    put("Compare",alt?"После сдвига SHA-256 файла совпал с ModelSelector. Абсолютно все значения совпадают в исходном порядке.":
        "Различаются только "+fmt(total-same)+" ответов ResNet 50. Нажмите «Прибавить 1», чтобы проверить гипотезу.");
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
  el("Source").onchange=sources;
  el("Count").onchange=collapse;
  el("Twin").onchange=collapse;
  el("Panel").onchange=sources;
  el("Trial").onchange=illustrate;
  show(false); transfer(); sources(); illustrate(); collapse();
})();
