(() => {
  "use strict";
  const el=id=>document.getElementById("wt"+id), put=(id,x)=>{el(id).textContent=x;};
  const d=JSON.parse(atob(el("Data").textContent));
  const check=x=>{if (!x) throw new Error("whole-test mismatch");};
  const zeros=n=>Array(n).fill(0n);
  function frac(s) {
    const [a,b=1n]=String(s).split("/").map(BigInt);
    check(b>0n);
    return [a,b];
  }
  function gcd(a,b){while(b) [a,b]=[b,a%b];return a;}
  const scale=xs=>xs.reduce((v,x)=>{const b=frac(x)[1];return v/gcd(v,b)*b;},1n);
  function int(x,den){
    const [a,b]=frac(x);
    check(den%b===0n);
    return a*(den/b);
  }
  function equal(num,den,v){const [a,b]=frac(v);check(a*den===b*num);}
  function number(s){const [a,b]=frac(s);return Number(10000000000000n*a/b)/1e13;}
  const percent=x=>(100*x).toFixed(2).replace(".",",")+" %";
  const pp=x=>(x<0?"−":x>0?"+":"")+(100*Math.abs(x)).toFixed(2).replace(".",",")+" п. п.";
  const mean=(list,fn)=>list.reduce((s,x)=>s+fn(x),0)/list.length;
  const mod=(i,k)=>((i%k)+k)%k;
  function calc(pair,mode="main") {
    const rows=[];
    for(const [name,t] of Object.entries(d.forecasts[pair])){
      const [a,b]=d.scores[name].hits[pair];
      let size=0;
      for(let i=0;i<t.first.length;i++) size+=Number(t.first[i]!==t.second[i]);
      const g=Math.abs(a-b), odd=size%2, code=mode+"/"+odd, rule=d.profiles[code];
      check(size===t.d && g<=size && g%2===odd && t.first.length===t.second.length);
      const active=size>=rule.m+2;
      check(t.selected[mode]===(active?code:null));
      const k=rule.reference.period, r=mod((size-g)/2-Math.floor(size/2),k);
      const newP=active?rule.protected.p[Math.min(8,Math.floor(g/2))]:"0";
      const baseP=active && r>odd?rule.reference.periods[k].scale:"0";
      const period=17+odd;
      const residue=g%(2*period);
      const cycleP=active?d.challenge.channels[odd].p[Math.floor(Math.min(residue,2*period-residue)/2)]:"0";
      const record=d.reference[pair][mode].tasks[name];
      check(record.d===size && record.g===g && record.active===active);
      check(record.values[0]===newP && record.values[1]===baseP && record.values[2]==="0");
      rows.push({name,a,b,t,g,size,active,newP,baseP,cycleP,p:number(newP),reference:number(baseP),challenge:number(cycleP)});
    }
    const den=scale(rows.flatMap(u=>[u.newP,u.baseP,u.cycleP]));
    const total=k=>rows.reduce((s,u)=>s+int(u[k],den),0n);
    const m=den*BigInt(rows.length);
    equal(total("newP"),m,d.reference[pair][mode].macro[0]);
    equal(total("baseP"),m,d.reference[pair][mode].macro[1]);
    equal(total("newP")-total("baseP"),m,d.reference[pair][mode].delta);
    if(mode==="main") {
      const result=d.challenge.stats[pair];
      equal(total("cycleP"),m,result.cycle);
      const diffs=rows.map(u=>int(u.newP,den)-int(u.baseP,den)).sort((x,y)=>x<y?1:x>y?-1:0);
      let sum=total("newP")-total("baseP");
      diffs.forEach((v,i)=>{equal(sum,den*BigInt(rows.length-i),result.paired_worst[i]);sum-=v;});
    }
    return rows;
  }
  function likelihood(rule,cycle=false) {
    const odd=rule.parity, m=rule.m, q=BigInt(rule.q), channel=cycle ? d.challenge.channels[odd] : rule.protected;
    const unit=scale([...channel.p,channel.lower,channel.upper]);
    const ps=channel.p.map(v=>int(v,unit)), L=int(channel.lower,unit), U=int(channel.upper,unit);
    const peak=ps.reduce((a,b)=>a>b?a:b);
    check(ps[0]===0n && ps.every(v=>v>=0n && v<=unit));
    check(L>=0n && U<=unit && 5n*L>=4n*U && 5n*U-4n*L<=unit);
    const base=100n*(q**BigInt(m));
    for(let h=0;h<=m;h++){
      let w=[1n];
      for(let i=0;i<m;i++) {
        const a=i<h?q-1n:1n, a2=zeros(w.length+1);
        w.forEach((v,s)=>{a2[s]+=(q-a)*v;a2[s+1]+=a*v;});
        w=a2;
      }
      const k=17+odd;
      for(let j=cycle?0:-10;j<=(cycle?k-1:m+10);j++){
        let weighted=0n;
        w.forEach((v,s)=>{
          let g=Math.abs(2*(s-j)-odd);
          if(cycle) g=Math.abs((g+k)%(2*k)-k);
          weighted+=v*ps[Math.min(8,Math.floor(g/2))];
        });
        check(99n*weighted>=L*base && 99n*weighted+peak*(base/100n)<=U*base);
      }
    }
  }
  let current=[], pair, rival;
  function show() {
    pair=el("Pair").value;
    rival=el("Rival").value;
    const extra=rival==="challenge";
    current=calc(pair).map(u=>({...u,other:u[rival],diff:u.p-u[rival]}));
    const a=mean(current,u=>u.p), b=mean(current,u=>u.other);
    put("Name",extra?"Усиленное правило":"Базовое правило");
    put("Heading","Ожидаемая доля подтверждений");
    put("Old",percent(b));put("New",percent(a));
    el("BarNew").style.width=a*100+"%";
    el("BarOld").style.width=b*100+"%";
    put("Delta",pp(a-b));
    el("Outcome").dataset.sign=a<b?"loss":"gain";
    put("Conclusion",extra?(a<b?"Усиленное правило лучше на этой паре.":"Новое правило лучше на этой паре.")+" Сравнение добавлено после опыта.":"Цель достигнута на обеих парах. До опыта требовался прирост хотя бы на 2 п. п. для каждой.");
    put("Detail","Выигрыши — "+current.filter(u=>u.diff>0).length+", проигрыши — "+current.filter(u=>u.diff<0).length+", равенства — "+current.filter(u=>u.diff===0).length+".");
    put("Summary","Реальный разрыв достиг двух баллов в "+current.filter(u=>u.g>=2).length+" задачах из "+current.length+". В "+current.filter(u=>!u.active).length+" из "+current.length+" задач оказалось меньше 18 расхождений между моделями. В этих случаях судья всегда молчит.");
    el("Task").replaceChildren(...current.map(u=>new Option(u.name,u.name)));
    el("Trim").value="0";
    el("Strip").replaceChildren(...current.map(u=>{
      const col=document.createElement("span"), bar=document.createElement("i");
      bar.style.height=Math.abs(u.diff)*50+"%";
      bar.style.background=u.diff<0?"#a73721":u.diff>0?"#155e4b":"#73796f";
      bar.style[u.diff>0?"bottom":"top"]="50%";
      col.append(bar);
      return col;
    }));
    task();sensitivity();
  }
  function selected(){return current[el("Task").selectedIndex];}
  function task() {
    const u=selected();
    Array.from(el("Strip").children).forEach((v,i)=>{v.dataset.selected=String(current[i]===u);});
    put("Record",u.t.first.length+" строк, расхождений — "+u.size+". Счёт моделей "+u.a+" и "+u.b+". Разрыв — "+u.g+". "+(u.active?
      "Шанс подтверждения по новому правилу "+percent(u.p)+", по выбранному для сравнения "+percent(u.other)+". Разница "+pp(u.diff)+".":
      "Меньше 18 расхождений. Оба правила всегда воздерживаются."));
  }
  function extreme(which){
    const best=current.reduce((u,v)=>which*u.diff>which*v.diff?u:v);
    el("Task").value=best.name;
    task();
  }
  function sensitivity(){
    const n=Number(el("Trim").value);
    const ordered=[...current].sort((a,b)=>b.diff-a.diff);
    const diff=mean(ordered.slice(n),u=>u.diff);
    put("N",String(n));
    put("Sensitivity","Осталось задач — "+(current.length-n)+". Разница "+pp(diff)+". "+(rival==="reference"?
      "Для падения ниже 2 п. п. достаточно убрать "+d.challenge.stats[pair].first_miss+" самых выгодных задач.":"Сравнение добавлено после исходного опыта."));
  }
  function limits(){
    const odd=Number(el("Parity").value), rule=d.profiles["main/"+odd], p=rule.protected;
    put("Band","При указанных допущениях частота подтверждений лежит между "+percent(number(p.lower))+" и "+percent(number(p.upper))+". Ниже показаны шансы при каждом возможном разрыве.");
    el("Grid").replaceChildren(...p.p.map((x,j)=>{
      const box=document.createElement("div"), val=document.createElement("b"), bar=document.createElement("i");
      val.textContent=(100*number(x)).toFixed(1).replace(".",",")+" %";
      bar.style.width=number(x)*100+"%";
      box.append("Δ "+(2*j+odd)+(j===8?"+":""),val,bar);
      return box;
    }));
    put("Radius","Допустимая доля произвольных исходов в этом опыте — 1 %. Если разрешить больше "+(100*number(rule.margin.critical)).toFixed(3).replace(".",",")+" % (округлённый предел), даже после перенастройки таблицы с восемью шансами в этой схеме возможен только отказ.");
  }
  el("Pair").onchange=el("Rival").onchange=show;
  el("Loss").onclick=()=>{el("Pair").value="transfer";el("Rival").value="challenge";show();};
  el("Reset").onclick=()=>{el("Pair").value="repeat";el("Rival").value="reference";show();};
  el("Task").onchange=task;
  el("Worst").onclick=()=>extreme(-1);
  el("Best").onclick=()=>extreme(1);
  el("Trim").oninput=sensitivity;
  el("Parity").onchange=limits;
  el("Details").onclick=()=>{el("Limits").open=true;};
  el("Export").onclick=()=>{
    const u=selected();
    const text=JSON.stringify({models:d.pairs[pair],rows:Array.from(u.t.first,(v,j)=>v+u.t.second[j])})+"\n";
    const url=URL.createObjectURL(new Blob([text],{type:"application/json"}));
    const a=document.createElement("a");
    a.href=url;a.download="whole-"+pair+"-"+u.name+".json";
    a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
  };
  el("Check").onclick=()=>{
    try{
      for(const mode of ["main","smaller","example"]){
        for(const id of ["repeat","transfer"]) calc(id,mode);
        for(const i of [0,1]){
          const rule=d.profiles[mode+"/"+i];
          likelihood(rule);
          if(mode==="main") likelihood(rule,true);
        }
      }
      put("Status","Проверены 82 сравнения моделей в трёх режимах, дополнительные правила и 8 интервалов. Точные средние и границы совпали.");
    } catch (_) {put("Status","Расхождение. Проверка не пройдена.");}
  };
  show();limits();
})();
