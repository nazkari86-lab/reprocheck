"use strict";
(() => {
  const node=id=>document.getElementById("lk"+id);
  const set=(id,val)=>{node(id).textContent=val;};
  const fmt=n=>n.toLocaleString("ru-RU");
  const signed=n=>n<0?"−"+fmt(-n):n>0?"+"+fmt(n):"0";
  const interval=(l,h)=>l===h?signed(l):signed(l)+" … "+signed(h);
  const {summary:s,endpoints:e,recovery:r}=demo.linkage;
  const lookup=new Map(), definite=(l,h)=>l>0||h<0;
  let separate=0, shared=0, ties=0;
  e.pairs.forEach(([i,j],k)=>{
    if(j>=102) return;
    const [lo,hi]=e.bounds[k],[a,b]=s.single_bounds[i],[c,d]=s.single_bounds[j];
    lookup.set(i*102+j,[lo,hi]);
    if(definite(lo,hi)) shared++;
    if(definite(a-d,b-c)) separate++;
    if(lo===0&&hi===0) ties++;
  });
  set("Totals",fmt(separate)+" → "+fmt(shared));
  set("Gain","Общая привязка даёт ещё "+fmt(shared-separate)+" однозначных ответов. Для "+
      fmt(lookup.size-shared-ties)+" пар возможны оба лидера. Ещё "+ties+" пар всегда равны.");
  function band(id,l,h,extent) {
    const mark=node(id);
    mark.style.left=(50+48*l/extent)+"%";
    mark.style.width=(48*(h-l)/extent)+"%";
    mark.className=definite(l,h)?"":l===h?"equal":"crossing";
  }
  function conclusion(l,h,a,b) {
    if(l>0) return a+" впереди минимум на "+fmt(l)+".";
    if(h<0) return b+" впереди минимум на "+fmt(-h)+".";
    if(l===h) return "При всех допустимых привязках счёт равный.";
    if(!l||!h) return "Возможна ничья. Строгий лидер пока не установлен.";
    return "В зависимости от привязки может победить любая модель.";
  }
  function pair() {
    const i=Number(node("A").value), j=Number(node("B").value);
    [...node("A").options].forEach((o,n)=>{o.disabled=n===j;});
    [...node("B").options].forEach((o,n)=>{o.disabled=n===i;});
    const [lo,hi]=i<j?lookup.get(i*102+j):lookup.get(j*102+i).map(x=>-x).reverse();
    const [a,b]=s.single_bounds[i],[c,d]=s.single_bounds[j];
    const extent=Math.max(Math.abs(a-d),Math.abs(b-c),1);
    set("Nominal",signed(s.nominal_hits[i]-s.nominal_hits[j]));
    set("Separate",interval(a-d,b-c));
    set("Joint",interval(lo,hi));
    set("Conclusion",conclusion(lo,hi,"Модель A","Модель B"));
    band("Wide",a-d,b-c,extent);
    band("Narrow",lo,hi,extent);
    for(const id of ["A","B"]) {
      node(id).title=node(id).selectedOptions[0].text;
      set("Full"+id,id+" · "+node(id).title);
    }
  }
  for (const id of ["A","B"]) {
    s.models.slice(0,102).forEach((name,i)=>node(id).add(new Option((i+1)+". "+name,String(i))));
    node(id).onchange=pair;
  }
  function preset(key) {
    const [i,j]=s.examples[key];
    node("A").value=i;
    node("B").value=j;
    pair();
  }
  node("New").onclick=()=>preset("gain");
  node("Flip").onclick=()=>preset("ambiguous");
  preset("gain");

  for (const [i,test] of r.pairs.entries()) {
    node("Pair").add(new Option(test.pair.map(j=>s.models[j]).join(" и "),String(i)));
  }
  let curve=[],lead=0,threshold=0;
  function reveal() {
    const k=Number(node("Budget").value);
    const [lo,hi]=curve[k], test=r.pairs[Number(node("Pair").value)];
    const [a,b]=test.pair.map(j=>s.models[j]);
    set("Remaining",interval(lo,hi));
    set("Count",fmt(k)+" / 1 000");
    set("Status",conclusion(lo,hi,a,b));
    set("Cost","Для определения лидера в этом порядке нужно открыть "+lead+
      " классов. Чтобы сузить диапазон до 1 п. п., нужно "+threshold+".");
    set("Limit","Сейчас ширина равна "+((hi-lo)*100/s.retained).toFixed(2).replace(".",",")+
      " п. п. Для цели в 1 п. п. нужно не менее "+test.width_first[0]+
      " классов. Медиана для 99 случайных порядков — "+test.random_median[0]+".");
    band("Band",lo,hi,Math.max(1,...curve[0].map(Math.abs)));
  }
  function resetOrder() {
    const test=r.pairs[Number(node("Pair").value)], data=test.blocks.slice();
    const wide=node("Order").value==="width";
    if(wide) data.sort(([l,h],[u,v])=>(v-u)-(h-l));
    let lo=0,hi=0;
    for(const [l,h] of data){lo+=l;hi+=h;}
    curve=[[lo,hi]];
    for (const [l,h,fixed] of data) {
      lo+=fixed-l; hi+=fixed-h;
      curve.push([lo,hi]);
    }
    lead=curve.findIndex(([l,h])=>definite(l,h));
    threshold=curve.findIndex(([l,h])=>h-l<=r.target);
    const expected=wide?test.width_first:test.synset;
    if(lead!==expected[1]||threshold!==expected[0]) throw Error("Recovery replay disagrees");
    reveal();
  }
  function jump(k){node("Budget").value=k;reveal();}
  node("Lead").onclick=()=>jump(lead);
  node("Target").onclick=()=>jump(threshold);
  node("Reset").onclick=()=>jump(0);
  node("Budget").oninput=reveal;
  node("Order").onchange=resetOrder;
  node("Pair").onchange=resetOrder;
  resetOrder();
})();
