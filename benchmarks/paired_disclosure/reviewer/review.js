"use strict";
// Solve from the decision table without reading the certification switches
// or the offline minimum masks. Each question partitions the survivors equally.
function reviewTree(codes, selected) {
  const n = codes.length;
  if (n !== 1024 && n !== 2) throw new Error("Expected ten groups or one common choice");
  const memo = new Map();
  function solve(free, yes, count) {
    const key = free*n + yes;
    if (memo.has(key)) return memo.get(key);
    let always = codes[yes] & selected;
    let sometimes = always;
    for (let s=free; s; s=(s-1)&free) {
      const now = codes[yes|s] & selected;
      always &= now;
      sometimes |= now;
    }
    const unresolved = sometimes ^ always;
    const node = {count, always, unresolved, total:0, bit:0};
    if (unresolved) {
      node.total = Infinity;
      for (let s=free; s; s&=s-1) {
        const bit = s & -s;
        const zero = solve(free^bit, yes, count/2);
        const one = solve(free^bit, yes|bit, count/2);
        const candidate = count + zero.total + one.total;
        if (candidate < node.total) Object.assign(node, {total:candidate, bit, zero, one});
      }
    }
    memo.set(key, node);
    return node;
  }
  return solve(n-1, 0, n);
}

(function(){
  const method = byId("reviewMethod");
  const target = byId("reviewTarget");
  const shared = byId("commonRule");
  const undo = byId("reviewUndo");
  const reset = byId("reviewReset");
  const no = byId("giveZero");
  const yes = byId("giveOne");
  const steps = [];
  let table, root, filter, column;
  const bitIndex = bit => 31 - Math.clz32(bit);
  const count = bits => {
    let n=0;
    for (let s=bits; s; s&=s-1) n++;
    return n;
  };
  const avg = total => (total/1024).toLocaleString("ru-RU",{minimumFractionDigits:2,maximumFractionDigits:2});
  const bitGroup = node => policies.groups[bitIndex(node.bit)];
  const current = () => steps.length ? steps[steps.length-1].next : root;
  const visible = () => {
    const node = current();
    const done = !node.bit;
    const total = column<0 ? 1326 : 1;
    const unsettled = count(node.unresolved);
    const bars = byId("reviewBars");
    bars.replaceChildren();
    for (let j=0;j<(shared.checked?1:10);j++) {
      const bar=document.createElement("span");
      bar.className=j<steps.length?"done":done?"unneeded":j===steps.length?"next":"";
      bars.append(bar);
    }
    write("reviewStep","Задано решений — "+steps.length+" из "+(shared.checked?1:10)+". Осталось вариантов — "+node.count+".");
    write("settled", (total-unsettled).toLocaleString("ru-RU")+" из "+(total===1?"1":"1 326"));
    write("reviewPath",steps.length?"Ваши ответы в порядке проверки — "+
      steps.map(step=>step.item+" → "+step.grade).join(", ")+".":"Оценки пока не заданы.");
    write("reviewPrompt",done?"Проверка завершена":shared.checked?"Засчитать все десять ответов?":bitGroup(node).item+" · засчитать "+bitGroup(node).answer+"?");
    if (done) {
      write("reviewNote",shared.checked?(node.count>1?"Оба правила дают один вывод.":"Решение применено ко всем десяти группам."):node.count>1?"Любые оценки оставшихся групп дадут тот же вывод.":"Заданы все десять оценок.");
    } else if (shared.checked) {
      write("reviewNote","Все десять расхождений связаны с записью целых чисел. Здесь разрешены только два варианта — дать всем этим ответам балл или всем поставить ноль.");
    } else {
      const group=bitGroup(node);
      const example=demo.matched.find(r=>r[0]===group.item && r[1]===group.answer);
      write("reviewNote","Одинаковый ответ у "+(group.votes[0]+group.votes[1])+" моделей. В эталоне встречаются обе записи — "+example[2]+" и "+group.answer+".");
    }
    const list=byId("reviewList");
    list.replaceChildren();
    const names=[];
    table.pairs.forEach(([models,prior],i)=>{
      const b=1<<i;
      if (!(b&filter)) return;
      const fixed = !(b&node.unresolved);
      const reject=prior!==Boolean(node.always&b);
      const text=fixed?(reject?"разница значима":"значимость не подтверждается"):"возможны оба вывода";
      if (column>=0) names.push(models.join(" / ")+" — "+text+".");
      if (!(node.always&b) && fixed) return;
      const row=document.createElement("li");
      row.textContent=models.join(" / ")+" · "+(fixed?(reject?"разница стала значимой":"значимость исчезла"):"изменение ещё возможно");
      list.append(row);
    });
    if(!list.children.length) {
      const row=document.createElement("li");
      row.textContent="Ни одно выбранное решение не изменилось.";
      list.append(row);
    }
    write("reviewStatus",column>=0?names[0]:"Вывод точно изменится у "+count(node.always)+" пар. Ещё могут измениться — "+unsettled+".");
    const wasAnswer=document.activeElement===no || document.activeElement===yes;
    no.hidden=yes.hidden=done;
    undo.disabled=reset.disabled=steps.length===0;
    if (done && wasAnswer) undo.focus({preventScroll:true});
  };

  function start() {
    steps.length=0;
    column=Number(target.value);
    filter=column<0?(1<<table.pairs.length)-1:1<<column;
    const stats=table.review;
    const costs=column<0?stats:stats.single[column];
    const sum=kind=>column<0?costs[kind].sum:costs[kind];
    byId("reviewAssumptions").hidden=shared.checked;
    if (shared.checked) {
      root=reviewTree([table.changes[0],table.changes[1023]],filter);
      if (column<0 && count(root.unresolved)!==stats.shared_rule.different_between_endpoints) throw new Error("Endpoint mismatch");
      write("reviewCost",root.bit?"Достаточно одного решения. Изменить только часть групп в этом режиме нельзя.":"Ответ на общий вопрос уже не повлияет на выбранную пару.");
      visible();
      return;
    }
    root=reviewTree(table.changes,filter);
    if (root.total!==sum("adaptive")) throw new Error("Review cost mismatch");
    write("reviewCost","В среднем при адаптивном выборе — "+avg(root.total)+
      ", при лучшем фиксированном порядке с пропусками — "+avg(sum("skip"))+
      ", без пропусков — "+avg(sum("fixed"))+". Лучший достижимый предел в худшем случае — "+costs.minimum_worst+".");
    visible();
  }
  function selectMethod() {
    table=policies[method.value];
    target.replaceChildren(new Option("Все 1 326 пар","-1"));
    const short = name=>name.replace(/^[^_]+_(?!20)/,"")
      .replace(/[-_]20\d\d[-\d]+$/,"").replace(/-(instruct|chat|it)(-.*)?$/i,"")
      .replace("claude-sonnet-4-5","Sonnet 4.5").replace("claude-3-5-haiku","Haiku 3.5")
      .replace("OLMo-2-1124","OLMo 2").replace("Mistral-Small-3.1-24B","Mistral Small 3.1")
      .replace("-reasoning","");
    table.pairs.forEach(([names],i)=>{
      const option=new Option((i+1)+". "+names.map(short).join(" / "),String(i));
      option.title=names.join(" / ");
      target.add(option);
    });
    start();
  }
  function grade(value) {
    const node=current();
    if(!node.bit) return;
    steps.push({item:shared.checked?"все группы":bitGroup(node).item,grade:value,next:value?node.one:node.zero});
    visible();
  }
  no.onclick=()=>grade(0);
  yes.onclick=()=>grade(1);
  undo.onclick=()=>{steps.pop(); visible(); if(!steps.length) no.focus({preventScroll:true});};
  reset.onclick=()=>{steps.length=0; visible(); no.focus({preventScroll:true});};
  target.onchange=start;
  shared.onchange=start;
  method.onchange=selectMethod;
  selectMethod();
})();
