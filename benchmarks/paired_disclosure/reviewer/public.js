/* Public exclusion proofs. Verify in the browser from the supplied files only. */
"use strict";
  // Exact critical counts. The minority boundary moves by at most one per step.
  function reviewThresholds(n, comparisons=1){
    const last=Array(n+1).fill(-1);
    let k=0, mass=1n, cumulative=1n;
    const scale=40n*BigInt(comparisons);
    let first=0;
    while((1n<<BigInt(first))<scale) first++;
    for(let m=first;m<=n;m++){
      if(m>first){
        cumulative=2n*cumulative-mass;
        mass=mass*BigInt(m)/BigInt(m-k);
        const next=mass*BigInt(m-k)/BigInt(k+1);
        if(scale*(cumulative+next)<=(1n<<BigInt(m))){
          cumulative+=next; mass=next; k++;
        }
      }
      last[m]=k;
    }
    const need=[], block=[];
    for(let i=0,x=0,y=0;i<=n;i++){
      while(i+x<=n && (x<=i || last[i+x]<i)) x++;
      while(i+y<=n && i>y && last[i+y]>=y) y++;
      need.push(i+x>n?n+1:x); block.push(i+y>n?n+1:y);
    }
    return {need,block};
  }

(() => {
  const el = name => byId("pub"+name);
  const put = (name,text) => write("pub"+name, text);
  const fmt = n => n.toLocaleString("ru-RU");
  const {hex,hash,authenticate,tail,rejects} = pairedReview;
  const guard = (ok, why="Проверьте формат файлов.") => {if(!ok) throw new Error(why);};

  // Each bit of world is one exclusion. A subset suffices if no compatible
  // world gives the opposite binary test decision.
  const pop = x => x.toString(2).replace(/0/g,"").length;
  const tests = Array.from({length:512},(_,w)=>tail(8-pop(w&255),1-(w>>8)));
  const outcomes = tests.map(p=>rejects(p,"0.05"));
  const bySize = tests.map((_,i)=>i).sort((i,j)=>pop(i)-pop(j));
  const forced = (w,s) => outcomes.every((v,i)=>((i^w)&s)!==0 || v===outcomes[w]);
  const shortest = [0,256].map(w=>bySize.find(s=>forced(w,s)));
  function illustrate(){
    const mode=el("Mode").value;
    const hidden=mode==="hidden", excluded=mode==="drop";
    const show=hidden?255:shortest[Number(excluded)];
    const tiles=el("Tiles");
    tiles.replaceChildren();
    for(let i=0;i<9;i++){
      const tile=tiles.appendChild(document.createElement("span"));
      const open=!!(show&(1<<i));
      tile.textContent=i<8?"A":hidden?"?":excluded?"×":"B";
      tile.className=!open?"faded":i===8?"flagged":"";
    }
    put("Legend",hidden?"Видны восемь меток. Девятая остаётся неизвестной.":
        excluded?"Для доказательства хватит шести A и исключения B. Две A можно скрыть.":
        "Достаточно показать восемь A. Метку B можно скрыть.");
    put("Min",hidden?shortest.map(pop).reverse().join("–"):pop(show));
    const p = i => tests[i].approx.toLocaleString("ru-RU",{maximumFractionDigits:8});
    put("Story",hidden?"Оба значения скрытой метки дают значимое различие. Но от неё зависит, можно ли сократить доказательство.":
        excluded?"Если скрыть ещё одну A, возможен счёт 5:0. При нём p = "+p(263)+" и порог уже не пройден.":
        "Если показать только семь A, возможен счёт 7:1. При нём p = "+p(1)+" и порог уже не пройден.");
    put("Decision",(hidden?forced(0,255):forced(excluded?256:0,show))?
        "Различие значимо. "+(hidden?"p = "+p(256)+" или "+p(0):"p = "+p(excluded?256:0)):"Вывод не определён");
  }
  function display(){
    const r=demo.vision.public[el("Case").value];
    for(const [name,n] of Object.entries({Greedy:r.greedy,Full:r.full_minimum,Single:r.single,Lower:r.lower}))
      put(name,fmt(n));
    put("Example","В другом допустимом варианте скрытых меток можно убрать "+fmt(r.removed)+
        " строк из доказательства и показать "+fmt(r.hypothetical_kept+r.hypothetical_excluded)+
        " других. Все 158 выводов сохранятся.");
    put("Range","Самый короткий вариант среди всех совместимых разметок требует от "+
        fmt(r.lower)+" до "+fmt(r.alternative)+" меток. Разрыв между границами равен "+r.unresolved+".");
  }
  el("Mode").onchange=illustrate; el("Case").onchange=display;
  illustrate(); display();

  const decode = bytes=>new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(bytes);
  async function read(name){
    const file=el(name).files[0];
    guard(file && file.size<=16000000,"Выберите файлы до 16 МБ каждый.");
    return new Uint8Array(await file.arrayBuffer());
  }
  function object(bytes,fields){
    const s=decode(bytes), obj=JSON.parse(s);
    // Restrict to canonical, flat-key objects emitted by the Python encoder.
    const canonical=JSON.stringify(obj).replace(/[^\x20-\x7e]/g,
      ch=>"\\u"+ch.charCodeAt(0).toString(16).padStart(4,"0"))+"\n";
    guard(canonical===s && Object.keys(obj).join(",")===fields,
      "Нужен неизменённый JSON из ReproCheck.");
    return obj;
  }
  function scores(raw){
    const lines=decode(raw).replace(/^\uFEFF/,"").replace(/\r\n/g,"\n").replace(/\n$/,"").split("\n");
    const head=lines.shift().split(","), m=head.length-1, n=lines.length;
    guard(n>=1 && n<=20000 && m>=2 && m<=128 && head[0]==="item_id" &&
      new Set(head).size===m+1 && head.every(x=>x && !x.includes('"') && x.trim()===x),"Неверный заголовок или размер CSV.");
    const columns=Array.from({length:m},()=>new Uint8Array(n)), ids=new Set();
    lines.forEach((line,i)=>{
      const row=line.split(",");
      guard(row.length===m+1 && /^\w[\w.:/-]{0,127}$/.test(row[0]) && !ids.has(row[0]),"Проверьте ID и длины строк.");
      ids.add(row[0]);
      for(let j=0;j<m;j++){
        guard(["0","1"].includes(row[j+1]),"Нужны оценки 0 или 1.");
        columns[j][i]=Number(row[j+1]);
      }
    });
    return {columns,m,n};
  }

  function audit({columns,m,n},top,labels,signs,terms){
    const {need,block}=reviewThresholds(n), pairs=[];
    for(let i=0;i<m;i++) for(let j=i+1;j<m;j++){
      let a=0,b=0;
      const l=columns[i], r=columns[j];
      for(let t=0;t<n;t++){
        if(l[t]>r[t]) a++;
        if(l[t]<r[t]) b++;
      }
      if(b>a) [a,b]=[b,a];
      const distance=a>=need[b]?a-need[b]+1:block[a]?b-block[a]+1:n+1;
      pairs.push({i,j,distance});
    }
    pairs.sort((a,b)=>a.distance-b.distance);
    guard(Number.isInteger(top) && top>0 && top<=pairs.length &&
      Array.isArray(signs) && signs.length===top && Array.isArray(terms));
    const prices=new Map(), seen=new Set();
    for(const term of terms){
      guard(Array.isArray(term) && term.length===5 && term.every(
        z=>Number.isSafeInteger(z)&&z>=0&&z<=1e15));
      const [rank,side,c,d,w]=term, key=rank*2+side, id=[rank,side,c,d].join(",");
      guard(rank<top && side<=1 && ["1,0","0,1","1,1","20,21","21,20","2,3","3,2"].includes(c+","+d)
        && w>0 && !seen.has(id),"Недопустимые веса.");
      seen.add(id);
      if(!prices.has(key)) prices.set(key,[]);
      prices.get(key).push([c,d,BigInt(w)]);
    }
    const k=Array(n).fill(0n), v=Array(n).fill(0n);
    let target=0n, single=0, rejected=0;
    for(let rank=0;rank<top;rank++){
      const {i,j}=pairs[rank], sides=[[],[]];
      const min=[0,0], max=[0,0];
      for(let t=0;t<n;t++){
        if(columns[i][t]===columns[j][t]) continue;
        const side=columns[i][t]?0:1;
        sides[side].push(t);
        if(labels[t]===0) min[side]++;
        if(labels[t]!==1) max[side]++;
      }
      const [x,y]=min,[a,b]=max;
      const sign=x>=need[b]?1:y>=need[a]?-1:a<need[y] && b<need[x]?0:null;
      guard(sign!==null && sign===signs[rank],"Недостаточно меток или заявлен другой вывод.");
      if(sign) rejected++;
      let floor=0;
      for(const side of [0,1]){
        if(sign && (sign===1)!==(side===0)) continue;
        const key=2*rank+side, weights=prices.get(key)||[], counts=sign?need:block;
        prices.delete(key);
        const total=sides[1-side].length, options=[];
        for(let z=0;z<=total-min[1-side];z++){
          if(counts[total-z]<=max[side]) options.push([counts[total-z],z]);
        }
        guard(options.length);
        const cost=(c,d)=>options.reduce((ans,[u,z])=>Math.min(ans,c*u+d*z),Infinity);
        floor+=cost(1,1);
        let keep=0n, drop=0n;
        for(const [c,d,w] of weights){
          target+=w*BigInt(cost(c,d));
          keep+=BigInt(c)*w; drop+=BigInt(d)*w;
        }
        if(keep) for(const t of sides[side]) if(labels[t]!==1) k[t]+=keep;
        if(drop) for(const t of sides[1-side]) if(labels[t]!==0) v[t]+=drop;
      }
      single=Math.max(floor,single);
    }
    guard(!prices.size,"Веса не относятся к выбранным сравнениям.");
    const caps=k.map((val,i)=>val>v[i]?val:v[i]).sort((a,b)=>a<b?1:a>b?-1:0);
    let used=0;
    while(target>0n && used<n) target-=caps[used++];
    guard(target<=0n);
    return {lower:Math.max(single,used),rejected};
  }

  async function verify(){
    const pin=el("Pin").value.trim();
    guard(/^[a-f0-9]{64}$/.test(pin),"Укажите доверенную контрольную сумму.");
    const [csv,anchor,proof]=await Promise.all(["Scores","Anchor","Proof"].map(read));
    guard(hex(await hash(anchor))===pin,"Контрольная сумма не совпала.");
    const a=object(anchor,"policy,root,schema,scores,top");
    const p=object(proof,"frontier,pin,rows,schema,signs");
    guard(a.schema==="reprocheck.public-review.v1" && p.schema===a.schema &&
      p.pin===pin && typeof a.policy==="string" && a.policy.trim() && /^[a-f0-9]{64}$/.test(a.root));
    guard(hex(await hash(csv))===a.scores,"Таблица не соответствует контрольной сумме.");
    const matrix=scores(csv);
    guard(Array.isArray(p.rows) && Array.isArray(p.frontier) && p.rows.length<=matrix.n &&
      p.frontier.length<=matrix.n && p.rows.every(r=>Array.isArray(r) && [0,1].includes(r[1])));
    await authenticate(matrix.n,a.root,p.rows,p.frontier);
    const flags=new Int8Array(matrix.n).fill(-1);
    for(const [i,flag] of p.rows) flags[i]=flag;
    let weights=[];
    if(el("Prices").files.length){
      const w=object(await read("Prices"),"pin,schema,terms");
      guard(w.schema==="reprocheck.review-bound.v1" && w.pin===pin,"Веса от другого доказательства.");
      weights=w.terms;
    }
    const {lower,rejected}=audit(matrix,a.top,flags,p.signs,weights);
    const size=p.rows.length;
    guard(lower<=size);
    return "Подтверждено сравнений "+fmt(a.top)+", значимых "+fmt(rejected)+". "+
      "Открыто меток "+fmt(size)+". "+(lower===size?"Доказан точный минимум.":
       "Нижняя граница "+fmt(lower)+". Минимальность не установлена.")+" Правило из файла — "+a.policy;
  }
  let generation=0;
  function clear(){
    generation++;
    el("Result").className="output"; put("Result","Выберите три файла и укажите контрольную сумму.");
  }
  const fields=["Scores","Anchor","Proof","Prices","Pin"];
  for(const id of fields) el(id).oninput=clear;
  el("Reset").onclick=()=>{for(const id of fields) el(id).value=""; clear();};
  el("Check").onclick=async()=>{
    const run=++generation;
    el("Result").className="output"; put("Result","Идёт проверка…");
    try{
      const result=await verify();
      if(run===generation){put("Result",result); el("Result").className="output ink";}
    } catch(error) {
      if(run===generation){put("Result","Отклонено. "+error.message); el("Result").className="output alert";}
    }
  };
})();
