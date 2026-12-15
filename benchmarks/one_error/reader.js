(()=>{
"use strict";
const el=k=>document.getElementById("gr"+k),put=(k,v)=>{el(k).textContent=v;};
const data=JSON.parse(atob(el("Data").textContent));
const create=(node,tag,text,cls="")=>{
  const x=document.createElement(tag);x.className=cls;x.textContent=text;node.append(x);return x;
};
const yes=new Set(data.slots);
const buttons=[];
let votes=false,slot=1,focus=1;
const active=()=>votes?data.votes[slot]:data.hist[el("Fault").value];
const stages={ask:"Ответ",confirm:"Повтор",decide:"Разрешение расхождения",repair:"Уточнение",read:"Чтение",margin:"Запас в один голос",repeat:"Повторное чтение"};
function refresh(){
  const d=active(),f=Number(el("Fault").value),twice=!votes&&f===-2;
  el("Keys").setAttribute("aria-pressed",String(!votes));
  el("Votes").setAttribute("aria-pressed",String(votes));
  el("VotePanel").hidden=!votes;el("Scenario").hidden=votes;
  el("After").classList.toggle("grBad",twice);el("Final").classList.toggle("grBad",twice);
  put("Final",twice?"Две ошибки · гарантия нарушена":"После проверки");
  put("Initial","По первым ответам");
  el("Trail").replaceChildren();
  const details=el("Steps");details.replaceChildren();details.scrollTop=0;
  if(votes){
    put("Over","ChaosNLI · SNLI · Группа разработки 67");
    put("Case","51 голос против 49");
    put("Setup","В группе из девяти примеров для рейтинга важен только первый. Сохраняем его, если старую метку поддержали больше 50 из 100 голосов.");
    put("Source","Число голосов взято из архива. Их порядок смоделирован. Группа выбрана для демонстрации после расчётов.");
    buttons.forEach((b,i)=>{b.setAttribute("aria-pressed",String(i+1===slot));b.tabIndex=i+1===focus?0:-1;});
    put("Before",d.first?"Четыре модели впереди":"Пять моделей делят первое место");
    put("After","Четыре модели впереди");
    put("Outcome",!slot?"Искажения нет. При таком узком перевесе нужно перепроверить все 51 запись в пользу ключа.":d.conflict?"При повторном чтении голоса № "+slot+" обнаружено расхождение. Третье чтение подтверждает исходный голос за ключ. Пример остаётся в тесте.":"Голос № "+slot+" ошибочно записан за ключ. Даже если убрать один голос из 52, большинство сохраняется.");
    put("Cost","Всего чтений — "+d.rows.length);
    const terms=[["read","Сразу"],["margin","Для запаса"],["repeat","Повторно"],["decide","Для сверки"]];
    for(const [phase,name] of terms){
      const n=d.stages.filter(k=>k===phase).length;
      if(n)create(el("Trail"),"span",name+" · "+n,phase==="decide"?"grFixed":"");
    }
    put("How","Избиратели могут расходиться во мнениях как угодно. Ограничение относится к ошибкам при чтении записанных голосов.");
  }else{
    put("Over","MMLU-ProX · Здоровье · Китайский язык");
    put("Case","Вопрос № 6192");
    put("Setup","В архиве у Llama 8B — 201 верный ответ, у Gemma 4B — 200. Если заменить F на G только в этом вопросе, их баллы поменяются местами.");
    put("Source","Проверяем сценарий, где все исходные ключи сохранены. В двух версиях исходного теста буква действительно изменилась. Перенос правки на переводы условный.");
    const winner=gap=>gap===0?"Ничья":gap<0?"Лидирует Llama 8B":"Лидирует Gemma 4B";
    put("Before",winner(d.first));put("After",winner(d.last));
    put("Outcome",twice?"Обе записи ошибочно подтверждают замену. Программа не видит расхождения и называет неверного лидера.":d.conflict?"Для № "+d.conflict+" получены разные решения. Третий ответ подтверждает, что нужно оставить исходный ключ. Итог совпадает с исходным рейтингом.":"Расхождений нет. Из 13 исторических замен достаточно проверить два вопроса и повторно подтвердить оба ответа.");
    put("Cost","Получено ответов — "+d.rows.length);
    const shown=d.rows.map(([k,v],i)=>[k,v,i]).filter(([k])=>k===(d.conflict||"6192"));
    for(const [k,v,i] of shown)create(el("Trail"),"span","№ "+k+" · "+(v?"заменить":"оставить"),v?"grWrong":d.stages[i]==="decide"?"grFixed":"");
    put("How","Гарантия действует при одной ошибке за весь сеанс. Два одинаково неверных ответа могут остаться незамеченными.");
  }
  for(const [i,r] of d.rows.entries()){
    const v=r[r.length-1],name=votes?"голос № "+r[1]:"вопрос № "+r[0];
    const issue=votes?v!==yes.has(r[1]):v;
    const result=votes?(v?"за ключ":"против ключа"):(v?"заменить":"оставить");
    create(details,"div",(i+1)+". "+stages[d.stages[i]]+" · "+name+" · "+result+(issue?" · добавлена ошибка":""));
  }
  put("Caption","Файлы содержат один сценарий. Команда повторно проверит порядок записей и вычислит рейтинг. Сами ответы и соблюдение ограничения на ошибки требуют доверенного источника.");
  put("Command","reprocheck order-session "+(votes?"--ballots 100":"--one-error")+" --panel panel.json --session session.json");
}
for(let i=1;i<=100;i++){
  const b=create(el("Grid"),"button",i,yes.has(i)?"grYes":"");
  b.type="button";b.setAttribute("aria-label","Голос № "+i+(yes.has(i)?", за ключ":", против ключа"));
  b.onclick=()=>{focus=i;slot=slot===i?0:i;refresh();};
  b.onkeydown=e=>{
    const map={ArrowRight:i+1,ArrowLeft:i-1,ArrowUp:i-10,ArrowDown:i+10,Home:1,End:100};
    if(!Object.hasOwn(map,e.key))return;
    e.preventDefault();focus=Math.min(100,Math.max(1,map[e.key]));
    buttons.forEach((x,j)=>{x.tabIndex=j+1===focus?0:-1;});
    buttons[focus-1].focus();
  };
  buttons.push(b);
}
el("Clear").onclick=()=>{slot=0;refresh();};
el("Keys").onclick=()=>{votes=false;refresh();};
el("Votes").onclick=()=>{votes=true;refresh();};
el("Fault").onchange=refresh;
function download(name,obj){
  const u=URL.createObjectURL(new Blob([JSON.stringify(obj)+"\n"],{type:"application/json"}));
  const a=document.createElement("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),15000);
}
el("Panel").onclick=()=>download("panel.json",data.panels[Number(votes)]);
el("Save").onclick=()=>{
  const panel_sha256=data.hashes[Number(votes)],rows=active().rows;
  download("session.json",votes?{ballots:100,panel_sha256,readings:rows,schema:"reprocheck.ballots.v1"}:{panel_sha256,replies:rows,schema:"reprocheck.one-error.v1"});
};
function risk(){
  const scores=data.risk[el("Split").value][el("Size").value],bars=el("Bars");
  const pct=v=>(Number(v)*100).toFixed(2).replace(".",",")+"%";
  bars.replaceChildren();
  for(const [name,method] of [["Без перепроверки","plain"],["Каждый ответ перепроверяется","double"],["Повтор только нужных ответов","protected"],["Чтение по номерам до гарантии",null]]){
    const val=method?scores[method].all[2]:0;
    const row=create(bars,"div","");create(row,"span",name);create(row,"b",pct(val));create(row,"i","").style.width=100*Number(val)+"%";
  }
  put("Risk","При выборочном повторе более одного ответа расходится с полным подсчётом в "+pct(scores.protected.all[1])+" случаев. Чтение по номерам даёт нулевую ошибку при соблюдении гарантии, но требует другого количества голосов.");
}
el("Split").onchange=risk;el("Size").onchange=risk;
risk();refresh();
})();
