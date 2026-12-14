"use strict";
(() => {
  const el = id => document.getElementById("lv"+id);
  const put = (id,text) => { el(id).textContent = text; };
  const on = (id,fn) => el(id).addEventListener("click",fn);
  const {fixtures,online,bounds,sensitivity} = demo.live;
  const check = (ok,why) => { if(!ok) throw new Error(why); };
  const bits = (s,n) => {
    const x=BigInt(s).toString(2).padStart(n,"0");
    return Uint8Array.from(x.split("").reverse(),Number);
  };
  function rank(values,k) {
    const ids=Array.from(values.keys()).sort((i,j)=>values[j]-values[i]||i-j);
    const groups=[];
    for(let n=0;n<ids.length;n++){
      if(!n || values[ids[n]]!==values[ids[n-1]]) {
        if(n>=k) break;
        groups.push([]);
      }
      groups.at(-1).push(ids[n]);
    }
    return groups;
  }
  // Only public scores and the decisions already entered reach this routine.
  function assess(input,k,trail) {
    const {cols,ids}=input, n=ids.length;
    const seen=new Uint8Array(n);
    for(const [i,drop] of trail) seen[i]=1+drop;
    const hits=cols.map(col=>col.reduce((t,v,i)=>t+(seen[i]===2?0:v),0));
    const order=rank(hits,k), claims=[];
    for(const [t,g] of order.entries()) {
      if(t) claims.push([order[t-1][0],g[0],1]);
      for(const j of g.slice(1)) claims.push([g[0],j,0],[j,g[0],0]);
    }
    const winners=new Set(order.flat());
    for(let j=0;j<cols.length;j++) if(!winners.has(j)) claims.push([order.at(-1)[0],j,1]);
    const weights=new Int32Array(n);
    let issue=null,pending=0;
    for(const [a,b,target] of claims) {
      const gap=hits[a]-hits[b], pos=[];
      for(let i=0;i<n;i++) if(!seen[i] && cols[a][i]>cols[b][i]) pos.push(i);
      const low=gap-pos.length;
      if(low>=target) continue;
      const w=1+Math.floor(1000/(1+gap-target));
      for(const i of pos) weights[i]+=w;
      pending++;
      if(issue===null) {
        const alt=rank(cols.map((col,j)=>hits[j]-pos.reduce((v,i)=>v+col[i],0)),k);
        issue={a,b,low,alt,extra:pos.length};
      }
    }
    const next=issue?weights.indexOf(Math.max(...weights)):-1;
    return {order,issue,pending,next};
  }

  let selected,trace,problem,flags,active;
  const human = (names,g) => g.map(j=>names[j]).join(" / ");
  const listNames = (names,groups) => groups.map(g=>human(names,g)).join(" → ");
  function setup() {
    const group=el("Group").value, policy=el("Policy").value;
    const k=Number(el("Top").value),f=fixtures[group];
    selected=group+"-"+policy+"-"+k;
    active=online[selected];
    trace=active.paths.pivot;
    const cut=demo.live.costs[selected];
    put("Saved","Алгоритм проверил "+cut.steps+" задач. Для подтверждения результата достаточно показать "+cut.upper+
      ". Это минимум среди уже проверенных задач. При доступе ко всей разметке минимум равен "+bounds.hindsight[selected].lower+".");
    put("Proof","");
    problem={ids:f.ids,names:f.models.map(m=>m.slice(m.indexOf("_")+1)),cols:f.columns.map(c=>bits(c,f.ids.length))};
    flags=bits(f[policy],f.ids.length);
    const raw=problem.cols.map(col=>col.reduce((n,x)=>n+x,0));
    const clean=problem.cols.map(col=>col.reduce((n,x,i)=>n+(flags[i]?0:x),0));
    const kept=f.ids.length-flags.reduce((n,x)=>n+x,0);
    const [a,b]=group==="later"?[55,62]:[29,9];
    const relation=(x,y)=>x===y?"вровень с":x>y?"впереди":"позади";
    put("Switch","До отбора "+problem.names[a]+" "+relation(raw[a],raw[b])+" "+problem.names[b]+
      " ("+raw[a]+" и "+raw[b]+"). После отбора у них "+clean[a]+" и "+clean[b]+" верных ответов. "+
      (clean[b]>clean[a]?"Вторая модель обошла первую.":clean[b]===clean[a]?"Модели сравнялись.":"Первая модель сохранила преимущество."));
    const pair=el("BeforeAfter");
    pair.replaceChildren();
    for(const [hits,total,caption] of [[raw,f.ids.length,"До отбора"],[clean,kept,"После отбора"]]){
      const box=document.createElement("div"),title=document.createElement("small");
      title.textContent=caption+" · задач "+total;
      box.append(title);
      let position=1;
      for(const tier of rank(hits,5)){
        for(const j of tier){
          const line=document.createElement("div"),mark=document.createElement("b");
          line.className="line"+([a,b].includes(j)?" diff":"");
          mark.textContent=position+".";
          line.append(mark,problem.names[j]+" · "+hits[j]);
          box.append(line);
        }
        position+=tier.length;
      }
      pair.append(box);
    }
    el("Step").max=trace.length;
    el("Step").value=Math.max(0,trace.length-1);
    const chart=el("Chart"), c=active.costs;
    chart.replaceChildren();
    const low=bounds.hindsight[selected];
    for(const [label,v] of [
      ["Минимум при известной разметке",low.lower===low.upper?low.lower:low.lower+"–"+low.upper],
      ["ReproCheck",c.pivot],["Равные веса",c.equal],["Фиксированная очередь",c.static],
      ["По разногласию",c.spread],["Случайно · медиана 32 запусков",active.random_median]]) {
      const row=document.createElement("div"), name=document.createElement("span"),num=document.createElement("b");
      row.className="row";
      name.textContent=label;
      num.textContent=v.toLocaleString("ru-RU");
      row.append(name,num);
      const meter=document.createElement("div"), length=document.createElement("i");
      meter.className=label==="ReproCheck"?"meter primary":"meter";
      length.style.width=(parseFloat(v)/f.ids.length*100)+"%";
      meter.append(length);
      chart.append(row,meter);
    }
    const diff=c.equal-c.pivot;
    put("Result",diff>0?"По сравнению с равными весами ReproCheck сократил число проверок на "+diff+".":
      diff<0?"Равные веса оказались выгоднее. ReproCheck потребовалось ещё "+(-diff)+" проверок.":"Оба способа потребовали одинакового числа проверок.");
    const runs=sensitivity[group].full.win_tie_loss;
    put("Sensitivity",k===5 && policy==="unchanged"?
      "При перестановке задач и моделей ReproCheck опередил равные веса в "+runs[0][0]+" из 32 повторов, фиксированную очередь — в "+runs[1][0]+" из 32. Это повторы на тех же данных.":"");
    render();
  }
  function render() {
    const t=Number(el("Step").value), k=Number(el("Top").value);
    const trail=trace.slice(0,t).map(i=>[i,flags[i]]);
    const state=assess(problem,k,trail),issue=state.issue;
    const {ids,names}=problem;
    check((t===trace.length && !issue) || (t<trace.length && state.next===trace[t]),"Расхождение двух реализаций");
    const marks=new Uint8Array(ids.length);
    for(const [i,drop] of trail) marks[i]=1+drop;
    const deleted=trail.filter(x=>x[1]).length;
    put("Progress",t+" / 1 000");
    put("Share",(t/10).toLocaleString("ru-RU")+"%");
    const grid=el("Cells"),ctx=grid.getContext("2d");
    ctx.clearRect(0,0,grid.width,grid.height);
    for(let i=0;i<marks.length;i++) {
      const x=i%50*16, y=Math.floor(i/50)*16;
      ctx.fillStyle=["#d6d6c9","#155e4b","#a9341d"][marks[i]];
      ctx.fillRect(x+1,y+1,13,13);
      if(i===state.next) {
        ctx.strokeStyle="#142720";ctx.lineWidth=4;
        ctx.strokeRect(x+2,y+2,11,11);
      }
    }
    const legend="Зелёные · оставлено "+(t-deleted)+". Красные · исключено "+deleted+". Серые · осталось "+(ids.length-t)+".";
    put("Legend",legend);
    grid.setAttribute("aria-label",legend);
    el("Next").disabled=!issue;
    el("Reset").disabled=!t;
    put("Event",(t?"Задача №"+(ids[trace[t-1]]+1)+(flags[trace[t-1]]?" исключена. ":" оставлена. "):"")+
      (issue?"Следующая — №"+(ids[state.next]+1)+" в исходном тесте.":"Проверки можно завершить."));
    put("Tag",issue?"Если сохранить все оставшиеся задачи":"При любом наборе оставшихся решений");
    put("Title",issue?"Возможны разные результаты":"Порядок доказан");
    el("Title").className=issue?"alert":"ink";
    put("Text",issue?"Осталось недоказанных сравнений · "+state.pending+".":
      "Ни одно сочетание решений по оставшимся задачам не изменит указанные места.");
    const leaders=el("Leaders");
    leaders.replaceChildren();
    let place=1;
    state.order.forEach(g=>{
      const line=document.createElement("div"), number=document.createElement("b");
      const other=issue&&issue.alt.find(a=>a.includes(g[0]));
      const changed=issue && (!other || JSON.stringify(g)!==JSON.stringify(other) ||
        issue.alt.flat().indexOf(g[0])!==place-1);
      line.className="line"+(changed?" diff":"");
      number.textContent=g.length===1?String(place):place+"–"+(place+g.length-1);
      line.append(number,human(names,g));
      leaders.append(line);
      place+=g.length;
    });
    if(issue) {
      const idx=state.order.findIndex((g,i)=>JSON.stringify(g)!==JSON.stringify(issue.alt[i]));
      const at=state.order.slice(0,idx).flat().length+1;
      put("Other","Другой допустимый результат на месте "+at+" — "+
          (issue.alt[idx]?human(names,issue.alt[idx]):"изменение границы группы")+
          ". Он получится, если исключить ещё "+issue.extra+" из непроверенных задач, а остальные оставить.");
    } else {
      put("Other","Потребовалось проверок · "+t+". По остальным "+(ids.length-t)+" задачам решения для этого вывода не нужны.");
    }
    el("Other").className="output "+(issue?"alert":"ink");
  }
  for(const id of ["Group","Top","Policy"]) el(id).addEventListener("change",setup);
  el("Step").addEventListener("input",render);
  on("Next",()=>{el("Step").stepUp(); render();});
  on("Back",()=>{el("Step").value=trace.length-1;render();});
  on("Reset",()=>{el("Step").value=0;render();});
  on("Verify",()=>{
    const compact=demo.live.trimmed[selected].opened;
    const evidence=compact.map(i=>[i,flags[i]]);
    const state=assess(problem,Number(el("Top").value),evidence);
    const ok=compact.every(i=>trace.includes(i)) && !state.issue && JSON.stringify(state.order)===JSON.stringify(active.order);
    put("Proof",ok?"Порядок подтверждён. Проверка использовала только "+compact.length+" решений. Исключено из журнала · "+
      (trace.length-compact.length)+".":"Набор не подтверждает порядок.");
    el("Proof").className=ok?"output ink":"output alert";
  });
  setup();

  // Plain UTF-8 CSV. Double-quoted fields and embedded commas are supported.
  async function csv(file) {
    check(file && file.size && file.size<=12*1024*1024,"Выберите непустой CSV до 12 МБ.");
    const s=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
    let field="",row=[],quoted=false,closed=false;
    const rows=[];
    for(let i=0;i<s.length;i++) {
      const c=s[i];
      if(quoted) {
        if(c!=='"') field+=c;
        else if(s[i+1]==='"'){field+='"';i++;}
        else {quoted=false;closed=true;}
      } else if(c==="," || c==="\n" || c==="\r") {
        row.push(field); field="";closed=false;
        check(row.length<=66,"Слишком много столбцов.");
        if(c!==","){
          if(c==="\r" && s[i+1]==="\n")i++;
          rows.push(row);row=[];
          check(rows.length<=10001,"Слишком много строк.");
        }
      } else if(c==='"') {
        check(!field && !closed,"Ошибка кавычек в CSV.");quoted=true;
      } else {
        check(!closed,"Лишние символы после кавычек.");field+=c;
      }
    }
    check(!quoted,"Не закрыты кавычки в CSV.");
    if(field || row.length || closed) rows.push([...row,field]);
    check(rows.length>0 && rows.length<=10001,"Недопустимый размер таблицы.");
    return rows;
  }
  let own=null, history=[],top=0,choice=-1,revision=0;
  const pristine=()=>{
    revision++;own=null;history=[];choice=-1;
    el("Buttons").hidden=true;
    put("Upload","Ожидается таблица баллов.");
    put("Names","");put("Ask","");
  };
  function display() {
    const x=assess(own,top,history);
    choice=x.next;
    el("Buttons").hidden=false;
    el("Keep").disabled=el("Drop").disabled=!x.issue;
    el("Save").disabled=el("Undo").disabled=!history.length;
    put("Upload",(x.issue?"Проверка продолжается":"Порядок доказан")+" · "+history.length+" из "+own.ids.length);
    el("Upload").className="output "+(x.issue?"alert":"ink");
    put("Ask",x.issue?"Проверьте задание с item_id "+own.ids[choice]+". Решение применяется ко всем моделям.":"Больше решений не требуется.");
    put("Names",(x.issue?"При сохранении остальных задач — ":"Подтверждённые места — ")+listNames(own.names,x.order)+
      (x.issue?". Возможен и другой порядок — "+listNames(own.names,x.issue.alt):"")+".");
  }
  for(const id of ["File","Prior","K"]) el(id).addEventListener(id==="K"?"input":"change",pristine);
  on("Read",async()=>{
    pristine();
    const ticket=revision;
    try {
      const [head,...rows]=await csv(el("File").files[0]);
      const previous=el("Prior").files[0],k=Number(el("K").value);
      const known=previous?await csv(previous):null;
      if(ticket!==revision)return;
      check(head && head[0]==="item_id" && head[1]==="batch" && head.length>=4 && head.length<=66 &&
        new Set(head).size===head.length && head.every(x=>x.length && x.trim()===x) && rows.length,
        "Нужен заголовок item_id,batch с названиями от 2 до 64 моделей и строки баллов.");
      check(Number.isInteger(k) && k>=1 && k<=head.length-2,"Укажите число мест от 1 до числа моделей.");
      const map=new Map(),batches=new Set();
      rows.forEach((r,i)=>{
        check(r.length===head.length && r[0] && r[1] && r[0].trim()===r[0] && r[1].trim()===r[1] &&
          !map.has(r[0]) && r.slice(2).every(x=>x==="0"||x==="1"),
          "Проверьте идентификатор, группу и баллы в записи "+(i+1)+".");
        map.set(r[0],i);batches.add(r[1]);
      });
      check(batches.size<=256,"Допустимо до 256 групп.");
      const ids=Array.from(map.keys()), names=head.slice(2), init=[];
      if(known) {
        const labels=known.shift();
        check(labels.length===2&&labels[0]==="item_id"&&labels[1]==="exclude","Нужен файл решений item_id,exclude.");
        for(const r of known) {
          check(r.length===2 && map.has(r[0]) && (r[1]==="0" || r[1]==="1"),"Неизвестная задача, повтор или некорректное решение.");
          init.push([map.get(r[0]),Number(r[1])]);map.delete(r[0]);
        }
      }
      own={ids,names,cols:names.map((_,j)=>Uint8Array.from(rows,r=>Number(r[j+2])))};
      history=init;top=k;display();
    } catch(err) {
      if(ticket===revision){pristine();put("Upload",err.message);el("Upload").className="output alert";}
    }
  });
  for(const [id,value] of [["Keep",0],["Drop",1]]) on(id,()=>{
    if(own && choice>=0){ history.push([choice,value]);display(); }
  });
  on("Undo",()=>{if(own&&history.length){history.pop();display();}});
  on("Save",()=>{
    if(!own || !history.length)return;
    const lines=history.map(([i,b])=>'"'+own.ids[i].replaceAll('"','""')+'",'+b);
    const url=URL.createObjectURL(new Blob(["item_id,exclude\n"+lines.join("\n")+"\n"],{type:"text/csv;charset=utf-8"}));
    const a=document.createElement("a");
    a.href=url;a.download="reviewed.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  pristine();
})();
