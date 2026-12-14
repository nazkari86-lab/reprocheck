//! Local holder only. This code is excluded from the WebAssembly verifier.
use super::*;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Reference {
    labels: Vec<usize>,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Secret {
    pin: String,
    labels: Vec<usize>,
    masks: String,
}

fn prove(
    mut vals: Vec<u64>,
    mut masks: Vec<Scalar>,
    bits: usize,
    mut t: Transcript,
) -> Result<(String, Vec<CompressedRistretto>)> {
    ensure(vals.len() == masks.len(), "length")?;
    if vals.is_empty() {
        return Ok((String::new(), Vec::new()));
    }
    let n = vals.len();
    let count = n.next_power_of_two();
    vals.resize(count, 0);
    masks.resize(count, Scalar::ZERO);
    let (proof, mut pts) = RangeProof::prove_multiple_with_rng(
        &BulletproofGens::new(bits, count),
        &PedersenGens::default(),
        &mut t,
        &vals,
        &masks,
        bits,
        &mut rand_core::OsRng,
    )
    .map_err(|_| "generation failed")?;
    pts.truncate(n);
    Ok((hex::encode(proof.to_bytes()), pts))
}

fn values(p: &Panel, y: &[usize]) -> Result<Vec<u64>> {
    ensure(y.len() == p.rows.len(), "reference length")?;
    let mut result = Vec::new();
    for ((_, old, _), &key) in p.rows.iter().zip(y) {
        ensure(key < p.classes && key != *old, "invalid replacement")?;
        for v in 0..p.classes {
            if *old != v {
                result.push(u64::from(v == key));
            }
        }
    }
    Ok(result)
}

type Enrollment = (Vec<u8>, Vec<u8>);

pub fn enroll(panel_bytes: &[u8], reference: &[u8]) -> Result<Enrollment> {
    let (first, _) = enroll_tables(panel_bytes, None, reference)?;
    Ok(first)
}

/// Link the same one-hot cells to two public tables with different fixed scores.
/// The holder cannot supply external masks or use these masks for new values.
pub fn enroll_pair(
    left: &[u8],
    right: &[u8],
    reference: &[u8],
) -> Result<(Enrollment, Enrollment)> {
    same_rows(left, right)?;
    let (first, second) = enroll_tables(left, Some(right), reference)?;
    Ok((first, second.ok_or("missing table")?))
}

fn enroll_tables(
    panel_bytes: &[u8],
    other: Option<&[u8]>,
    reference: &[u8],
) -> Result<(Enrollment, Option<Enrollment>)> {
    let p = Panel::parse(panel_bytes)?;
    let r: Reference = parse(reference)?;
    let vals = values(&p, &r.labels)?;
    let width = p.classes - 1;
    let mut masks = Vec::new();
    let mut raw = Vec::new();
    for _ in &p.rows {
        let mut last = Scalar::ZERO;
        for _ in 1..width {
            let b = Scalar::random(&mut rand_core::OsRng);
            masks.push(b);
            raw.extend_from_slice(b.as_bytes());
            last -= b;
        }
        masks.push(last);
    }
    let bind = |table: &[u8]| -> Result<Enrollment> {
        let hash = sha(table);
        let (proof, pts) = prove(vals.clone(), masks.clone(), 8, membership(&hash))?;
        let mut cells = Vec::new();
        for chunk in pts.chunks_exact(width) {
            for q in &chunk[..width - 1] {
                cells.extend_from_slice(q.as_bytes());
            }
        }
        let a = Anchor {
            version: VERSION.into(),
            panel_sha256: hash,
            cells: hex::encode(cells),
            membership: proof,
        };
        let bytes = encode(&a);
        let s = Secret {
            pin: sha(&bytes),
            labels: r.labels.clone(),
            masks: hex::encode(&raw),
        };
        Ok((bytes, encode(&s)))
    };
    Ok((bind(panel_bytes)?, other.map(bind).transpose()?))
}

pub fn issue(
    panel_bytes: &[u8],
    anchor_bytes: &[u8],
    opening: &[u8],
    k: usize,
    mode: Mode,
) -> Result<Vec<u8>> {
    let p = Panel::parse(panel_bytes)?;
    let s: Secret = parse(opening)?;
    let a: Anchor = parse(anchor_bytes)?;
    ensure(
        a.version == VERSION
            && s.pin == sha(anchor_bytes)
            && a.panel_sha256 == sha(panel_bytes)
            && encode(&a) == anchor_bytes,
        "opening belongs to different enrollment",
    )?;
    let vals = values(&p, &s.labels)?;
    let w = p.classes - 1;
    let raw = unhex(&s.masks, 32 * (w - 1) * p.rows.len())?;
    let mut bytes = raw.chunks_exact(32);
    let pc = PedersenGens::default();
    let mut cells = Vec::new();
    let mut scores = p.fixed.clone();
    let mut blinds = vec![Scalar::ZERO; p.models.len()];
    for ((_, old, preds), row) in p.rows.iter().zip(vals.chunks_exact(w)) {
        let mut rest = Scalar::ZERO;
        let mut masks = Vec::new();
        for &bit in &row[..w - 1] {
            let buf = bytes
                .next()
                .ok_or("mask missing")?
                .try_into()
                .map_err(|_| "mask length")?;
            let b =
                Option::<Scalar>::from(Scalar::from_canonical_bytes(buf)).ok_or("mask format")?;
            rest -= b;
            cells.extend_from_slice(pc.commit(Scalar::from(bit), b).compress().as_bytes());
            masks.push(b);
        }
        masks.push(rest);
        for (j, &v) in preds.iter().enumerate() {
            if let Some(c) = col(v, *old) {
                scores[j] += row[c] as i64;
                blinds[j] += masks[c];
            }
        }
    }
    ensure(a.cells == hex::encode(cells), "opening does not match")?;
    let groups = model::rank(&scores, k)?;
    let plan = p.plan(&groups, k, mode)?;
    let mut vals = Vec::new();
    let mut masks = Vec::new();
    for Edge(i, j, t) in plan.edges {
        let slack = scores[i] - scores[j] - t;
        ensure(
            slack >= 0 && slack < 1i64 << plan.bits,
            "comparison outside bounds",
        )?;
        vals.push(slack as u64);
        masks.push(blinds[i] - blinds[j]);
    }
    let mut ticket = Ticket {
        version: VERSION.into(),
        pin: s.pin,
        top: k,
        mode,
        groups,
        proof: String::new(),
    };
    ticket.proof = prove(vals, masks, plan.bits, ranking(&ticket))?.0;
    Ok(encode(&ticket))
}
