(()=>{
  "use strict";
  const el=k=>document.getElementById("er"+k);
  const put=(k,s)=>{el(k).textContent=s;};
  const check=x=>{if(!x)throw Error("errata replay mismatch");};
  try{
    const {panel,report,controls,audit}=JSON.parse(atob(el("Data").textContent));
    const names=["Aya 8B","Gemma 4B","Llama 8B","Phi-4 mini"];
    const subs={business:"Бизнес",physics:"Физика",engineering:"Инженерия",chemistry:"Химия",math:"Математика","*":"Все предметы"};
    const lng={"*":"все языки",zh:"китайский",sw:"суахили",es:"испанский"};
    const actions=new Map(panel.edits),issues=new Map(audit.filter(x=>x.action).map(x=>[x.id,x]));
    const alone=new Set(report.alone),all=new Map(controls.latest.edits);
    const from=Object.values(panel.subjects).flat(),index=new Map(from.map(x=>[x[0],x]));
    const type=id=>alone.has(id)?"alone":Object.hasOwn(report.required,id)?"joint":"safe";
    const essential=Object.keys(report.required);
    const keys=["alone","joint","safe"].flatMap(t=>[...actions.keys()].filter(id=>type(id)===t));
    const rank=(s,l,patch)=>{
      const js=panel.languages.map((_,i)=>i).filter(j=>l==="*"||panel.languages[j]===l);
      const ans=[0,0,0,0];
      for(const [k,y,rows] of (s==="*"?from:panel.subjects[s])){
        const key=patch.get(k)??y;
        if(key==="~")continue;
        for(const j of js)for(let i=0;i<4;i++)ans[i]+=Number(rows[j][i]===key);
      }
      return ans;
    };
    check(from.length===11759&&index.size===from.length&&actions.size===50&&essential.length===21&&alone.size===5);
    for(const [k,y] of [...all,...actions])check(y==="~"||index.get(k)[3].includes(y));
    const snapshot=patch=>rank("health","zh",patch);
    const frozen=snapshot(new Map()),one=snapshot(new Map([["6192","G"]])),latest=snapshot(all);
    check(String(frozen)==="196,200,201,169"&&String(one)==="197,201,200,170"&&String(latest)==="198,203,204,171");
    const changes=panel.subjects.health.filter(([k])=>all.has(k)).map(([k,y,rows])=>{
      const a=rows[4][1],b=rows[4][2],v=all.get(k);
      return (a===v)-(a===y)-(b===v)+(b===y);
    });
    check(changes.length===12);
    const totals=[0,0,0];
    for(let mask=0;mask<2**changes.length;mask++){
      let m=frozen[1]-frozen[2];
      changes.forEach((v,i)=>{if(mask>>i&1)m+=v;});
      totals[1+Math.sign(m)]++;
    }
    check(String(totals)==="2560,896,640");
    put("Distribution","Для 12 замен в этом предмете есть 4 096 сочетаний. Llama выше Gemma в 2 560, Gemma выше Llama в 640, ещё в 896 баллы равны.");
    const modes=["Original","One","All"];
    function draw(t){
      modes.forEach((k,i)=>el(k).setAttribute("aria-pressed",String(i===t)));
      const scores=[frozen,one,latest][t],order=[0,1,2,3].sort((i,j)=>scores[j]-scores[i]);
      put("Caption",["Ключ F · исходная оценка","Ключ G · один изменённый вопрос","Все сопоставленные замены"][t]);
      el("Rank").replaceChildren(...order.map((m,j)=>{
        const row=document.createElement("div"),title=document.createElement("span"),bar=document.createElement("i"),value=document.createElement("b");
        if(!j)row.className="erBest";
        title.textContent=names[m];bar.style.width=(100*scores[m]/210)+"%";value.textContent=scores[m];
        row.append(title,bar,value);return row;
      }));
      put("Lead",names[order[0]]+" опережает "+names[order[1]]+" на один балл.");
      put("Diff",["Llama выбрала F, а Gemma выбрала G. Посмотрите, что изменит замена ключа.","Gemma получает балл, Llama теряет один. Разница сдвинулась на два балла.","Остальные замены возвращают лидерство Llama. Весь набор сохраняет исход всех 630 сравнений."][t]);
    }
    modes.forEach((k,i)=>el(k).onclick=()=>draw(i));draw(0);
    const context=k=>{
      const w=report.required[k],patch=new Map(w.also.map(i=>[i,actions.get(i)]));
      check(!patch.has(k)&&w.also.every(i=>actions.has(i)));
      const orig=rank(w.subject,w.language,patch);patch.set(k,actions.get(k));
      const changed=rank(w.subject,w.language,patch),[a,b]=w.pair;
      check(orig[a]-orig[b]===w.keep&&changed[a]-changed[b]===w.accept&&Math.sign(w.keep)!==Math.sign(w.accept));
      return [orig,changed];
    };
    const checks=new Map(essential.map(k=>[k,context(k)]));
    let transitions=0,flips=0;
    for(const s of report.scopes){
      const a=rank(s.subject,s.language,new Map()),b=rank(s.subject,s.language,actions);
      check(String(a)===String(s.before)&&String(b)===String(s.after));
      for(let i=0;i<4;i++)for(let j=0;j<i;j++){
        const lhs=Math.sign(a[i]-a[j]),rhs=Math.sign(b[i]-b[j]);
        transitions+=Number(lhs!==rhs);flips+=Number(lhs*rhs<0);
      }
    }
    check(transitions===4&&flips===1&&report.scopes.length===105);
    put("N",essential.length+" из "+actions.size);
    function label(k){const issue=issues.get(k);return "№ "+k+" · "+subs[issue.subject]+" · "+(issue.action==="~"?"исключить":issue.key+" → "+issue.action);}
    let applied=false;
    function show(id,yes=false){
      applied=yes;
      const w=report.required[id],t=type(id);
      el("Item").value=id;
      [...el("Dots").children].forEach((n,i)=>{n.setAttribute("aria-pressed",String(keys[i]===id));n.tabIndex=keys[i]===id?0:-1;});
      el("Apply").hidden=!w;el("Board").hidden=!w;
      if(!w){
        put("Title","Можно пропустить");
        put("Why",report.nonzero.includes(id)?"Правка сдвигает разницу в баллах, но ни при каком сочетании остальных решений не меняет победу, ничью или поражение.":"Во всех парах разница в баллах остаётся прежней.");
        put("Result","Речь только о порядке моделей. Замечание к самому заданию остаётся открытым.");
        return;
      }
      const [a,b]=w.pair, values=checks.get(id)[Number(yes)];
      put("Title",subs[w.subject]+" · "+lng[w.language]);
      put("Why",t==="alone"?"Измените только этот вопрос, сохранив остальные ключи.":"Уже применены правки для вопросов "+w.also.map(k=>"№ "+k).join(", ")+". Без других правок этот вопрос поодиночке не меняет исход ни одной пары.");
      el("Board").replaceChildren(...[a,b].map(i=>{
        const n=document.createElement("div"),name=document.createElement("span"),v=document.createElement("b");
        name.textContent=names[i];v.textContent=String(values[i]);n.append(name,v);return n;
      }));
      put("Result",(yes?"После правки":"До правки")+" — "+(values[a]===values[b]?"ничья.":"выше "+names[values[a]>values[b]?a:b]+"."));
      put("Apply",yes?"Отменить правку":"Применить правку");
    }
    keys.forEach((k,i)=>{
      const btn=document.createElement("button"),kind=type(k);
      btn.dataset.type=kind;btn.type="button";btn.textContent=String(i+1);
      const text=label(k)+" · "+({alone:"влияет отдельно",joint:"влияет в сочетании",safe:"можно пропустить"})[kind];
      btn.title=text;btn.setAttribute("aria-label",(i+1)+". "+text);btn.onclick=()=>show(k);
      btn.onkeydown=e=>{
        const shift={ArrowLeft:-1,ArrowRight:1,ArrowUp:-10,ArrowDown:10,Home:-i,End:keys.length-1-i}[e.key];
        if(shift===undefined)return;
        e.preventDefault();const j=Math.min(keys.length-1,Math.max(0,i+shift));show(keys[j]);el("Dots").children[j].focus();
      };
      el("Dots").append(btn);el("Item").add(new Option((i+1)+". "+label(k),k));
    });
    el("Item").onchange=()=>show(el("Item").value);el("Apply").onclick=()=>show(el("Item").value,!applied);
    el("Reset").onclick=()=>show("9668");show("9668");
    put("Status","Заново подсчитаны баллы в 630 сравнениях, проверены 21 пара сценариев и 4 096 сочетаний замен в китайском разделе.");
    for(const [k,obj,file] of [["Save",panel,"panel.json"],["Proof",report,"report.json"]]){
      el(k).onclick=()=>{
        const a=document.createElement("a");
        const u=URL.createObjectURL(new Blob([JSON.stringify(obj)+"\n"],{type:"application/json"}));
        a.href=u;a.download=file;a.click();setTimeout(()=>URL.revokeObjectURL(u),2000);
      };
    }
  }catch(e){put("Head","Не удалось проверить исходные данные");el("CLI").open=true;put("Status","Архив повреждён или неполон.");throw e;}
})();
