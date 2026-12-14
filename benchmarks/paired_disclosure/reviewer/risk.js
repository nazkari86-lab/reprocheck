"use strict";
(function(){
  const {summary,trials}=demo.risk;
  const index=byId("riskTrial"), reveal=byId("riskReveal"), truth=byId("riskTruth");
  const value=id=>byId("risk"+id).value;
  const fmt=x=>x.toFixed(1).replace(".",",");
  const number=x=>x.toLocaleString("ru-RU");
  function open(show){
    truth.hidden=!show;
    reveal.setAttribute("aria-expanded",String(show));
    reveal.textContent=show?"Скрыть результат полной проверки":"Сверить с полной проверкой";
  }
  function update(){
    open(false);
    const design=value("Design"), policy=value("Policy"), method=value("Bound"), mode=value("Mode");
    const invalid=design==="invalid";
    const pick=m=>summary.series.findIndex(s=>s.policy===policy&&s.design===design&&
      s.percent===Number(value("Size"))&&s.method===m);
    const p=pick(method), s=summary.series[p], total=s.trials;
    index.disabled=invalid;
    if(invalid)index.value=1;
    const row=trials.series[p][Number(index.value)-1];
    const get=k=>row[trials.fields.indexOf(k)];
    write("riskIndex",index.value+" из "+total);
    const prefix=s.prefix?"Сначала "+s.prefix+" по приоритету. ":"";
    const base=design==="all"?"":" Одинаковые баллы у всех моделей не влияют на эти решения.";
    write("riskFrame",invalid?"Нарушение условий. Задания взяты с конца списка приоритетов. Формула для случайного отбора здесь не даёт гарантии.":prefix+
      "Случайно выбрано "+number(s.budget-s.prefix)+" из "+number(s.population)+"."+base);
    byId("riskFrame").classList.toggle("alert",invalid);
    write("riskHits",get("sample_hits")+get("prefix_hits")+" из "+number(s.budget));
    byId("riskHits").title="По приоритету "+get("prefix_hits")+", в остальной части "+get("sample_hits");
    write("riskLimit",number(get("cap")));
    write("riskStatus",invalid?"Формальный результат без гарантии":"Подтверждено сравнений при риске до 5%");
    write("riskCount",get(mode)+" из "+summary.pairs);
    byId("riskCount").className="value "+(invalid?"alert":"ink");
    const miss=get("cap_miss"), errors=get(mode+"_errors");
    truth.className="caption "+(miss||errors||invalid?"alert":"ink");
    write("riskActual","Осталось "+get("remaining")+" в проверяемой группе. "+
      (miss?"Общая граница занижена на "+(get("remaining")-get("cap"))+". ":"Общая граница выдержана. ")+
      (get("side_miss")?"Нарушена граница для направления. ":"")+
      "Ошибочных подтверждений — "+errors+" из "+get(mode)+".");
    const check=demo.risk.crosscheck[p], changed=check.changed_from_no_review[mode];
    write("riskChanged",invalid?"Результаты этого контроля исключены из основного сравнения.":
      (changed?"Полная проверка изменила исходный вывод для "+changed+" пар. "+
      (check.total_certified_among_changed[mode]===0?"Во всех 128 выборках эти пары остались открытыми.":""):
      "Полная проверка сохранила все исходные результаты в этом режиме."));
    write("riskAverage",invalid?"Неслучайный контроль":"В среднем за 128 выборок");
    const vals=["global","joint"].map((m,i)=>{
      const j=pick(m), avg=summary.series[j].sum[mode]/total;
      const id=i?"riskJoint":"riskGlobal";
      write(id,fmt(avg));
      byId(id+"Bar").style.width=100*avg/summary.pairs+"%";
      return avg;
    });
    const d=vals[1]-vals[0], winners=[0,0,0];
    const a=trials.series[pick("global")],b=trials.series[pick("joint")], field=trials.fields.indexOf(mode);
    a.forEach((v,i)=>winners[1+Math.sign(b[i][field]-v[field])]++);
    write("riskDelta",invalid?"Эти числа нельзя использовать для подтверждения выводов.":
      (d?"Второй метод подтверждает в среднем на "+fmt(Math.abs(d))+(d<0?" меньше. ":" больше. "):"Средние совпадают. ")+
      "Выигрышей — "+winners[2]+", ничьих — "+winners[1]+", проигрышей — "+winners[0]+".");
    write("riskFails",invalid?"Откройте оставшиеся метки и проверьте границу.":
      "Для выбранного метода общая граница оказалась занижена в "+s.sum.cap_miss+
      " из 128 выборок. Ошибочные подтверждения встретились в "+s.sum[mode+"_miss"]+" из 128.");
  }
  reveal.addEventListener("click",()=>open(truth.hidden));
  document.querySelectorAll("#sampling select, #sampling input").forEach(element=>
    element.addEventListener("input",update));
  update();
  const rows=demo.risk.followup.cases, choose=byId("focusPair");
  const changed=rows.filter(row=>row.original!==row.final);
  rows.forEach((r,i)=>choose.add(new Option("Пара "+(r.pair+1)+" · "+(i+1)+" из "+rows.length,String(i))));
  const typical=rows.findIndex(r=>r.targeted===demo.risk.followup.median.targeted);
  choose.selectedIndex=typical;
  let cursor=0;
  function focusPair(){
    const row=rows[choose.selectedIndex];
    write("focusNames",row.models.map(i=>demo.risk_names[i]).join(" и "));
    write("focusTarget",number(row.targeted));
    write("focusIndex",number(row.index));
    write("focusAll",number(row.all));
    const decision=["различие незначимо","различие значимо"];
    write("focusDecision","До проверки "+decision[row.original]+". После проверки "+decision[row.final]+".");
    const delta=row.index-row.targeted;
    write("focusCost","Вместе с первой выборкой — "+number(283+row.targeted)+" из 5 653. "+
      (delta===0?"Оба порядка потребовали одинакового числа проверок.":
        "По сравнению с порядком по номеру потребовалось на "+number(Math.abs(delta))+
        (delta>0?" меньше.":" больше.")));
  }
  choose.addEventListener("change",focusPair);
  byId("focusChange").addEventListener("click",()=>{
    choose.selectedIndex=rows.indexOf(changed[cursor++%changed.length]);
    focusPair();
  });
  focusPair();
})();
