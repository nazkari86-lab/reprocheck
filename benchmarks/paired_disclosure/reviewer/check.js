/* Standalone verifier for reprocheck.paired-witness.v1.
 * Uses only Web Crypto and exact integers. No Python result or cutoff is read. */
const pairedReview = (() => {
  "use strict";
  const enc = new TextEncoder();
  const hash = async bytes => new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const hex = bytes => Array.from(bytes, b => b.toString(16).padStart(2,"0")).join("");
  function requireThat(ok, message = "Неверный формат доказательства") {
    if (!ok) throw new Error(message);
  }
  function decode(s, len) {
    requireThat(typeof s === "string" && s.length === len*2 && !/[^a-f0-9]/.test(s));
    return Uint8Array.from(s.match(/../g), h => parseInt(h,16));
  }
  function shape(obj, names) {
    requireThat(obj && typeof obj === "object" && !Array.isArray(obj) &&
      JSON.stringify(Object.keys(obj).sort()) === JSON.stringify(names.sort()));
  }
  // Direct integer binomial sum. p = numerator / 2^m.
  function tail(x,y) {
    const m = x+y, denominator = 1n << BigInt(m);
    let term = 1n, sum = 1n;
    for (let j=1; j<=Math.min(x,y); ++j) {
      term = term * BigInt(m-j+1) / BigInt(j);
      sum += term;
    }
    const numerator = 2n*sum > denominator ? denominator : 2n*sum;
    // For display only. Threshold comparisons below never use floating point.
    const shift = Math.max(0,numerator.toString(2).length-53);
    const approx = Number(numerator >> BigInt(shift)) / 2**(m-shift > 1023 ? 1023 : m-shift)
      / 2**Math.max(0,m-shift-1023);
    return {numerator, denominator, approx};
  }
  function rejects(value, alpha) {
    return value.numerator * 10n**BigInt(alpha.length-2) <=
      value.denominator * BigInt(alpha.slice(2));
  }
  function bounds({a,b,n,alpha}, cells) {
    const [neither, onlyB, onlyA, both] = cells;
    const lo = Math.max(both, a+b-n+neither), hi = Math.min(a-onlyA,b-onlyB);
    requireThat(lo<=hi, "Строки противоречат итоговым числам");
    const min = tail(a-hi,b-hi), max = tail(a-lo,b-lo);
    const decision = rejects(max,alpha) ? "reject" : rejects(min,alpha) ? "undetermined" : "retain";
    return {lo, hi, pMin:min.approx, pMax:max.approx, decision};
  }
  async function verify(anchor,witness,pin) {
    requireThat(globalThis.crypto?.subtle, "Нужен браузер с Web Crypto в защищённом контексте");
    const fields = ["schema_version","n","a","b","root","alpha","context","certificate_sha256"];
    if (anchor && Object.hasOwn(anchor,"audit_sha256")) {
      fields.push("audit_sha256");
      requireThat(Array.isArray(anchor.audit_sha256) && anchor.audit_sha256.length===2);
      anchor.audit_sha256.forEach(x=>decode(x,32));
    }
    shape(anchor,fields);
    shape(witness,["schema_version","anchor_sha256","decision","rows","frontier"]);
    const {n,a,b,context,alpha,root,certificate_sha256:digest} = anchor;
    const {rows,frontier,decision} = witness;
    requireThat(anchor.schema_version==="reprocheck.paired-anchor.v1" &&
      witness.schema_version==="reprocheck.paired-witness.v1" &&
      [n,a,b].every(Number.isSafeInteger) && n>=1 && n<=20000 &&
      a>=0 && a<=n && b>=0 && b<=n && typeof context==="string" &&
      context.trim().length && [...context].length<=512 && !/[\uD800-\uDFFF]/u.test(context) &&
      typeof alpha==="string" && /^0\.\d{1,9}$/.test(alpha) && BigInt(alpha.slice(2))>0n &&
      Array.isArray(rows) && rows.length<=n && Array.isArray(frontier) && frontier.length<=n &&
      ["reject","retain"].includes(decision));
    decode(root,32);
    const canonical = JSON.stringify({...anchor,certificate_sha256:""},fields.sort());
    requireThat(pin===digest && hex(await hash(enc.encode(canonical)))===digest &&
      witness.anchor_sha256===digest, "Контрольная сумма не совпала с доверенной");
    const cells=await authenticate(n,root,rows,frontier);
    const result = bounds(anchor,cells);
    requireThat(result.decision===decision,"Строки не подтверждают заявленный вывод");
    // With k rows no opening can move either endpoint by more than k.
    // Try the most favourable possible endpoint with one fewer row.
    if (rows.length) {
      const k = rows.length-1, lo = Math.max(0,a+b-n), hi = Math.min(a,b);
      requireThat(k<=hi-lo,"Есть лишние строки");
      const best = decision==="reject" ? lo+k : hi-k;
      requireThat(rejects(tail(a-best,b-best),alpha)!==(decision==="reject"),"Есть лишние строки");
    }
    return {...result, cells, opened:rows.length, linked:Boolean(anchor.audit_sha256)};
  }
  async function authenticate(n,root,rows,frontier) {
    let tree = new Map(), prev = -1, cursor = 0;
    const cells = [0,0,0,0];
    for (const row of rows) {
      requireThat(Array.isArray(row) && row.length===3);
      const [id,code,nonce] = row;
      requireThat(Number.isInteger(id) && prev<id && id<n && [0,1,2,3].includes(code));
      const data = new Uint8Array(22);
      new DataView(data.buffer).setUint32(1,id,false);
      data[5]=code; data.set(decode(nonce,16),6);
      tree.set(id,hash(data));
      cells[code]++; prev=id;
    }
    for (let width=n; tree.size && width>1; width=Math.ceil(width/2)) {
      const parents = new Map();
      const indices = [...tree.keys()].sort((x,y)=>x-y);
      for (const i of indices) {
        const other = i^1;
        if (other<width && !tree.has(other)) tree.set(other,decode(frontier[cursor++],32));
      }
      for (const i of indices) {
        const j = i>>1;
        if (parents.has(j)) continue;
        const left = await tree.get(j*2);
        const right = await tree.get(j*2+1);
        parents.set(j, right ? hash(Uint8Array.of(1,...left,...right)) : left);
      }
      tree = parents;
    }
    requireThat(cursor===frontier.length && (!tree.size || hex(await tree.get(0))===root),
      "Строки не соответствуют зафиксированному набору");
    return cells;
  }
  return {verify, bounds, tail, rejects, authenticate, hex, hash};
})();
if (typeof module!=="undefined") module.exports = pairedReview;
