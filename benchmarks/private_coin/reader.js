(() => {
  "use strict";
  const el = id => document.getElementById("pc" + id);
  const data = JSON.parse(atob(el("Data").textContent));
  const put = (id, text) => {el(id).textContent = text;};
  const check = ok => {if (!ok) throw new Error("Нарушено равенство в расчётах");};
  const indices = n => Array.from({length:n}, (_, i) => i);
  const gcd = (a,b) => {while (b) [a,b] = [b,a%b]; return a;};
  const lcm = (a,b) => a / gcd(a,b) * b;
  const frac = x => {
    const [n, d = 1n] = String(x).split("/").map(BigInt);
    check(d > 0n);
    return [n,d];
  };
  const scale = xs => xs.reduce((s,x) => lcm(s,frac(x)[1]),1n);
  const integer = (x,unit) => {
    const [n,d] = frac(x);
    check(unit%d === 0n);
    return n*(unit/d);
  };
  const equals = (x,top,bot) => {
    const [n,d] = frac(x);
    check(n*bot === top*d);
  };
  const dec = n => Number(n).toFixed(2).replace(".",",");
  const pct = n => dec(n*100)+" %";
  const scores = ["deterministic","preserve","unrestricted","fair_preserve","fair_unrestricted"];
  function summarize(pair,q) {
    const tasks = Object.values(data.study[pair]), rules = data.rules[q];
    const total = tasks.length, taskUnit = tasks.reduce((s,t) => lcm(s, BigInt(t.length)),1n);
    const mass = scores.map(() => new Map());
    let n=0, forced=0, missed=0;
    for (const panels of tasks) {
      const w = taskUnit/BigInt(panels.length);
      for (const [d,g] of panels) {
        const r=rules[d];
        ++n;
        if (frac(r.unrestricted.fair_probability)[0] === 0n) {
          ++forced;
          if (g>=2) ++missed;
        }
        [Number(r.deterministic.includes(g)),r.preserve.probabilities[g],r.unrestricted.probabilities[g],
         r.preserve.fair_probability,r.unrestricted.fair_probability].forEach((v,i) => {
           mass[i].set(v,(mass[i].get(v)||0n)+w);
         });
      }
    }
    const result = mass.map((m,i) => {
      const unit=scale(Array.from(m.keys())), bottom=unit*taskUnit*BigInt(total);
      let top=0n;
      for (const [v,weight] of m) top+=integer(v,unit)*weight;
      equals(data.metrics[pair][q][scores[i]],top,bottom);
      return Number(top*1000000000000n/bottom)/1e12;
    });
    return {result,n,forced,missed,total};
  }
  function prove(r,d,q,mode) {
    const fixed = new Set(mode==="preserve" ? r.deterministic : []);
    const channel=r[mode], ps=channel.probabilities, size=scale(Object.values(ps));
    check(String(size)===channel.denominator);
    const keys=indices(d+1).filter(g=>(d-g)%2===0), p=indices(d+1).map(()=>0n);
    check(Object.keys(ps).length===keys.length);
    for (const g of keys) {
      p[g]=integer(ps[g],size);
      check(p[g]>=0n && p[g]<=size && (g>=2 || p[g]===0n) && (!fixed.has(g) || p[g]===size));
    }
    const weights=p.map(()=>0n);
    let w=1n;
    for (let t=0;t<=d;++t) {
      weights[Math.abs(2*t-d)]+=w;
      w=w*BigInt(d-t)/BigInt(t+1);
    }
    const objective=weights.reduce((s,x,g)=>s+x*p[g],0n);
    equals(channel.fair_probability,objective,size*(1n<<BigInt(d)));
    const den=scale(Object.values(channel.dual));
    const dual=new Map(Object.entries(channel.dual).map(([k,x])=>[k,integer(x,den)]));
    function take(k) {
      if (!dual.has(k)) return 0n;
      const v=dual.get(k);
      check(v>0n);
      dual.delete(k);
      return v;
    }
    const levels=keys.filter(g=>g>=2);
    const prices=p.map(()=>0n);
    let cost=0n;
    for (const g of levels) {
      if (fixed.has(g)) cost+=weights[g]*den;
      else cost+=(prices[g]=take("box/"+g));
    }
    const v=BigInt(q)-1n;
    for (let known=0;known<Math.min(2,d);++known) {
      const n=d-1-known, all=BigInt(q)**BigInt(n);
      for (let h=0;h<=n;++h) {
        let coeff=[1n];
        for(let t=0;t<n;++t) {
          const next=indices(t+2).map(()=>0n);
          for(let i=0;i<=t;++i){
            next[i]+=coeff[i]*(t<h ? 1n : v);
            next[i+1]+=coeff[i]*(t<h ? v : 1n);
          }
          coeff=next;
        }
        for(let j=0;j<=known;++j) {
          const rows=[0,1].map(x=>{
            const row=p.map(()=>0n);
            coeff.forEach((z,t)=>{row[Math.abs(2*(t+j+x)-d)]+=z;});
            return row;
          });
          for(let dir=0;dir<=1;++dir) {
            const id=[j,h,dir].join("/")+"/", main=known===Math.min(1,d-1);
            const lo=main ? take(id+"lo"):0n, hi=main ? take(id+"hi"):0n;
            cost+=hi*all;
            let sum=0n;
            for(const g of levels) {
              const a=5n*rows[dir][g]-4n*rows[1-dir][g];
              sum+=a*p[g];
              if (fixed.has(g)) cost-=a*(hi-lo);
              else prices[g]+=a*(hi-lo);
            }
            check(sum>=0n && sum<=all*size);
          }
        }
      }
    }
    check(!dual.size && cost*size===objective*den);
    check(levels.every(g=>fixed.has(g)||prices[g]>=weights[g]*den));
  }
  function show(){
    const pair=el("Pair").value;
    el("Q").disabled=pair==="initial";
    if (el("Q").disabled) el("Q").value="3";
    const q=el("Q").value;
    const {result,n,forced,missed,total}=summarize(pair,q);
    const delta=result[1]-result[0];
    put("Rule",pair==="initial" ? "В первом опыте диапазон задан заранее. Выберите выборку 1, чтобы его изменить." : "Чем шире диапазон, тем больше исходных знаний читателя должен учитывать судья.");
    put("Base", "Ожидаемая доля подтверждений · "+total+(total===43 ? " задачи" : " задач"));
    el("Rows").replaceChildren();
    ["Без случайного выбора","С сохранением подтверждений","С полной перенастройкой"].forEach((name,i)=>{
      const row=document.createElement("div"), label=document.createElement("b");
      label.textContent=pct(result[i]);
      row.append(name,label);
      const bar=document.createElement("i"), fill=document.createElement("span");
      bar.setAttribute("aria-hidden","true");
      fill.style.width=(result[i]*100)+"%";
      bar.append(fill);
      el("Rows").append(row,bar);
    });
    put("Delta", "Прирост с сохранением "+(delta>0?"+":"")+dec(100*delta)+" п. п.");
    put("Count",forced+" из "+n);
    put("Why","В этих мини-тестах любое допустимое правило обязано молчать. В "+missed+" из них разрыв действительно был не меньше двух баллов.");
    put("Fair","При равновероятных ключах второе и третье правила дали бы в среднем "+pct(result[3])+" и "+pct(result[4])+" соответственно.");
    const target=pair==="initial" ? "Цель первого опыта достигнута. Заранее заданный порог прироста составил 1 п. п." :
      q==="6" ? "Общая цель не достигнута. При одном и том же диапазоне требовался прирост хотя бы на 1 п. п. для каждой пары. Первая дала +3,54 п. п., вторая только +0,47 п. п." :
      q==="10" ? "Проверка при самом широком диапазоне. На второй паре добавление случайного выбора с сохранением прежних подтверждений не дало прироста." :
      "Повторная проверка при исходном диапазоне. На обеих парах полная перенастройка выигрывает при равновероятных ключах и проигрывает на опубликованных ответах.";
    put("Verdict",target);
  }
  function example(){
    const g=el("Gap").value, successes=Number(integer(data.rules[3][6].preserve.probabilities[g],23n));
    el("Cells").replaceChildren(...indices(23).map(i=>{
      const tile=document.createElement("span");
      if (i<successes) tile.className="pcYes";
      return tile;
    }));
    put("Odds","Подтверждение в "+successes+" случаях из 23 ("+pct(successes/23)+").");
  }
  function stress() {
    const step=BigInt(el("Change").value), weight=indices(64), base=[], actual=[];
    const bits=x=>x.toString(2).replaceAll("0","").length;
    const refuse=[0n,0n];
    for (const x of weight) {
      base[x]=1000000n*(1n<<BigInt(4-bits(x>>2)));
      actual[x]=base[x]+(bits(x)%2 ? -step : step);
      check(actual[x]>0n);
      const p=integer(data.rules[3][6].preserve.probabilities[Math.abs(6-2*bits(x))],23n);
      if ((x&1)===0) refuse[(x>>1)&1]+=actual[x]*(23n-p);
    }
    for (const j of indices(6)) {
      for(const x of weight) {
        const y=x^(1<<j);
        check(actual[x]+actual[y]===base[x]+base[y]);
      }
    }
    const bad=4n*refuse[1]>5n*refuse[0];
    check(bad===(step>0n));
    const ratio=(Number(refuse[1])/Number(refuse[0])).toFixed(9).replace(".",",");
    el("Reveal").dataset.bad=String(bad);
    put("Marg","Совпали все 6 распределений по пяти вопросам. Изменение вероятности каждого ключа по модулю — "+["0","1/324 000 000","1/648"][el("Change").selectedIndex]+".");
    put("Ratio","Если первый ответ в пользу второй модели, отказ умножает шансы правоты первой модели на втором вопросе на "+ratio+". "+(bad?"Предел 1,25 нарушен.":"Ровно на пределе 1,25."));
  }
  el("Change").onchange=stress;
  stress();
  el("Pair").onchange=el("Q").onchange=show;
  el("Compare").onclick=()=>{el("Pair").value="transfer"; el("Q").value="6"; show();};
  el("Again").onclick=()=>{el("Pair").value="repeat"; show();};
  el("Gap").onchange=example;
  el("Check").onclick=()=>{
    try {
      let count=0, tests=0;
      for (const [q,table] of Object.entries(data.rules)) {
        table.forEach((r,d)=>{
          for (const mode of ["preserve","unrestricted"]) {prove(r,d,q,mode); ++count;}
        });
      }
      for (const [pair,metric] of Object.entries(data.metrics)) {
        for (const q of Object.keys(metric)) {summarize(pair,q); ++tests;}
      }
      check(count===198 && tests===7);
      put("Verification","Проверены 198 границ. Для каждого правила совпали достижимое значение и верхняя оценка. Все 7 сравнений пересчитаны точно.");
    } catch (_) {put("Verification","Проверка не пройдена. Расчёты или границы расходятся.");}
  };
  show();
  example();
})();
