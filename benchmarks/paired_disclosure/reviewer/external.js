"use strict";
(function(){
  const data=demo.external;
  const budget=byId("auditBudget"), method=byId("auditMethod"), metric=byId("auditMetric");
  const cap=byId("auditCap"), actual=byId("actualCap");
  const order=["impact","consensus","influence","discordance","random"];
  const names=["Согласие и влияние","Согласие","Влияние","Разногласия","Случайно · 32 порядка"];
  const explain={
    impact:"Чаще проверяем вопросы, где модели согласны между собой вопреки ключу, а балл может повлиять на близкие сравнения.",
    consensus:"Сначала проверяем вопросы, где больше моделей выбрали один и тот же ответ вопреки ключу.",
    influence:"Выше поднимаются вопросы, по которым расходятся оценки моделей вблизи порога значимости.",
    discordance:"Сначала проверяем вопросы с наибольшим числом пар, в которых балл получила только одна модель."
  };
  const labels={
    gap_error:"Меньше — точнее. Складываем абсолютные отклонения от разниц числа верных ответов после полной проверки по всем 861 парам.",
    hits:"Больше — лучше. Сколько из 106 заданий с неверным ключом удалось найти в пределах бюджета.",
    captured_events:"Больше — лучше. Для каждого найденного задания считаем пары, где балл получила только одна модель. Одна пара может учитываться несколько раз."
  };
  const format=value=>value.toLocaleString("ru-RU",{maximumFractionDigits:1});
  const row=()=>data.primary[method.value][Number(budget.value)];
  function showCap(){
    const k=Number(cap.value);
    const bound=data.protected[method.value][Number(budget.value)][k];
    write("capNumber",k);
    write("auditStable",bound+" из 861");
    const left=106-row().hits;
    write("auditLimit","По внешней разметке осталось исключить "+left+". "+
      (k<left?"Выбранная граница меньше этого числа. Гарантия условна.":"Граница покрывает этот остаток.")+
      " Учитываются отдельные тесты без поправки.");
  }
  function render(){
    const current=row(), idx=Number(budget.value);
    const percent=data.percent[idx]+"%";
    write("auditPercent",percent);
    document.querySelectorAll("#external .budgetLabels span").forEach((el,i)=>el.classList.toggle("active",i===idx));
    budget.setAttribute("aria-valuetext",percent+" · "+current.budget+" заданий");
    write("auditReviewed",format(current.budget)+" из 5 653");
    write("auditFound",current.hits+" из 106");
    write("auditHow",explain[method.value]);
    write("auditVerdict","Расхождений с полной проверкой — "+current.individual.errors+" из 861. "+
      "С поправкой Холма — "+current.holm.errors+".");
    const key=metric.value;
    write("auditMeaning",labels[key]);
    const values=order.map(name=>(name==="random"?data.random:data.primary[name])[idx][key]);
    const maximum=key==="hits"?106:key==="captured_events"?14472:3300;
    const box=byId("auditBars");
    box.replaceChildren();
    values.forEach((v,i)=>{
      const el=document.createElement("div");
      el.className="method"+(order[i]===method.value?" selected":"");
      const head=document.createElement("div");
      head.className="row";
      const name=document.createElement("span"), number=document.createElement("span");
      name.textContent=names[i]; number.textContent=format(v);
      head.append(name,number);
      const track=document.createElement("div");
      track.className="track"; track.setAttribute("aria-hidden","true");
      const fill=document.createElement("i");
      fill.style.width=(v/maximum*100)+"%";
      track.append(fill); el.append(head,track); box.append(el);
    });
    const base=byId("auditBase");
    base.className="output";
    if(key==="gap_error"){
      const diff=current.gap_error-data.primary.impact[0].gap_error;
      base.classList.add(diff>0?"alert":"ink");
      base.textContent=diff===0?"Как без проверки — 2 838.":
        "Без проверки — 2 838. При выбранном способе ошибка "+(diff>0?"выше":"ниже")+" на "+format(Math.abs(diff))+".";
    } else {
      base.textContent=key==="hits"?"Экспертные метки раскрываются после выбора порядка.":"При полной проверке получится 14 472 случая по всем 106 заданиям.";
    }
    const wasFull=cap.disabled;
    cap.max=String(Math.min(106,5653-current.budget));
    if(wasFull && current.budget!==5653) cap.value="10";
    cap.disabled=actual.disabled=idx===data.percent.length-1;
    showCap();
  }
  budget.oninput=render;
  method.onchange=render;
  metric.onchange=render;
  cap.oninput=showCap;
  actual.onclick=()=>{cap.value=String(106-row().hits); showCap();};
  render();
})();
