(()=>{
  "use strict";
  const el=id=>document.getElementById("tr"+id);
  const value=id=>el(id).value;
  const set=(id,t)=>{el(id).textContent=t;};
  const {panels,subjects,forms,omit}=JSON.parse(atob(el("Data").textContent));
  const names=["Aya 8B","Gemma 4B","Llama 8B","Phi-4 mini"];
  const language={en:"английский",ru:"русский",es:"испанский",ar:"арабский",zh:"китайский",sw:"суахили"};
  const published="published";
  const assert=(test,msg)=>{if(!test)throw Error(msg);};
  const group=sub=>sub==="transfer"||subjects.transfer.includes(sub)?"transfer":"primary";
  function build(sub,mode){
    const part=group(sub), source=forms[part];
    const keys=sub===part?subjects[part]:[sub];
    const base=panels[keys[0]], omitLang=Object.hasOwn(language,mode);
    const languages=base.languages.filter(l=>l!==mode);
    const cols=languages.map(l=>base.languages.indexOf(l));
    const items=keys.flatMap(k=>panels[k].items.map(([i,y,rows,choices])=>[i,y,cols.map(j=>rows[j]),choices]));
    const lookup=new Map(items.map(r=>[r[0],r]));
    let revised=0;
    if(!omitLang)for(const k of keys)for(const [idx,j,i,p] of source.edits[k][mode]){
      const row=lookup.get(idx)[2],old=row[j];
      row[j]=old.slice(0,i)+p+old.slice(i+1);
      revised++;
    }
    const ref=omitLang?omit[(sub==="primary"?"all":sub)+"/"+mode]:source.decisions[sub][mode];
    const hits=names.map((_,i)=>items.reduce((a,r)=>a+r[2].filter(s=>s[i]===r[1]).length,0));
    const top=hits.map((n,i)=>i).filter(i=>hits[i]===Math.max(...hits));
    assert(String(hits)===String(ref.hits)&&String(top)===String(ref.top)&&items.length===ref.n,"inconsistent scores");
    return {panel:{items,languages,models:base.models},lookup,ref,hits,top,revised,omitLang,base:source.decisions[sub].published};
  }
  function replay(view,entry,setting){
    const [w,v]=entry.direction, {q,d,example}=setting;
    const cols=view.panel.languages;
    const log=[], assigned=new Map(), local=new Set();
    let a=view.hits[w], b=view.hits[v];
    const step=(rows,j,old,y)=>{
      const r=rows[j];
      a+=Number(r[w]===y)-Number(r[w]===old);
      b+=Number(r[v]===y)-Number(r[v]===old);
    };
    const save=text=>log.push({a,b,text});
    save(a===b?"В этой паре уже ничья.":"Показаны баллы до исправлений.");
    for(const [id,y] of example.shared){
      const [,key,rows]=view.lookup.get(id);
      assert(view.lookup.get(id)[3].includes(y)&&!assigned.has(id)&&key!==y&&/^[A-J]$/.test(y),"duplicate source edit");
      assigned.set(id,y);
      cols.forEach((_,j)=>step(rows,j,key,y));
      save("Вопрос "+id+". Во всех версиях "+key+" → "+y+".");
    }
    for(const [id,l,y] of example.local){
      const [,key,rows]=view.lookup.get(id), old=assigned.get(id)??key, j=cols.indexOf(l);
      assert(j>=0&&view.lookup.get(id)[3].includes(y)&&old!==y&&!local.has(id+l)&&/^[A-J]$/.test(y),"invalid override");
      local.add(id+l);step(rows,j,old,y);
      save("Вопрос "+id+", "+language[l]+". Изменена одна версия "+old+" → "+y+".");
    }
    assert(assigned.size===q&&local.size===entry.curve[q]&&local.size<=d&&
      (q===0||entry.curve[q-1]>d)&&a-b===example.margin_after&&a<=b,"inconsistent witness");
    return log;
  }
  let view,trail,pair;
  function paint(){
    const k=Number(value("Move")),{a,b,text}=trail[k], [w,v]=pair.direction;
    set("Diff","Шаг "+k+" из "+(trail.length-1)+" · "+names[w]+" — "+a+" · "+names[v]+" — "+b);
    set("Step",text+" "+(a>b?"Преимущество — "+(a-b)+".":a===b?"Баллы равны.":"Впереди "+names[v]+"."));
    el("Next").disabled=el("End").disabled=k===trail.length-1;
    el("Back").disabled=k===0;
    el("Move").disabled=trail.length===1;
  }
  function audit(){
    pair=view.ref.pairs[value("Pair")];
    const scenario=pair.settings[view.omitLang?0:+value("Rate")];
    const {q,loose,d,example}=scenario;
    const [w,v]=pair.direction;
    const b=view.ref.b;
    set("Budget","Разрешено до "+d+" локальных правок. Для сравнения общий лимит в 1 % составляет "+b+" вопросов.");
    set("Bound",pair.margin?names[w]+" опережает "+names[v]+" на "+pair.margin+".":"Баллы уже равны.");
    set("Explain",q>0?"Минимум общих исправлений — "+q+". При таком числе достаточно ещё "+example.local.length+" локальных. Если общих на одно меньше, потребуется "+pair.curve[q-1]+" локальных.":pair.margin?"Общие исправления не нужны. Достаточно локальных правок — "+example.local.length+".":"Для потери единоличного лидерства правки не требуются.");
    set("Alternative","Если разрешить отдельную букву на каждом языке при исправлении вопроса, таких вопросов потребуется "+loose+"."+(q>b&&loose<=b?" Из-за этого при лимите "+b+" вывод о победителе пары изменится.":""));
    trail=replay(view,pair,scenario);
    el("Move").max=String(trail.length-1);el("Move").value="0";paint();
    set("Cmd","reprocheck order-translations --panel translations.json --common "+b+" --local "+d);
  }
  function display(){
    const sub=value("Subject");
    const primary=group(sub)==="primary";
    el("Leave").disabled=!primary;
    if(!primary&&Object.hasOwn(language,value("Rule")))el("Rule").value=published;
    const mode=value("Rule");
    view=build(sub,mode);
    const {panel,hits,top,base,ref,revised,omitLang}=view;
    const n=panel.items.length*panel.languages.length;
    set("Size","Вопросов — "+panel.items.length+". Языков — "+panel.languages.length+". У каждой модели "+n+" ответов.");
    set("State",top.length===1?"Первое место":"Ничья за первое место");
    set("First",top.map(i=>names[i]).join(" и "));
    const order=names.map((_,i)=>i).sort((a,b)=>hits[b]-hits[a]);
    el("Bars").replaceChildren();
    for(const i of order){
      const row=document.createElement("div");row.className="trBar"+(top.includes(i)?" trTop":"");
      const title=document.createElement("span");title.textContent=names[i];
      const bar=document.createElement("div"),fill=document.createElement("i");
      fill.style.width=(100*hits[i]/n)+"%";bar.append(fill);bar.setAttribute("aria-hidden","true");
      const score=document.createElement("b");score.textContent=hits[i];
      row.append(title,bar,score);el("Bars").append(row);
    }
    const delta=hits.map((x,i)=>x-base.hits[i]);
    set("Note",omitLang?"Исключён язык — "+language[mode]+". По остальным ответам сохранено исходное правило.":mode===published?"Один балл за совпадение с ключом. Полная длина шкалы равна числу ответов модели.":"Изменено оценок — "+revised+". "+names[top[0]]+" получает "+(delta[top[0]]>0?"+":"")+delta[top[0]]+" к исходному результату.");
    set("Result",mode===published?(top.length>1?"Две модели получили по "+hits[top[0]]+" баллов.":"Отрыв от второго места — "+(hits[order[0]]-hits[order[1]])+"."):
       String(top)===String(base.top)?"Первое место сохранили те же участники.":"Первое место изменилось. По исходному правилу в лидерах — "+base.top.map(i=>names[i]).join(" и ")+".");
    set("Try",mode===published?"Изменить правило подсчёта":"Вернуть исходную оценку");
    for(const opt of el("Rate").options)opt.disabled=omitLang&&opt.value!=="1";
    if(omitLang)el("Rate").value="1";
    el("Pair").value=order.slice(0,2).sort().join("");
    assert(ref.hits.length===4,"missing model");
    audit();
  }
  function showCase(){
    el("Subject").value="computer_science";el("Rule").value=published;el("Rate").value="1";display();
    el("Pair").value="03";audit();
    el("Audit").open=true;
    el("Audit").querySelector("summary").focus();
    el("Audit").scrollIntoView({block:"start"});
  }
  try{
    for(let i=0;i<4;i++)for(let j=i+1;j<4;j++)el("Pair").add(new Option(names[i]+" и "+names[j],""+i+j));
    let count=0;
    for(const [part,subjectsHere] of Object.entries(subjects)){
      for(const sub of [...subjectsHere,part]){
        const choices=["published","flex","space","boundary",...(part==="primary"?Object.keys(language):[])];
        for(const rule of choices){
          const current=build(sub,rule);
          for(const entry of Object.values(current.ref.pairs))for(const setting of entry.settings){
            replay(current,entry,setting);count++;
          }
        }
      }
    }
    assert(count===756,"case count");
    for(const id of ["Subject","Rule"])el(id).onchange=display;
    for(const id of ["Pair","Rate"])el(id).onchange=audit;
    el("Try").onclick=()=>{el("Rule").value=value("Rule")===published?"flex":published;display();};
    el("Case").onclick=showCase;
    el("Extra").onclick=()=>{
      el("Subject").value="transfer";el("Rule").value="flex";display();
      el("Subject").focus();el("Heading").scrollIntoView();
    };
    el("Move").oninput=paint;
    for(const id of ["Next","End","Back"])el(id).onclick=()=>{
      el("Move").value=id==="Next"?String(+value("Move")+1):id==="End"?el("Move").max:"0";
      paint();
    };
    el("Save").onclick=()=>{
      const url=URL.createObjectURL(new Blob([JSON.stringify(view.panel)+"\n"],{type:"application/json"}));
      const link=document.createElement("a");link.href=url;link.download="translations.json";link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1500);
    };
    display();
    set("Status","Браузер пересчитал баллы и применил "+count+" наборов правок. Каждая буква есть среди вариантов. Расчёт границ доступен в исходниках.");
  }catch(e){
    set("First","Ошибка проверки");
    set("Status","Нарушена согласованность данных. Откройте исходный архив.");
    el("Methods").open=true;
    throw e;
  }
})();
