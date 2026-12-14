"use strict";
const byId = id => document.getElementById(id);
const demo = JSON.parse(atob(byId("evidence").textContent));
const decimal = value => value.toFixed(7).replace(".",",");
const write = (id,s) => {byId(id).textContent=s;};
const scale = (id,value) => {byId(id).value=value; byId(id).dispatchEvent(new Event("input"));};
function opened() {
  const count = Number(byId("show").value);
  const rows = demo.witness.rows.slice(0,count);
  const visible = new Set(rows.map(r=>r[0]));
  write("opened",count+" из 5");
  write("positions",count ? "Обе ошиблись в вопросах № "+rows.map(r=>r[0]+1).join(", ") : "Ответы скрыты. Известны только итоги.");
  const state = pairedReview.bounds(demo.anchor,[count,0,0,0]);
  const ctx = byId("matrix").getContext("2d");
  ctx.clearRect(0,0,1000,400);
  for(let i=0;i<1000;i++) {
    ctx.beginPath();
    ctx.fillStyle=visible.has(i)?"#a9341d":"#b5bcac";
    ctx.arc(10+i%50*20,10+Math.floor(i/50)*20,visible.has(i)?9.8:5.4,0,Math.PI*2);
    ctx.fill();
  }
  const yes = state.decision==="reject";
  write("upper",decimal(state.pMax));
  byId("bar").style.width=(100*(state.pMax-0.048)/0.007)+"%";
  byId("bar").className=yes?"ink":"alert";
  byId("upper").className="value numbers "+(yes?"ink":"alert");
  write("verdict",yes?"Разница значима при α = 0,05":"Возможны оба вывода");
  write("reason","Обе модели ответили верно на "+state.lo+"–"+state.hi+" вопросов. "+
    (yes?"Теперь даже верхняя граница p ниже 0,05.":"Среди допустимых вариантов есть значения p по обе стороны от порога 0,05."));
  byId("last").textContent=count===5?"Вернуться к четырём":"Открыть пятую";
}
for (const [i,m] of demo.matched.entries()) {
  byId("item").add(new Option(m[0]+" · "+m[1],String(i),false,m[0]==="id7722"));
}
function sameAnswer() {
  const [,answer,target,zeros,ones]=demo.matched[byId("item").selectedIndex];
  const body=byId("matched");
  body.replaceChildren();
  for(const values of [[answer,target,0,zeros],[answer,answer,1,ones]]) {
    const row=body.insertRow();
    for(const value of values) row.insertCell().textContent=String(value);
  }
}
byId("item").onchange=sameAnswer;
sameAnswer();
function compareScoring() {
  const data=demo.scoring[byId("case").selectedIndex];
  write("models","A — "+data.models[0]+" · B — "+data.models[1]);
  for(const key of ["before","after"]) {
    const [,b,a]=data[key];
    const p=pairedReview.tail(a,b);
    const yes=pairedReview.rejects(p,"0.05");
    write(key,"p = "+decimal(p.approx));
    byId(key).className="value "+(yes?"ink":"alert");
    write(key+"Counts","Верно только у A — "+a+", только у B — "+b+". "+
      (yes?"Разница значима.":"Значимость не подтверждается."));
  }
  const body=byId("numbers").tBodies[0];
  body.replaceChildren();
  for(const entry of data.edits) {
    const row=body.insertRow();
    for(const value of entry) row.insertCell().textContent=value;
  }
  write("trace","Какие ответы получили бы балл ("+data.edits.length+")");
}
for (const [idx,entry] of demo.scoring.entries()) {
  const label=entry.models.map(name=>name.replace(/^(google|tiiuae|mistralai|microsoft|Qwen)_/,"")
    .replace(/-Instruct.*/,"").replace(/[-_]202[45][-0-9]+$/,"").replace("claude-sonnet-4-5","Sonnet 4.5"));
  byId("case").add(new Option((idx+1)+". "+label.join(" / "),String(idx)));
}
byId("case").onchange=compareScoring;
compareScoring();
function gap() {
  const n = Number(byId("fill").value);
  const {a,b} = demo.missing;
  const p = pairedReview.tail(a,b+n);
  const yes = pairedReview.rejects(p,"0.05");
  write("additional",n+" из 65");
  write("conditional",decimal(p.approx));
  byId("conditional").className="value "+(yes?"ink":"alert");
  write("missingVerdict",yes?"Разница значима":"Значимость не подтверждается");
  write("missingReason","Единоличные победы моделей — "+a+" и "+(b+n)+". "+
    (n===14?"Ещё одна победа Llama 2 изменит вывод.":n===15?"Это первое заполнение на шкале, при котором вывод меняется.":"Вывод зависит от неизвестных ответов."));
}
async function inspect(custom,modified) {
  const output = byId(custom?"custom":"status");
  const buttons = (custom?["upload"]:["original","tamper"]).map(byId);
  buttons.forEach(b=>b.disabled=true);
  output.className="output";
  output.textContent="Проверка…";
  try {
    async function file(id,limit) {
      const f = byId(id).files[0];
      if(!f || f.size>limit) throw new Error("Выберите оба файла JSON допустимого размера");
      return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer()));
    }
    const anchor = custom?await file("anchor",16384):demo.anchor;
    const witness = custom?await file("witness",4000000):JSON.parse(JSON.stringify(demo.witness));
    if(modified) witness.rows[0][1]^=1;
    const pin = custom?byId("pin").value.trim():demo.anchor.certificate_sha256;
    const result = await pairedReview.verify(anchor,witness,pin);
    output.className="output ink";
    output.textContent=(custom?anchor.context+" · ":"")+"Проверка пройдена. Минимум строк — "+result.opened+
      ". Тест "+(result.decision==="reject"?"отвергает":"не отвергает")+" равенство точностей при α = "+anchor.alpha.replace(".",",")+"."+
      (result.linked?" Содержимое связанных отчётов не проверялось.":"");
  } catch(error) {
    output.className="output alert";
    output.textContent="Проверка не пройдена. "+(error instanceof SyntaxError?"Не удалось разобрать JSON":error.message);
  } finally {
    buttons.forEach(b=>b.disabled=false);
  }
}
byId("show").oninput=opened;
byId("reset").onclick=()=>scale("show",0);
byId("last").onclick=()=>scale("show",byId("show").value==="5"?4:5);
byId("fill").oninput=gap;
byId("tip").onclick=()=>scale("fill",15);
byId("noextra").onclick=()=>scale("fill",0);
byId("tamper").onclick=()=>inspect(false,true);
byId("original").onclick=()=>inspect(false,false);
byId("upload").onclick=()=>inspect(true,false);
for (const field of ["pin","anchor","witness"]) byId(field).oninput=()=>write("custom","");
opened();
gap();
inspect(false,false);
