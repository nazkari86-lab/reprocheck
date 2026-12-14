// The archive is a demonstration. An outside reader must bring their own pin.
const pinned=(()=>{
  const root=el("Packets").dataset.root;
  const packets=JSON.parse(atob(el("Packets").textContent));
  const entries=new Map(packets.map(e=>[JSON.parse(e[1]).slot,e]));
  const bytes=new TextEncoder();
  const status=(id,s,msg)=>{el(id).dataset.state=s;el(id).textContent=msg;};
  const hash=async s=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes.encode(s))),x=>x.toString(16).padStart(2,"0")).join("");
  let compiled,epoch=0,revision=0;
  el("Root").textContent=root;
  async function roster(list){
    let prev="",s="";
    for(const packet of list){
      check(Array.isArray(packet)&&packet.length===4&&packet.every(x=>typeof x==="string"));
      const slot=JSON.parse(packet[1]).slot;
      check(typeof slot==="string"&&/^[-a-zA-Z0-9._/]{1,128}$/.test(slot)&&slot>prev&&/^[a-f0-9]{64}$/.test(packet[2]));
      s+=slot+" "+packet[2]+"\n";prev=slot;
    }
    return await hash(s)===root;
  }
  async function verifyPacket(entry,pin){
    check(Array.isArray(entry)&&entry.length===4&&entry.every(x=>typeof x==="string")&&entry[2]===pin);
    if(!compiled)compiled=WebAssembly.compile(Uint8Array.from(atob(document.getElementById("srModule").textContent),x=>x.charCodeAt(0)));
    const raw=bytes.encode(JSON.stringify(entry));
    let instance;
    const mem=(p,n)=>new Uint8Array(instance.exports.memory.buffer,p,n);
    instance=await WebAssembly.instantiate(await compiled,{env:{
      random_fill(p,n){crypto.getRandomValues(mem(p,n));},
      read_request(p,n){check(n===raw.length);mem(p,n).set(raw);}
    }});
    return instance.exports.verify_gap_request(raw.length);
  }
  const verdict=v=>v===2?"разрыв от двух баллов подтверждён":"судья воздержался";
  function matchArchive(slot,code){
    const [,d,,actual]=rows[slot];
    const spec=verify(d,1).optimal;
    check(code===1+Number(spec.gaps.includes(actual)));
    return spec.gaps.length>0;
  }
  function update(){
    epoch++;
    const id=pick.value,entry=entries.get(id);
    el("Slot").textContent=label(id);
    el("Pin").textContent=entry[2];
    const isArchive=known()===1&&current===rows[id][3];
    el("Archive").textContent=(isArchive?"":"Ниже выбран другой сценарий. ")+"Проверяем исходную квитанцию для одного известного ответа. Можно ли изменить решение, сохранив доказательство?";
    status("Proof","idle","");
  }
  async function one(flip){
    const now=++epoch,id=pick.value,packet=entries.get(id);
    status("Proof","running","Идёт проверка…");
    try{
      check(await roster(packets));
      const code=await verifyPacket(packet,packet[2]);
      const both=matchArchive(id,code);
      if(flip){
        const copy=packet.slice(),report=JSON.parse(copy[3]);
        report.certified=!report.certified;copy[3]=JSON.stringify(report);
        check(await verifyPacket(copy,packet[2])===0);
      }
      if(now!==epoch)return;
      if(flip)status("Proof","error","Подмена отклонена. "+(both?"По одним прогнозам оба ответа возможны. Доказательство подходит только к исходному решению.":"Правило вообще не допускает подтверждения при таком числе разногласий."));
      else status("Proof","ok","Проверено по отпечатку. Решение верно для зафиксированных ответов — "+verdict(code)+".");
    }catch{
      if(now===epoch)status("Proof","error","Не удалось подтвердить исходную квитанцию или контрольную проверку. Проверьте файл и поддержку WebAssembly.");
    }
  }
  el("Check").onclick=()=>one(false);
  el("Flip").onclick=()=>one(true);
  let stop=false;
  el("Batch").onclick=async()=>{
    if(el("Batch").dataset.running==="1"){stop=true;return;}
    stop=false;
    const button=el("Batch"),progress=el("Progress");
    button.dataset.running="1";button.textContent="Остановить";el("Omit").disabled=true;
    progress.value=0;progress.hidden=false;
    status("BatchResult","running","Сверяем отпечаток списка…");
    try{
      check(await roster(packets));
      let n=0,total=0;
      for(const [id,entry] of entries){
        if(stop){status("BatchResult","idle","Проверка остановлена. Проверено "+n+" из "+packets.length+".");return;}
        const code=await verifyPacket(entry,entry[2]);
        matchArchive(id,code);
        total+=Number(code===2);
        progress.value=++n;
        if(n%4===0){
          status("BatchResult","running","Проверено "+n+" из "+packets.length+".");
          await new Promise(r=>setTimeout(r,0));
        }
      }
      check(n===packets.length);
      status("BatchResult","ok","Все "+n+" квитанций проверены. Подтверждений — "+total+", отказов — "+(n-total)+".");
    }catch{
      status("BatchResult","error","Весь список подтвердить не удалось. Успешных проверок — "+progress.value+".");
    }finally{
      progress.hidden=true;button.dataset.running="0";button.textContent="Проверить все 346";el("Omit").disabled=false;
    }
  };
  el("Omit").onclick=async()=>{
    const missed=entries.get(start);
    try{
      el("Batch").disabled=true;
      check(await roster(packets)&&await verifyPacket(missed,missed[2])===1);
      const subset=packets.filter(x=>x!==missed);
      check(!await roster(subset));
      status("BatchResult","error","Пропуск обнаружен. Убрали отказ "+label(start)+". Осталось "+subset.length+" квитанций, отпечаток списка изменился.");
    }catch{status("BatchResult","error","Не удалось проверить исходный список или контрольный пропуск.");}
    finally{el("Batch").disabled=false;}
  };
  el("Export").onclick=()=>save("gap-proof.json",JSON.stringify(entries.get(pick.value)));
  el("Expected").oninput=el("Upload").onchange=()=>{revision++;status("External","idle","");};
  el("Inspect").onclick=async()=>{
    const id=++revision,pin=el("Expected").value.trim(),file=el("Upload").files[0];
    if(!file||file.size>1500000||!(/^[a-f0-9]{64}$/.test(pin))){
      status("External","error","Выберите файл до 1,5 МБ и введите 64 символа отпечатка в нижнем регистре.");return;
    }
    try{
      const packet=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()));
      const code=await verifyPacket(packet,pin);
      if(id!==revision)return;
      if(!code){status("External","error","Проверка отклонена. Сверьте исходный файл и доказательство.");return;}
      status("External","ok","Проверено для "+JSON.parse(packet[1]).slot+" — "+verdict(code)+".");
    }catch{if(id===revision)status("External","error","Проверка не завершена. Сверьте отпечаток, формат файла и поддержку WebAssembly.");}
  };
  return update;
})();
