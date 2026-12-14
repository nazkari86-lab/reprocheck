// Read-only cross-check of this specific research archive. No Rust or Wasm.
// Uses the operations defined in https://merlin.cool/transcript/ops.html
// and the 128-bit STROBE 1.0.2 framing. Only the final 64 output bytes are used.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { endianness } from 'node:os';
import { ristretto255 } from '@noble/curves/ed25519.js';
import { keccakP, sha3_512 } from '@noble/hashes/sha3.js';

assert.equal(endianness(), 'LE', 'Keccak lane encoding requires little endian');
const sha = s => createHash('sha256').update(s).digest('hex');
const json = JSON.stringify;
const order = 2n ** 252n + 27742317777372353535851937790883648493n;
const little = bytes => BigInt('0x' + Buffer.from(bytes).reverse().toString('hex'));
const le32 = n => { const b = Buffer.alloc(4); b.writeUInt32LE(n); return b; };
const Point = ristretto255.Point;
const G = Point.BASE;
// v1.9.7 raw 64-byte Ristretto MAP. The RFC 9380 hasher would expand twice.
const H = Point.hashToCurve(sha3_512(G.toBytes()));
H.precompute(8);
const mulG = [Point.ZERO];
for (let j = 1; j <= 32; j++) mulG.push(mulG[j - 1].add(G));

function transcript(domain, fields) {
  const lanes = new Uint32Array(50);
  const b = new Uint8Array(lanes.buffer);
  b.set([1,168,1,0,1,96,...Buffer.from('STROBEv1.0.2')]);
  keccakP(lanes);
  let pos = 0, begin = 0;
  function permute() {
    b[pos] ^= begin;
    b[pos + 1] ^= 4;
    b[167] ^= 128;
    keccakP(lanes);
    pos = begin = 0;
  }
  function write(v) {
    b[pos++] ^= v;
    if (pos === 166) permute();
  }
  function operation(flags, data) {
    const old = begin;
    begin = pos + 1;
    write(old);
    write(flags);
    for (const x of data) write(x);
  }
  function tag(label, size) {
    operation(18, [...Buffer.from(label), ...le32(size)]);
  }
  operation(18, Buffer.from('Merlin v1.0'));
  for (const [label, value] of [['dom-sep', domain], ...fields]) {
    const data = Buffer.from(value);
    tag(label, data.length);
    operation(2, data);
  }
  tag('challenge', 64);
  operation(7, []);
  if (pos !== 0) permute();
  return little(b.subarray(0,64)) % order;
}

function decode(text, n) {
  assert.equal(typeof text, 'string');
  assert.equal(text.length, n * 2);
  const buf = Buffer.from(text, 'hex');
  assert.equal(buf.toString('hex'), text);
  return buf;
}

let branches = 0;
function proveCheck(domain, fields, C, choices, raw) {
  assert(choices.length > 0);
  const proof = decode(raw, choices.length * 64);
  const data = [...fields, ['commitment', C.toBytes()], ['options', json(choices)]];
  let sum = 0n;
  choices.forEach((j,i) => {
    const c = little(proof.subarray(i*64,i*64+32));
    const z = little(proof.subarray(i*64+32,i*64+64));
    assert(c < order && z < order);
    sum += c;
    const Q = C.subtract(mulG[j]);
    const nonce = H.multiplyUnsafe(z).subtract(Q.multiplyUnsafe(c));
    data.push(['nonce', nonce.toBytes()]);
    branches++;
  });
  return sum % order === transcript('ReproCheck/pinned-gap/' + domain + '/v1', data);
}

const [dir, expected] = process.argv.slice(2);
const archive = join(dir,'pinned_gap');
const original = name => readFileSync(join(dir, 'conditional_gap', name + '.json'));
const forecast = original('forecast'), observed = original('observed');
assert.equal(sha(forecast),'be95bb909c225ae87408e7f9dda681cc42b2083cefeea0b992b7a77512f55120');
assert.equal(sha(observed),'6744539574e72820649c443f4e31a757c6dd8fa3652dff553427e929d8966df4');
const {panels, rules} = JSON.parse(forecast), {gaps} = JSON.parse(observed);
const slots = Object.keys(panels).sort();
const packets = JSON.parse(readFileSync(join(archive,'packets.json')));
assert.equal(packets.length, slots.length);
const list = packets.map((entry,i) => {
  assert.equal(entry.length,4);
  assert.equal(sha(entry[1]),entry[2]);
  return slots[i] + ' ' + entry[2] + '\n';
}).join('');
assert.equal(sha(list),expected);
assert.equal(list,readFileSync(join(archive,'roster.txt'),'utf8'));

const schema = 'reprocheck.pinned-gap/1';
let issued = 0, cells = 0, controls = 0;
for (const [index, entry] of packets.entries()) {
  const [p,a,pin,r] = entry;
  const slot = slots[index], [n,d] = panels[slot];
  const {rows} = JSON.parse(p);
  assert.equal(json({models:['REPTree','NaiveBayes'],rows})+'\n',p);
  assert.equal(rows.length,n);
  const allowed = rules[d+'/1'].optimal.gaps;
  const mask = allowed.reduce((v,g) => v + 2**g,0);
  const {cells:encoded,binary} = JSON.parse(a);
  assert.equal(json({schema,slot,panel_sha256:sha(p),gap_mask:mask,cells:encoded,binary}),a);
  const points = decode(encoded,32*d);
  decode(binary,128*d);
  const item = json([schema,slot,sha(p),mask,encoded]);
  let total = Point.ZERO;
  const unique = new Set();
  for (const [i,pred] of rows.entries()) {
    assert(/^[01]{2}$/.test(pred));
    if (pred[0] === pred[1]) continue;
    const offset = unique.size;
    const C = Point.fromBytes(points.subarray(offset*32,offset*32+32));
    assert(!C.equals(G) && !C.equals(Point.ZERO) && !unique.has(C.toHex()));
    unique.add(C.toHex());
    const pos = Buffer.alloc(8);
    pos.writeBigUInt64LE(BigInt(i));
    const fragment = binary.slice(offset*256,offset*256+256);
    assert(proveCheck('binary',[['statement',item],['row',pos]],C,[0,1],fragment));
    total = total.add(pred[0]==='1' ? C : G.subtract(C));
    cells++;
  }
  assert.equal(unique.size,d);
  const {certified, proof} = JSON.parse(r);
  assert.equal(json({schema,pin,certified,proof}),r);
  assert.equal(certified,allowed.includes(gaps[slot]));
  const options = [];
  for (let t=0;t<=d;t++) if (allowed.includes(Math.abs(d-2*t))===certified) options.push(t);
  const statement = [['statement',json([schema,pin,certified])]];
  assert(proveCheck('outcome',statement,total,options,proof));
  // Same length and canonical scalars. Change only the first response's low bit.
  const edited = Buffer.from(proof,'hex');
  edited[32] ^= 1;
  assert(!proveCheck('outcome',statement,total,options,edited.toString('hex')));
  controls++;
  issued += Number(certified);
}
console.log('PASS JS archive',packets.length,'certified',issued,'abstained',packets.length-issued,
            'cells',cells,'altered responses rejected',controls,'total branches including controls',branches);
