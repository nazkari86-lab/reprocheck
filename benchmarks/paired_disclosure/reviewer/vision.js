"use strict";
(function(){
  const data=demo.vision;
  const el=id=>byId("vision"+id), put=(id,v)=>write("vision"+id,v);
  const fmt=x=>x.toLocaleString("ru-RU",{maximumFractionDigits:2});
  const budget=el("Budget"),example=el("Example");
  const dots=Array.from({length:400},()=>el("Dots").appendChild(document.createElement("i")));
  const changed=r=>r[6]!==r[7];
  const methods=["index","direction","adaptive","committee","minimum"];
  const title=["По номеру","По направлению","Адаптивно","С голосами моделей","Минимум"];
  let key, rows, summary;
  const decision=x=>x?"различие значимо":"различие незначимо";
  function inspect(){
    const r=rows[example.selectedIndex];
    put("Case","Модели №"+(r[0]+1)+" и №"+(r[1]+1)+". До исключения "+decision(r[6])+
      ", после него "+decision(r[7])+". Число побед каждой стороны изменилось с "+fmt(r[2])+
      " и "+fmt(r[3])+" до "+fmt(r[2]-r[4])+" и "+fmt(r[3]-r[5])+".");
    el("Costs").replaceChildren();
    methods.forEach((m,i)=>{
      const line=el("Costs").insertRow();
      [title[i],fmt(r[i===4?9:10+i]),fmt(summary.all[m].median)].forEach(v=>line.insertCell().textContent=v);
    });
  }
  function preview(){
    const n=Number(budget.value);
    const hits=rows.slice(0,n).filter(changed).length, all=summary.changed.count;
    const pct=(100*n/3160).toLocaleString("ru-RU",{maximumFractionDigits:2});
    put("Size",fmt(n)+" из 3 160");
    budget.setAttribute("aria-valuetext",n+" из 3160 пар");
    put("Found",hits+" из "+all);
    put("Rate",fmt(100*hits/all)+"% найдено");
    put("Readout","В очереди выбрано "+pct+"% всех пар. Без изменения осталось "+
      fmt(n-hits)+" из "+fmt(n)+" выбранных. За пределами выбора пропущено "+(all-hits)+".");
    dots.forEach((dot,k)=>{
      dot.className=changed(rows[k])?(k<n?"flip":"flip missed"):(k<n?"chosen":"");
    });
  }
  function select(){
    key=el("Panel").value+"-"+el("Rule").value;
    rows=data.rankings[key];summary=data.summary[key];
    const diag=data.diagnostics[key],min=data.exact[key].minimum;
    const dropped=data.alignment.excluded[el("Rule").value];
    const union=diag.distinct_rows_for_158_separate_certificates;
    put("What","Исключено изображений — "+dropped+". Различие стало значимым в "+
      summary.gained+" парах и перестало быть значимым в "+(summary.changed.count-summary.gained)+".");
    [["Min",min],["Union",union],["Single",data.shared[key].largest_individual_minimum]].forEach(([id,v])=>{
      put(id+"Label",fmt(v));el(id+"Bar").style.width=v/100+"%";
    });
    put("Min",fmt(min)+" из 10 000");
    put("Proof","Скрыть можно ровно "+fmt(10000-min)+" меток. Ещё одна уже лишит гарантии хотя бы одну пару. "+
      "Составителю такого доказательства все метки известны заранее.");
    const c=diag.comparators;
    put("Controls","Среди первых 158 пар наш метод находит "+summary.found+" из "+summary.changed.count+
      " изменившихся решений. Сортировка по близости p к 0,05 находит "+c.p_proximity.top_158+
      ", по расстоянию между логарифмами p и 0,05 — "+c.log_p_proximity.top_158+
      ", по разнице в числе побед — "+c.absolute_gap.top_158+
      ". Эти альтернативы проверены после основного опыта.");
    const hist=data.stress[key].decision_change_histogram;
    put("Stress","Проверили все 120 способов вернуть две исключённые серии. Вариантов с изменением хотя бы одного решения — "+
      (120-hist["0"])+". Максимальное число изменений — "+Math.max(...Object.keys(hist).map(Number))+" из 3 160.");
    const a=summary.all,delta=100*(1-a.committee.sum/a.direction.sum);
    put("Extra","Суммарное число проверок по сравнению с очередью по направлению "+
      (delta>=0?"снизилось на ":"выросло на ")+fmt(Math.abs(delta))+"%. Стоимость каждой пары учтена отдельно.");
    example.replaceChildren(...rows.map((r,i)=>new Option("№"+(i+1)+" · модели "+(r[0]+1)+" и "+(r[1]+1),String(i))));
    example.selectedIndex=rows.findIndex(changed);
    inspect();preview();
  }
  el("Next").addEventListener("click",()=>{
    let k=example.selectedIndex;
    do{k=(k+1)%rows.length;}while(!changed(rows[k]));
    example.selectedIndex=k;inspect();
  });
  example.addEventListener("change",inspect);
  example.addEventListener("keydown",event=>{
    if(event.key!=="Home"&&event.key!=="End")return;
    event.preventDefault();
    example.selectedIndex=event.key==="Home"?0:rows.length-1;
    inspect();
  });
  for(const name of ["Panel","Rule"])el(name).addEventListener("change",select);
  budget.addEventListener("input",preview);
  for(const [name,n] of [["One",32],["Five",158],["All",400]]){
    el(name).addEventListener("click",()=>{budget.value=n;preview();});
  }
  select();
})();
