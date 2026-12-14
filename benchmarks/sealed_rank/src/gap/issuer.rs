//! Only for the local holder. Never linked into the WebAssembly reader.
use super::*;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Key {
    labels: String,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Private {
    pin: String,
    answers: Vec<u8>,
    masks: String,
}

fn random() -> Scalar {
    Scalar::random(&mut rand_core::OsRng)
}

fn prove_set(
    gens: &PedersenGens,
    t: Transcript,
    p: &RistrettoPoint,
    set: &[u64],
    value: u64,
    r: Scalar,
) -> Result<Vec<u8>> {
    let index = set.iter().position(|&j| j == value).ok_or("no witness")?;
    let k = random();
    let mut shares = Vec::with_capacity(set.len());
    let mut nonces = Vec::with_capacity(set.len());
    let mut simulated = Scalar::ZERO;
    for (i, &j) in set.iter().enumerate() {
        if i == index {
            nonces.push(k * gens.B_blinding);
            shares.push((Scalar::ZERO, Scalar::ZERO));
        } else {
            let c = random();
            let z = random();
            nonces.push(z * gens.B_blinding - c * (p - Scalar::from(j) * gens.B));
            shares.push((c, z));
            simulated += c;
        }
    }
    let real = challenge(t, p, set, &nonces) - simulated;
    shares[index] = (real, k + real * r);
    let mut bytes = Vec::with_capacity(64 * set.len());
    for (c, z) in shares {
        bytes.extend_from_slice(c.as_bytes());
        bytes.extend_from_slice(z.as_bytes());
    }
    Ok(bytes)
}

pub fn enroll(panel: &[u8], key: &[u8], slot: &str) -> Result<(Vec<u8>, Vec<u8>)> {
    ensure(valid_slot(slot), "invalid slot")?;
    let v = View::read(panel)?;
    ensure(key.len() <= 262144 && object(key), "key size or format")?;
    let y: Key = parse(key)?;
    ensure(
        y.labels.len() == v.n && y.labels.bytes().all(|b| matches!(b, b'0' | b'1')),
        "invalid key",
    )?;
    let gens = PedersenGens::default();
    let mut cells = Vec::new();
    let mut answers = Vec::new();
    let mut masks = Vec::new();
    let mut witnesses = Vec::new();
    for &(row, _) in &v.positions {
        let bit = y.labels.as_bytes()[row] - b'0';
        let r = random();
        let p = gens.commit(Scalar::from(bit), r);
        cells.extend_from_slice(p.compress().as_bytes());
        masks.extend_from_slice(r.as_bytes());
        answers.push(bit);
        witnesses.push((row, p, bit, r));
    }
    let mut a = Enrollment {
        schema: SCHEMA.into(),
        slot: slot.into(),
        panel_sha256: v.digest.clone(),
        gap_mask: v.mask(),
        cells: hex::encode(cells),
        binary: String::new(),
    };
    let mut binary = Vec::new();
    for (row, p, bit, r) in witnesses {
        binary.extend(prove_set(&gens, a.row(row), &p, &[0, 1], bit.into(), r)?);
    }
    a.binary = hex::encode(binary);
    let anchor = encode(&a);
    let pin = sha(&anchor);
    read_anchor(&v, &anchor, &pin, &gens)?;
    Ok((
        anchor,
        encode(&Private {
            pin,
            answers,
            masks: hex::encode(masks),
        }),
    ))
}

pub fn issue(panel: &[u8], anchor: &[u8], pin: &str, private: &[u8]) -> Result<Vec<u8>> {
    let v = View::read(panel)?;
    let gens = PedersenGens::default();
    let (_, points) = read_anchor(&v, anchor, pin, &gens)?;
    ensure(private.len() <= 4096, "private length")?;
    let s: Private = parse(private)?;
    ensure(
        private == encode(&s) && s.pin == pin && s.answers.len() == points.len(),
        "private context",
    )?;
    let masks = unhex(&s.masks, 32 * points.len())?;
    let mut hits = 0;
    let mut total = Scalar::ZERO;
    for (i, &(_, first)) in v.positions.iter().enumerate() {
        let bit = s.answers[i];
        let r = scalar(&masks[32 * i..32 * (i + 1)])?;
        ensure(
            bit <= 1 && gens.commit(Scalar::from(bit), r) == points[i],
            "wrong opening",
        )?;
        hits += usize::from(first == bit);
        total += if first == 1 { r } else { -r };
    }
    let mut result = Report {
        schema: SCHEMA.into(),
        pin: pin.into(),
        certified: v.accepts(hits),
        proof: String::new(),
    };
    result.proof = hex::encode(prove_set(
        &gens,
        result.transcript(),
        &v.score(&points, &gens),
        &v.allowed(result.certified),
        hits as u64,
        total,
    )?);
    Ok(encode(&result))
}
