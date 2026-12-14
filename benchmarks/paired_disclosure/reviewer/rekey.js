"use strict";
(() => {
  const el = id => document.getElementById("rk"+id);
  const put = (id,value) => {el(id).textContent = value;};
  const {fixtures,report} = demo.rekey;
  const check = (flag,msg) => {if(!flag) throw new Error("Updated keys: "+msg);};
  const count = n => n.toLocaleString("ru-RU");
  const same = (a,b) => JSON.stringify(a)===JSON.stringify(b);
  const total = x => x.toString(2).split("1").length-1;
  const groups = (values,k) => {
    const cut = values.slice().sort((a,b)=>b-a)[k-1];
    return Array.from(new Set(values.filter(v=>v>=cut))).sort((a,b)=>b-a)
      .map(v=>values.flatMap((s,i)=>s===v?[i]:[]));
  };
  function prepare({columns,dropped,replaced}) {
    const d=BigInt(dropped), r=BigInt(replaced);
    const cols=columns.map(BigInt);
    check(!(d&r),"edits");
    const base=cols.map(c=>total(c&~(d|r)));
    const mask=cols.map(c=>r&~c);
    return {base,mask,width:mask.map(total),drops:total(d),edits:total(r)};
  }
  // No new_hits, saved ranking, hidden grades or issuer costs are used here.
  function verify({base,mask,width},opened,k) {
    const lo=base.slice(), upper=base.map((v,j)=>v+width[j]), hi=upper.slice();
    const seen=new Set();
    for(const [i,j,v] of opened) {
      const id=i+"/"+j;
      check(!seen.has(id) && (mask[j]>>BigInt(i)&1n)===1n && [0,1].includes(v),"opening");
      seen.add(id);
      lo[j]+=v; hi[j]-=1-v;
    }
    const tiers=groups(lo,k);
    // A change in any relative order has a witness at a single upper extreme.
    for(let j=0;j<base.length;j++) {
      if(lo[j]===hi[j]) continue;
      const test=lo.slice();test[j]=hi[j];
      const alt=groups(test,k);
      if(!same(tiers,alt)) return {ok:false,j,lo,test,tiers,alt};
    }
    const tied=new Set(tiers.filter(g=>g.length>1).flat());
    const inside=new Set(tiers.flat());
    let bound=Array.from(tied).reduce((acc,j)=>acc+width[j],0);
    tiers.forEach(([a],r)=>{
      const right=tiers[r+1]?[tiers[r+1][0]]:base.map((_,j)=>j).filter(j=>!inside.has(j));
      if(!right.length) return;
      const left=tied.has(a)?lo[a]:base[a];
      const needs=right.map(b=>Math.max(0,1+(tied.has(b)?lo[b]:upper[b])-left));
      const capacity=hi[a]-left;
      bound+=Math.min(capacity,Math.max(...needs))+needs.reduce((v,t)=>v+Math.max(0,t-capacity),0);
    });
    return {ok:true,tiers,bound};
  }
  const aliases = {
    "anthropic_claude-3-5-sonnet-20241022":"Claude 3.5 Sonnet · октябрь",
    "anthropic_claude-3-5-sonnet-20240620":"Claude 3.5 Sonnet · июнь",
    "google_gemini-1.5-pro-002":"Gemini 1.5 Pro 002",
    "google_gemini-2.0-flash-exp":"Gemini 2.0 Flash Exp",
    "deepseek-ai_deepseek-v3":"DeepSeek V3",
    "meta_llama-3.1-405b-instruct-turbo":"Llama 3.1 405B Turbo",
    "meta_llama-3.3-70b-instruct-turbo":"Llama 3.3 70B Turbo",
    "openai_gpt-4o-2024-08-06":"GPT-4o · август 2024",
    "anthropic_claude-instant-1.2":"Claude Instant 1.2",
    "anthropic_claude-instant-v1":"Claude Instant v1",
    "anthropic_claude-v1.3":"Claude v1.3",
    "writer_palmyra-x-v2":"Palmyra X v2",
    "writer_palmyra-x-v3":"Palmyra X v3",
    "openai_gpt-4-0613":"GPT-4 0613",
    "google_text-unicorn@001":"Text Unicorn 001"
  };
  let f,panel,row,name,k,proof,hidden=false,extra=false,policy="corrected";
  const label = j => aliases[f.models[j]] || f.models[j].replaceAll("_"," ");
  const describe = (levels,j) => {
    let place=1;
    for(const g of levels) {
      if(g.includes(j)) return (g.length>1?"делит ":"занимает ")+place+"-е место";
      place+=g.length;
    }
    return "остаётся за пределами выбранных мест";
  };
  function renderRanks() {
    const hits=row.hits[policy], levels=groups(hits,k);
    check(same(levels,row.order[policy]),"order");
    const list=el("List");
    list.replaceChildren();
    const redux=name.startsWith("redux"), first=name.startsWith("initial");
    const leaders=groups(hits,2).flat();
    const a=k===1?leaders[0]:redux?41:first?9:58, b=k===1?leaders[1]:redux?31:first?29:55;
    let pos=1;
    for(const g of levels) {
      for(const j of g) {
        const div=document.createElement("div");
        div.className="entry"+([a,b].includes(j)?" hot":"");
        for(const [kind,value] of [["span",pos+"."],["span",label(j)],["b",count(hits[j])]]) {
          const tag=document.createElement(kind);
          tag.textContent=value;
          div.append(tag);
        }
        list.append(div);
      }
      pos+=g.length;
    }
    const pair = (x,y) => {
      const d=hits[x]-hits[y];
      const noun=d%10===1&&d%100!==11?"ответ":d%10>=2&&d%10<=4&&(d%100<12||d%100>14)?"ответа":"ответов";
      return label(x)+" опережает "+label(y)+" на "+count(d)+" "+noun+".";
    };
    const gap=hits[a]-hits[b];
    const note=gap>0?pair(a,b):gap<0?pair(b,a):label(a)+" и "+label(b)+" делят место. У обеих моделей по "+count(hits[a])+".";
    const n=f.ids.length-panel.drops-(policy==="remove_edits"?panel.edits:0);
    put("Note",note+" В зачёте "+count(n)+" задач.");
    const diff = j=>row.hits.corrected[j]-row.hits.remove_edits[j];
    put("Limit","По исправленным ключам "+label(a)+" получает ещё "+diff(a)+", а "+label(b)+" — ещё "+diff(b)+". При удалении задач эти баллы теряются.");
    for(const [id,mode] of [["Drop","remove_edits"],["Keep","old_keys"],["Fix","corrected"]]){
      el(id).setAttribute("aria-pressed",String(policy===mode));
    }
  }
  function showProof() {
    const q=Number(el("Grade").value);
    const chosen=proof.filter((_,idx)=>!hidden || idx!==q);
    if(extra) for(const c of demo.rekey["supplement-results"][name+"-"+k].additional_misses) chosen.push([...c,0]);
    const result=verify(panel,chosen,k);
    check(result.ok!==hidden,"proof");
    if(result.ok) {
      check(same(result.tiers,row.order.corrected) && result.bound===(extra?row.minimum:row.public),"bound");
    }
    el("Show").disabled=!hidden;
    el("Grade").disabled=extra;
    el("Hide").disabled=hidden||extra;
    const gap=row.minimum!==row.public;
    el("Gap").hidden=!gap||hidden;
    el("Verdict").className="output "+(result.ok?"ink":"alert");
    if(hidden) {
      const [i,j,v]=proof[q];
      const allZero=!same(result.tiers,row.order.corrected);
      const bad=allZero?result.lo:result.test;
      const guessed=Number(!allZero && j===result.j);
      const restored=bad.slice();
      restored[j]+=v-guessed;
      check(guessed!==v && same(groups(restored,k),row.order.corrected),"single cell");
      const other=groups(bad,k);
      put("Verdict","После скрытия возможны два рейтинга");
      put("Witness","В одном допустимом примере у "+label(j)+" за №"+f.ids[i]+" стоит "+v+". Тогда модель "+describe(row.order.corrected,j)+" ("+count(restored[j])+"). Если изменить только эту оценку на "+guessed+", она "+describe(other,j)+" ("+count(bad[j])+").");
      const rest=allZero?"все равны нулю.":"равны нулю, кроме единиц у "+label(result.j)+".";
      put("Public","В обоих примерах остальные скрытые оценки "+rest+" Это возможные заполнения пропусков.");
    } else {
      put("Verdict",proof.length?"Порядок после исправления доказан":"Победитель уже известен");
      put("Witness",proof.length?"Раскрыто оценок — "+chosen.length+". Нижняя граница по открытым данным — "+result.bound+".": "Даже если все скрытые ответы ближайшего соперника окажутся верными, он не догонит лидера.");
      put("Public",gap&&!extra?"Программа видела всю таблицу при выборе доказательства. По открытым данным его минимальность пока не установлена.":extra?"Эти дополнительные оценки подтверждают минимальность исходного набора.":proof.length?"Граница совпала с размером доказательства. Попробуйте скрыть любую оценку.":"Для этого вывода достаточно прежних результатов и списка изменений.");
      if(gap) {
        put("Extra","Если хотя бы одна из 11 скрытых ошибок лидера окажется верным ответом, возможен более короткий набор из "+row.public+" оценок. Раскрыв все 11 ошибок, можно подтвердить минимум "+row.minimum+".");
        put("More",extra?"Скрыть дополнительные оценки":"Открыть ещё 11 оценок");
      }
    }
  }
  function choose() {
    name=el("Data").value;k=Number(el("Top").value);
    f=fixtures[name];panel=prepare(f);row=report[name+"-"+k];proof=row.proof;
    hidden=extra=false;policy="corrected";
    el("Gap").open=false;
    const u=panel.width.reduce((x,y)=>x+y,0);
    check(u===row.all && proof.length===row.minimum,"totals");
    put("Context","Из "+count(f.ids.length)+" задач "+panel.drops+" исключены при любом подсчёте. Ещё "+panel.edits+" можно убрать, исправить или оставить как есть."+(name.startsWith("redux")?" Здесь использованы однозначно прочитанные замены из MMLU-Redux.":" Ключи взяты из GSM8K-Platinum."));
    put("Cost",proof.length+" из "+count(u));
    el("Meter").style.width=(100*proof.length/u)+"%";
    put("Compare","Если открыть все спорные оценки участников выбранных мест, а у остальных только нужные ошибки, потребуется "+row.first+". При случайном порядке медиана за 32 повтора — "+count(row.median)+".");
    el("Grade").replaceChildren(...proof.map(([i,j,v],idx)=>new Option("№"+f.ids[i]+" · "+label(j)+" · "+v,String(idx))));
    el("Challenge").hidden=!proof.length;
    renderRanks();showProof();
  }
  for(const [id,value] of [["Drop","remove_edits"],["Fix","corrected"],["Keep","old_keys"]]){
    el(id).onclick=()=>{policy=value;renderRanks();};
  }
  el("Hide").onclick=()=>{hidden=true;showProof();el("Show").focus();};
  el("Show").onclick=()=>{hidden=false;showProof();el("Hide").focus();};
  el("Grade").onchange=showProof;
  el("More").onclick=()=>{extra=!extra;showProof();};
  el("Data").onchange=el("Top").onchange=choose;
  choose();
})();
