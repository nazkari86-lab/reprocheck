//! A single verifiable release under the frozen conditional-gap default policy.
//! The pin authenticates a particular enrollment only if obtained independently.
use super::*;
use curve25519_dalek::traits::VartimeMultiscalarMul;
#[cfg(not(target_arch = "wasm32"))]
mod issuer;
#[cfg(not(target_arch = "wasm32"))]
pub use issuer::{enroll, issue};

const SCHEMA: &str = "reprocheck.pinned-gap/1";
// Bit g of row d means that |2t-d|=g is certified. Checked for all d,t by
// tests/gap.rs against the independently replayable 0.49 forecast.
const MASKS: [u64; 33] = [
    0x0,
    0x0,
    0x0,
    0x0,
    0x4,
    0x0,
    0x44,
    0x8,
    0x114,
    0x88,
    0x514,
    0xa28,
    0x1454,
    0x2a28,
    0x5454,
    0x88a8,
    0x15154,
    0x2a8a8,
    0x55154,
    0xa82a8,
    0x154554,
    0x2aa2a8,
    0x554554,
    0xaaa2a8,
    0x1554554,
    0x2a08aa8,
    0x5551554,
    0xaaa8aa8,
    0x15551554,
    0x2aa82aa8,
    0x55551554,
    0xaaa22aa8,
    0x155545554,
];

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Table {
    models: [String; 2],
    rows: Vec<String>,
}

struct View {
    digest: String,
    n: usize,
    // (position, first prediction)
    positions: Vec<(usize, u8)>,
}

fn object(raw: &[u8]) -> bool {
    raw.iter().find(|b| !b.is_ascii_whitespace()) == Some(&b'{')
}

impl View {
    fn read(raw: &[u8]) -> Result<Self> {
        ensure(raw.len() <= 262144 && object(raw), "panel size or format")?;
        let p: Table = parse(raw)?;
        ensure(
            p.models[0] != p.models[1]
                && p.models.iter().all(|name| {
                    (1..=80).contains(&name.chars().count())
                        && name.trim() == name
                        && !name.chars().any(char::is_control)
                }),
            "model names",
        )?;
        ensure((1..=20000).contains(&p.rows.len()), "panel size")?;
        let mut positions = Vec::new();
        for (i, row) in p.rows.iter().enumerate() {
            match row.as_str() {
                "01" => positions.push((i, 0)),
                "10" => positions.push((i, 1)),
                "00" | "11" => (),
                _ => return Err("binary rows"),
            }
        }
        ensure(positions.len() <= 32, "too many disagreements")?;
        Ok(Self {
            digest: sha(raw),
            n: p.rows.len(),
            positions,
        })
    }
    fn mask(&self) -> u64 {
        MASKS[self.positions.len()]
    }
    fn accepts(&self, hits: usize) -> bool {
        self.mask() >> (2 * hits).abs_diff(self.positions.len()) & 1 == 1
    }
    fn allowed(&self, bit: bool) -> Vec<u64> {
        (0..=self.positions.len())
            .filter(|&i| self.accepts(i) == bit)
            .map(|i| i as u64)
            .collect()
    }
    fn score(&self, points: &[RistrettoPoint], gens: &PedersenGens) -> RistrettoPoint {
        self.positions
            .iter()
            .zip(points)
            .map(|(&(_, a), p)| if a == 1 { *p } else { gens.B - p })
            .sum()
    }
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Enrollment {
    schema: String,
    slot: String,
    panel_sha256: String,
    gap_mask: u64,
    cells: String,
    binary: String,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Report {
    schema: String,
    pin: String,
    certified: bool,
    proof: String,
}

#[derive(Serialize, Debug)]
pub struct Checked {
    pub slot: String,
    pub pin: String,
    pub rows: usize,
    pub disagreements: usize,
    pub certified: bool,
}

fn valid_slot(s: &str) -> bool {
    (1..=128).contains(&s.len())
        && s.bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"-._/".contains(&c))
}

impl Enrollment {
    fn row(&self, position: usize) -> Transcript {
        let mut t = Transcript::new(b"ReproCheck/pinned-gap/binary/v1");
        t.append_message(
            b"statement",
            &encode(&(
                &self.schema,
                &self.slot,
                &self.panel_sha256,
                self.gap_mask,
                &self.cells,
            )),
        );
        t.append_u64(b"row", position as u64);
        t
    }
}

impl Report {
    fn transcript(&self) -> Transcript {
        let mut t = Transcript::new(b"ReproCheck/pinned-gap/outcome/v1");
        t.append_message(
            b"statement",
            &encode(&(&self.schema, &self.pin, self.certified)),
        );
        t
    }
}

// Prove one of C-jG = rH. All branches participate before squeezing the challenge.
fn challenge(
    mut t: Transcript,
    point: &RistrettoPoint,
    set: &[u64],
    nonces: &[RistrettoPoint],
) -> Scalar {
    t.append_message(b"commitment", point.compress().as_bytes());
    t.append_message(b"options", &encode(&set));
    for a in nonces {
        t.append_message(b"nonce", a.compress().as_bytes());
    }
    let mut wide = [0; 64];
    t.challenge_bytes(b"challenge", &mut wide);
    Scalar::from_bytes_mod_order_wide(&wide)
}

fn scalar(raw: &[u8]) -> Result<Scalar> {
    let bytes = raw.try_into().map_err(|_| "scalar size")?;
    Option::<Scalar>::from(Scalar::from_canonical_bytes(bytes)).ok_or("noncanonical scalar")
}

fn verify_set(
    gens: &PedersenGens,
    t: Transcript,
    p: &RistrettoPoint,
    set: &[u64],
    proof: &[u8],
) -> Result<()> {
    ensure(
        !set.is_empty() && proof.len() == set.len() * 64,
        "branch count",
    )?;
    let mut sum = Scalar::ZERO;
    let mut nonces = Vec::with_capacity(set.len());
    for (&j, pair) in set.iter().zip(proof.chunks_exact(64)) {
        let c = scalar(&pair[..32])?;
        let z = scalar(&pair[32..])?;
        sum += c;
        // Only public inputs reach variable-time verification.
        nonces.push(RistrettoPoint::vartime_multiscalar_mul(
            [z, -c, c * Scalar::from(j)],
            [gens.B_blinding, *p, gens.B],
        ));
    }
    ensure(sum == challenge(t, p, set, &nonces), "invalid disjunction")
}

fn read_anchor(
    v: &View,
    raw: &[u8],
    pin: &str,
    gens: &PedersenGens,
) -> Result<(Enrollment, Vec<RistrettoPoint>)> {
    ensure(
        raw.len() <= 12288 && sha(raw) == pin,
        "wrong enrollment pin",
    )?;
    let a: Enrollment = parse(raw)?;
    ensure(
        raw == encode(&a)
            && a.schema == SCHEMA
            && valid_slot(&a.slot)
            && a.panel_sha256 == v.digest
            && a.gap_mask == v.mask(),
        "enrollment context",
    )?;
    let d = v.positions.len();
    let cells = unhex(&a.cells, d * 32)?;
    let binary = unhex(&a.binary, d * 128)?;
    let mut points = Vec::with_capacity(d);
    for (i, &(position, _)) in v.positions.iter().enumerate() {
        let p = CompressedRistretto::from_slice(&cells[32 * i..32 * (i + 1)])
            .map_err(|_| "point length")?
            .decompress()
            .ok_or("invalid point")?;
        ensure(
            p != RistrettoPoint::identity() && p != gens.B && !points.contains(&p),
            "invalid blinded cell",
        )?;
        verify_set(
            gens,
            a.row(position),
            &p,
            &[0, 1],
            &binary[128 * i..128 * (i + 1)],
        )?;
        points.push(p);
    }
    Ok((a, points))
}

pub fn verify(panel: &[u8], anchor: &[u8], pin: &str, report: &[u8]) -> Result<Checked> {
    ensure(report.len() <= 5120, "large report")?;
    let r: Report = parse(report)?;
    ensure(
        report == encode(&r) && r.schema == SCHEMA && r.pin == pin,
        "report context",
    )?;
    let v = View::read(panel)?;
    let gens = PedersenGens::default();
    let (a, points) = read_anchor(&v, anchor, pin, &gens)?;
    let set = v.allowed(r.certified);
    let proof = unhex(&r.proof, set.len() * 64)?;
    verify_set(
        &gens,
        r.transcript(),
        &v.score(&points, &gens),
        &set,
        &proof,
    )?;
    Ok(Checked {
        slot: a.slot,
        pin: pin.into(),
        rows: v.n,
        disagreements: v.positions.len(),
        certified: r.certified,
    })
}
