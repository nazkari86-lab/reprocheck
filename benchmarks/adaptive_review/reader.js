(()=>{
"use strict";
const el=k=>document.getElementById("ar"+k);
const put=(k,v)=>{el(k).textContent=v;};
const add=(parent,tag,txt,cls="")=>{
  const x=document.createElement(tag); x.className=cls; x.textContent=txt; parent.append(x); return x;
};
const check=v=>{if(!v)throw Error("review replay");};
const {panel,edits,plans,forecast,bounds,flags}=JSON.parse(atob(el("Data").textContent));
const models=["Aya 8B","Gemma 4B","Llama 8B","Phi-4 mini"];
const subjects={business:"Бизнес",physics:"Физика",engineering:"Инженерия",chemistry:"Химия",math:"Математика",health:"Здоровье","*":"Все предметы"};
const languages={"*":"все языки",zh:"китайский",sw:"суахили",es:"испанский"};
const modes={adaptive:"По предыдущим ответам",priority:"Очередь с пропусками",minimax:"Для худшего случая"};
const source=new Map();
for(const [name,rows] of Object.entries(panel.subjects)) for(const [k,y] of rows) source.set(k,[name,y]);
const sessions=new Map();
const key=(p,m)=>[p.panel_sha256,p.percent,m].join("|");
const selection=()=>{
  const name=el("Panel").value,rate=parseInt(el("Rate").value,10),mode=el("Mode").value;
  const plan=plans[name][rate],id=key(plan,mode);
  if(!sessions.has(id))sessions.set(id,[]);
  return {name,rate,mode,plan,answers:sessions.get(id)};
};
const receipt=(plan,mode,answers)=>({decisions:answers,panel_sha256:plan.panel_sha256,percent:plan.percent,policy:mode});
function next(plan,mode,answers){
  let i=0;
  for(const part of plan.components){
    const tree=part.trees[mode];
    let v=tree.length-1;
    while(v){
      const [id,left,right]=tree[v];
      if(i===answers.length)return id;
      const pair=answers[i++];
      check(Array.isArray(pair)&&pair.length===2&&pair[0]===id&&typeof pair[1]==="boolean");
      v=pair[1]?right:left;
    }
  }
  check(i===answers.length);return null;
}
const fmt=x=>x.toLocaleString("ru-RU",{maximumFractionDigits:3});
function smallest(plan,taken){
  const retained=[];
  for(const part of plan.components){
    const pool=part.ids.flat().sort(),ids=pool.filter(k=>taken.has(k));
    const events=plan.events.filter(e=>pool.some(k=>Object.hasOwn(e.shifts,k)));
    function enough(chosen){
      const keep=new Set(chosen);
      return events.every(e=>{
        let low=e.gap,high=e.gap;
        for(const [k,d] of Object.entries(e.shifts)){
          if(keep.has(k)){if(taken.get(k)){low+=d;high+=d;}}
          else{low+=Math.min(d,0);high+=Math.max(d,0);}
        }
        return Math.sign(low)===Math.sign(high);
      });
    }
    function search(start,count,selected){
      if(!count)return enough(selected)?selected:null;
      for(let i=start;i<=ids.length-count;i++){
        const answer=search(i+1,count-1,[...selected,ids[i]]);
        if(answer)return answer;
      }
      return null;
    }
    let best=null;
    for(let k=0;k<=ids.length&&!best;k++)best=search(0,k,[]);
    check(best!==null);
    for(const k of best)retained.push([k,taken.get(k)]);
  }
  return {panel_sha256:plan.panel_sha256,retained};
}
function draw(){
  const {name,plan,mode,rate,answers}=selection();
  const id=next(plan,mode,answers);
  const actions=new Map(name==="primary"?panel.edits:edits);
  const taken=new Map(answers);
  el("Pairs").replaceChildren();
  let uncertain=0;
  for(const e of plan.events){
    const [a,b]=e.pair;
    let gaps=new Set([e.gap]);
    for(const [k,d] of Object.entries(e.shifts)){
      if(taken.has(k)){if(taken.get(k))gaps=new Set([...gaps].map(x=>x+d));}
      else gaps=new Set([...gaps,...[...gaps].map(x=>x+d)]);
    }
    const signs=new Set([...gaps].map(Math.sign));
    const row=add(el("Pairs"),"div","");
    const caption=add(row,"div",subjects[e.subject]+" · "+languages[e.language]);
    add(caption,"span",models[a]+" и "+models[b]);
    const winner=signs.has(0)?"Ничья":models[signs.has(1)?a:b]+" выше";
    const label=signs.size===1?winner:Object.hasOwn(e.shifts,id)?"Текущий вопрос":"Ещё не ясно";
    if(signs.size>1)uncertain++;
    add(row,"b",label,signs.size===1?"":"wait");
  }
  check((uncertain===0)===(id===null));
  put("Count",(plan.comparisons-uncertain)+" из "+plan.comparisons);
  el("Decision").hidden=!id;
  el("ProofPane").hidden=!!id;
  if(!id){
    const proof=smallest(plan,taken);
    put("Small","Запрошено решений — "+answers.length+". Минимум из этой истории — "+proof.retained.length+". Оставляем вопросы № "+proof.retained.map(r=>r[0]).join(", ")+".");
    el("Proof").onclick=()=>download("proof.json",proof);
  }else el("Proof").onclick=null;
  if(id){
    const [subject,old]=source.get(id),alt=actions.get(id);
    put("Step","Шаг "+(answers.length+1)+" · "+(subjects[subject]||subject));
    put("Title","Вопрос № "+id);
    put("Action",(alt==="~"?"Исключить вопрос с ключом "+old:"Заменить ключ "+old+" на "+alt)+" для всех моделей на шести языках?");
    put("Apply",alt==="~"?"Исключить":"Заменить на "+alt);
    put("Note","Осталось неопределённых сравнений — "+uncertain+". Выберите любой сценарий. Фактическую верность ключа здесь установить нельзя.");
  }else{
    put("Step","Проверка завершена");
    put("Title","Порядок установлен");
    put("Action","Можно пропустить ещё "+(plan.fixed-answers.length)+" из "+plan.fixed+" вопросов исходной очереди. Точные баллы могут измениться.");
    put("Note","Все "+plan.comparisons+" исходов зафиксированы после "+answers.length+" решений. Остальные правки можно принять или отклонить в любой комбинации.");
  }
  put("Paid","Принято решений — "+answers.length+". Без пропусков потребовалось бы "+plan.fixed+".");
  el("Track").replaceChildren();
  for(let i=0;i<plan.fixed;i++)add(el("Track"),"i","",i<answers.length?"asked":!id?"free":i===answers.length?"current":"");
  el("Undo").disabled=el("Reset").disabled=!answers.length;
  put("Source",(name==="primary"?"Из 50 предложений стороннего аудита на порядок могут повлиять 21.":"Переносим 13 реальных замен из исходного теста в переводы. На порядок могут повлиять пять.")+" Вероятность вверху нужна только для выбора очереди.");
  put("Decisions",answers.length?answers.map(([k,v])=>"№ "+k+" · "+(v?"принять":"оставить")).join(" / "):"Решений пока нет.");
  put("Model","В расчёте каждая правка принимается независимо с вероятностью "+rate+"%. Один проверенный вопрос стоит одну единицу. Это условная модель решений.");
  el("Bars").replaceChildren();
  for(const [m,title] of Object.entries(modes)){
    const cost=plan.costs[m][rate],val=Number(cost.total)/Number(cost.denominator);
    const row=add(el("Bars"),"div","");
    add(row,"span",title);add(row,"b",fmt(val));add(row,"i","").style.width=100*val/plan.fixed+"%";
  }
  const c=plan.costs[mode][rate];
  put("Stress","Для выбранного порядка при сохранении всех ключей потребуется "+c.keep+" решений, при принятии всех правок — "+c.apply+". Даже лучшему порядку в худшем случае потребуется "+plan.worst+".");
  return id;
}
for(const k of ["Panel","Mode","Rate"])el(k).onchange=()=>{put("Status","");draw();};
for(const [k,b] of [["Keep",false],["Apply",true]])el(k).onclick=()=>{
  const {plan,mode,answers}=selection(),id=next(plan,mode,answers);
  if(!id)return;
  answers.push([id,b]);put("Status","");
  if(!draw())el("Title").focus({preventScroll:true});
};
el("Undo").onclick=()=>{const a=selection().answers;a.pop();draw();put("Status","");if(!a.length)el("Keep").focus({preventScroll:true});};
el("Reset").onclick=()=>{selection().answers.length=0;draw();put("Status","");el("Keep").focus({preventScroll:true});};
const canonical=obj=>JSON.stringify(obj)+"\n";
function download(filename,value){
  const url=URL.createObjectURL(new Blob([canonical(value)],{type:"application/json"}));
  const link=document.createElement("a");link.href=url;link.download=filename;link.click();
  setTimeout(()=>URL.revokeObjectURL(url),15000);
}
el("Save").onclick=()=>{const {plan,mode,answers}=selection();download("decisions.json",receipt(plan,mode,answers));};
el("DataFile").onclick=()=>download("panel.json",{...panel,edits:selection().name==="primary"?panel.edits:edits});
el("Load").onchange=async()=>{
  const input=el("Load"),file=input.files[0];if(!file)return;
  input.value="";
  try{
    check(file.size<=128000);
    const raw=await file.text(),obj=JSON.parse(raw),m=obj.policy,answers=obj.decisions;
    const name=Object.keys(plans).find(k=>plans[k]["50"].panel_sha256===obj.panel_sha256);
    check(name&&[25,50,75].includes(obj.percent)&&Object.hasOwn(modes,m)&&Array.isArray(answers));
    const plan=plans[name][obj.percent];
    check(answers.length<=plan.fixed&&canonical(receipt(plan,m,answers)).trim()===raw.trim());
    next(plan,m,answers);
    const slot=key(plan,m),before=sessions.get(slot);
    if(before?.length&&canonical(before)!==canonical(answers)&&!confirm("Заменить историю для этих настроек?")){put("Status","Загрузка отменена.");return;}
    sessions.set(slot,answers);
    el("Panel").value=name;el("Mode").value=m;el("Rate").value=obj.percent+"%";
    draw();put("Status","История восстановлена. Решений — "+answers.length+".");
  }catch{put("Status","Файл отклонён. Проверьте формат, набор данных, вероятность и порядок решений.");}
};
function example(){
  const tag=el("Corpus").value,i=Number(el("Batch").value);
  const [a,b,l,h,u,v]=bounds.blocks[tag][i];
  const row=forecast[tag][i],bits=flags[tag][i];
  put("Example","Примеров в группе — "+bits.length+". На исход хотя бы одной пары могут повлиять "+row.fixed+". Знак «−» означает исключение, «+» — сохранение.");
  el("Trace").replaceChildren();
  for(const [mode,cost] of [["adaptive",a],["priority",b]]){
    const path=[];
    for(const tree of row[mode]){
      let j=tree.length-1;
      while(j){const [x,left,right]=tree[j];path.push(Number(x));j=bits[x]?right:left;}
    }
    check(path.length===cost);
    add(el("Trace"),"b",modes[mode]+" · "+cost);
    for(const x of path)add(el("Trace"),"span",(x+1)+(bits[x]?" −":" +"),bits[x]?"cut":"");
  }
  const range=(x,y)=>x===y?String(x):x+"–"+y;
  put("Range","Если по-разному выбирать между порядками с одинаковой минимальной средней стоимостью, получится "+range(l,h)+" и "+range(u,v)+" запросов соответственно. "+(h<u?"Выигрыш сохраняется всегда.":l===h&&l===u&&l===v?"В этой группе всегда ничья.":"Результат зависит от выбора порядка."));
}
function options(index){
  const field=el("Batch");field.replaceChildren();
  const rows=bounds.blocks[el("Corpus").value];
  rows.forEach(([a,b],i)=>add(field,"option","№ "+(i+1)+" · "+a+" против "+b).value=i);
  field.value=index;example();
}
el("Corpus").onchange=()=>options(0);el("Batch").onchange=example;
options(38);draw();
})();
