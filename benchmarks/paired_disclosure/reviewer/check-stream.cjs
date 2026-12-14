"use strict";
const readline = require("node:readline");
const assert = require("node:assert/strict");
const {verify} = require("./check.js");

async function run() {
  let passed=0, invalid=0;
  for await (const line of readline.createInterface({input:process.stdin})) {
    const [anchor,witness,reference] = JSON.parse(line);
    const pin = anchor.certificate_sha256;
    const result = await verify(anchor,witness,pin);
    assert.equal(result.decision,reference.decision);
    assert.equal(result.opened,reference.opened);
    assert.ok(Math.abs(result.pMin-reference.p_min)<1e-13);
    assert.ok(Math.abs(result.pMax-reference.p_max)<1e-13);
    passed++;
    if (passed<=4) {
      await assert.rejects(verify(anchor,witness,"0".repeat(64)));
      await assert.rejects(verify({...anchor,context:"changed"},witness,pin));
      await assert.rejects(verify(anchor,{...witness,decision:witness.decision==="reject"?"retain":"reject"},pin));
      await assert.rejects(verify(anchor,{...witness,frontier:[...witness.frontier,"0".repeat(64)]},pin));
      invalid+=4;
    }
    if (witness.rows.length) {
      witness.rows[0][1]^=1;
      await assert.rejects(verify(anchor,witness,pin));
      invalid++;
    }
  }
  assert.ok(passed>0);
  console.log(JSON.stringify({verified:passed, invalid_rejected:invalid}));
}
run().catch(error=>{console.error(error); process.exitCode=1;});
