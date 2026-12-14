(() => {
  "use strict";
  const el = id => document.getElementById("wn" + id);
  const set = (id, s) => { el(id).textContent = s; };
  const value = id => el(id).value;
  const {data, panels, models} = JSON.parse(atob(el("Data").textContent));
  const names = Object.keys(data);
  const unit = 20n ** 106n * 2n ** 38n, all = unit * 1000000n;
  const low = (x,y) => x < y ? x : y;
  function next(p, a, b) {
    const u = a * p, v = (all - p - unit) * b;
    if(u % b || v % a) throw Error("lattice");
    return low(all, low(u/b + unit, all - v/a));
  }
  const d = Array.from({length:107}, () => Array(39).fill(all));
  d[0][0] = 0n;
  for(let i=0; i<107; i++) for(let j=0; j<39; j++){
    if(i) d[i][j]=next(d[i-1][j],5n,4n);
    if(j) d[i][j]=low(d[i][j],next(d[i][j-1],2n,1n));
  }
  const ratio = p => Number(p)/Number(all);
  const parse = s => {const [a,b=1n] = s.split("/").map(BigInt);return [a,b];};
  const match = (s,p) => {const [a,b]=parse(s);return a*all===b*p;};
  const dec = s => {const [a,b]=parse(s);return Number(a*10n**18n/b)/1e18;};
  const num = (x, n=2) => x.toFixed(n).replace(".",",");
  const fmt = x => x>0 && x<.0001 ? "<0,01 %" : x<1 && x>.9999 ? ">99,99 %" : num(x*100)+" %";
  const sign = x => (x>0?"+":"")+num(x*100,3)+" п. п.";
  const sum = xs => xs.reduce((a,b)=>a+b,0);
  function compute(rows, groups, hits, b) {
    const scores=rows[0].map((_,i)=>sum(hits.map(r=>r[i])));
    const w=scores.indexOf(Math.max(...scores));
    if(scores.some((s,i)=>i!==w && s===scores[w])) return {p:0n,pure:0n,radius:0,w:-1,scores};
    let p=all,pure=all,radius=hits.length;
    scores.forEach((score,v)=>{
      if(v===w) return;
      const loss=hits.map(r=>r[w]-r[v]);
      rows.forEach((r,i)=>{ if(r[w]!==r[v]) loss[groups[i]]++; });
      loss.sort((a,b)=>b-a);
      let k=0,gap=scores[w]-score;
      while(true){
        if(k>=b || gap<=0) {
          const i=Math.max(0,Math.ceil(gap/2)),j=Math.max(0,k-b);
          const cap=d[Math.min(106,i)][Math.min(38,j)];
          p=low(p,cap);
          if(i*j===0) pure=low(pure,cap);
        }
        if(gap<=0) break;
        if(k>=loss.length) throw Error("inconsistent score");
        gap-=loss[k++];
      }
      radius=Math.min(radius,k);
    });
    return {p,pure,radius,w,scores};
  }
  const cases={};
  function trial(name, panel, mode) {
    const item=data[name], cols=panels[panel], key=panel+"-"+mode;
    const rows=item.rows.map(r=>cols.map(i=>r[i]));
    const [kind,b]=mode.split("-");
    const order=item.order.slice();
    if(kind==="stress") order.sort((x,y)=>{
      for(let i=0;i<3;i++){const t=rows[x][i]-rows[y][i];if(t)return t;}
      return 0;
    });
    const groups=Array(rows.length);
    order.forEach((i,j)=>groups[i]=Math.floor(j/8));
    const names=cols.map(i=>models[i]), hits=item.hits[panel][kind];
    const result=compute(rows,groups,hits,+b), ref=item.results[key];
    if(!match(ref.exact,result.p) || !match(ref.separate,result.pure) ||
        ref.radius!==result.radius || (names[result.w]??null)!==ref.leader ||
        String(result.scores)!==String(ref.hits)) throw Error("mismatch "+name);
    return {name,rows,groups,models:names,ref,b:+b,...result};
  }
  const chosen = () => trial(value("Task"),value("Panel"),value("Mode"));
  const current = () => cases[value("Panel")+"-"+value("Mode")];
  function ceiling({rows,groups,b},k){
    const hits=Array.from({length:Math.ceil(rows.length/8)},()=>[0,0,0]);
    rows.forEach((row,i)=>row.forEach((x,v)=>{hits[groups[i]][v]+=Number(x===row[k]);}));
    const cap=compute(rows,groups,hits,b);
    return cap.w===k?cap.p:0n;
  }
  function inspect(){
    const item=chosen(), {name,rows,groups,b,scores,models,w,ref}=item;
    const table=document.createElement("table");
    const line=(values,header=false)=>{
      const tr=table.insertRow();
      values.forEach((value,i)=>{
        const cell=header||!i?document.createElement("th"):document.createElement("td");
        if(header || !i)cell.scope=header?"col":"row";
        cell.textContent=value;tr.append(cell);
      });
    };
    line(["Модель","Баллы","Предел"],true);
    models.forEach((model,k)=>{
      line([model,scores[k],fmt(ratio(ceiling(item,k)))]);
    });
    el("Table").replaceChildren(table);
    set("Info",name+" · строк "+rows.length+" · групп "+(Math.max(...groups)+1)+". В файле только прогнозы и номера групп.");
    set("Detail",w<0?"Ничья за первое место. Судья всегда молчит.":
      "Лидер — "+models[w]+". Минимум групп, где нужно изменить ответы для потери лидерства, — "+item.radius+". Вероятность назвать лидера — "+fmt(ratio(item.p))+".");
    const path=ref.limiting?.order;
    const msg=item.pure>item.p?"Две отдельные проверки разрешили бы "+fmt(ratio(item.pure))+". Это слишком много. ":"";
    set("Limit",msg+(path?"Путь до границы публикации против "+ref.limiting.rival+" включает правки строк ("+(path.split("R").length-1)+") и групп ("+(path.split("B").length-1)+").":item.radius===1&&b?"Одна группа может изменить итог.":""));
  }
  function show(){
    const a=current(), n=a.length;
    const [p,u,s]=["exact","simple","strong"].map(key=>sum(a.map(t=>t[key]))/n);
    const count=a.filter(t=>t.exact>0).length;
    const gain=a.map(t=>t.exact-t.simple);
    const min=(sum(gain)-Math.max(...gain))/(n-1);
    const limited=a.filter(t=>t.mixed).length;
    const stress=value("Mode")==="stress-1", primary=value("Mode")==="hash-1";
    set("Groups",(stress?"Строки с похожими прогнозами собраны вместе.":"Порядок строк задан хешем до открытия ответов.")+" Группы смоделированы. Последняя может быть короче восьми строк. В каждом режиме защищены и строка, и вся группа.");
    set("Mean",fmt(p));
    el("Bars").replaceChildren();
    [["Совместное",p],["Взвешенное",s],["Простое",u]].forEach(([label,x])=>{
      const row=document.createElement("div");row.className="wnBar";
      const name=document.createElement("span");name.textContent=label;
      const bar=document.createElement("div"), fill=document.createElement("i");
      fill.style.width=(x*100)+"%";bar.append(fill);bar.setAttribute("aria-hidden","true");
      const number=document.createElement("b");number.textContent=fmt(x);
      row.append(name,bar,number);el("Bars").append(row);
    });
    set("Compare","Выигрыш над взвешенным правилом "+sign(p-s)+", над простым "+sign(p-u));
    for(const t of a){
      if(t.low===undefined){
        const x=trial(t.name,value("Panel"),value("Mode"));
        t.low=x.models.every((_,k)=>ceiling(x,k)*100n<all);
      }
    }
    const low=a.filter(t=>t.low).length;
    el("Low").disabled=!low;
    set("Before","В "+low+" из "+n+" задач шанс назвать победителя ниже 1 % при любом ключе.");
    set("Decision","Эту границу дают одни прогнозы. С реальными ответами судья может назвать лидера хотя бы иногда в "+count+" задачах.");
    set("Sensitivity",(primary?"Цель — выиграть у простого правила 2 п. п. Если убрать одну самую выгодную задачу, останется "+sign(min)+" ":"Это дополнительный опыт. ")+"Задач, где две отдельные проверки завышают вероятность, — "+limited+".");
    el("Math").querySelector("code").textContent="reprocheck order-winner --panel panel.json --corrections "+value("Mode").slice(-1);
    inspect();
  }
  function toy(){
    const k=+value("Step");
    const changes=[[],[6],[6,7],[6,7,0,1,2],[6,7,0,1,2,3,4,5]][k];
    const gs=[0,0,0,1,1,1,2,3,4,5,6,7,8,9,10];
    const hits=Array.from({length:11},()=>[0,0,0]);
    const dots=Array.from({length:11},()=>document.createElement("span"));
    gs.forEach((g,i)=>{
      const x=Number(changes.includes(i)); hits[g][x]++;
      const dot=document.createElement("i");dot.textContent=x?"B":"A";dot.className=x?"wnB":"";
      dots[g].append(dot);
    });
    el("Dots").replaceChildren(...dots);
    const x=compute(gs.map(()=>[0,1,2]),gs,hits,1);
    const per=p=>String(Number(p*10000n/unit)/10000).replace(".",",");
    set("Story",["Исходный ключ. Все 15 ответов совпадают с A.","Изменён один ответ в седьмой строке.","Изменён ещё один ответ в восьмой строке.","Переписана первая группа. Для смены лидера достаточно ещё одной группы.","Исправлена вторая группа. Теперь лидирует B."][k]);
    set("Score","Шаг "+k+" из 4 · A — "+x.scores[0]+" · B — "+x.scores[1]+" · C — 0");
    set("Truth","Совместный предел для A на миллион розыгрышей — "+per(x.w===0?x.p:0n)+".");
    set("Wrong","При раздельной проверке — "+per(x.w===0?x.pure:0n)+".");
  }
  try{
    for(const name of names) el("Task").add(new Option(name,name));
    el("Task").value="Traffic_violations";
    for(const panel in panels) for(const mode of ["hash-1","hash-0","stress-1"]){
      cases[panel+"-"+mode]=names.map(name=>{
        const x=trial(name,panel,mode);
        return {name,exact:ratio(x.p),simple:dec(x.ref.controls[0]),strong:Math.max(...x.ref.controls.map(dec)),mixed:x.pure>x.p,excess:ratio(x.pure-x.p),tie:x.w===-1};
      });
    }
    for(const id of ["Panel","Mode"])el(id).addEventListener("change",show);
    el("Task").addEventListener("change",inspect);
    el("Low").onclick=()=>{el("Task").value=current().find(x=>x.low).name;inspect();};
    el("Tie").onclick=()=>{el("Task").value=current().find(x=>x.tie).name;inspect();};
    el("Mixed").onclick=()=>{el("Task").value=current().reduce((a,x)=>x.excess>a.excess?x:a).name;inspect();};
    el("Download").onclick=()=>{
      const {groups,models,rows}=chosen();
      const url=URL.createObjectURL(new Blob([JSON.stringify({groups,models,rows})+"\n"],{type:"application/json"}));
      const a=document.createElement("a");a.href=url;a.download="panel.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1500);
    };
    el("Step").addEventListener("input",toy);
    show();toy();
    set("Check","Пересчитаны 222 варианта. Вероятности и расстояния до потери лидерства совпали с сохранёнными результатами. Показатели сравнения взяты из проверяемого отчёта.");
  }catch(error){
    set("Mean","Ошибка");
    set("Check","Расчёт не прошёл проверку. Используйте исходный архив.");
    el("Math").open=true;throw error;
  }
})();
