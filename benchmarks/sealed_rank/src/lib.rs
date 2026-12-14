//! Verify a corrected prefix against an independently pinned enrollment.
//! This is research software. It does not validate label quality or provenance.
pub mod gap;
#[cfg(not(target_arch = "wasm32"))]
mod holder;
pub mod model;
#[cfg(not(target_arch = "wasm32"))]
pub use holder::{enroll, enroll_pair, issue};
#[cfg(target_arch = "wasm32")]
mod browser;

use bulletproofs::{BulletproofGens, PedersenGens, RangeProof};
use curve25519_dalek::{
    ristretto::{CompressedRistretto, RistrettoPoint},
    scalar::Scalar,
    traits::Identity,
};
use merlin::Transcript;
use model::{Edge, Groups, Mode, Panel, Plan};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

pub type Result<T> = std::result::Result<T, &'static str>;
const VERSION: &str = "reprocheck-rank/1";

fn ensure(ok: bool, message: &'static str) -> Result<()> {
    if ok {
        Ok(())
    } else {
        Err(message)
    }
}

pub fn sha(b: &[u8]) -> String {
    hex::encode(Sha256::digest(b))
}
fn encode<T: Serialize>(v: &T) -> Vec<u8> {
    serde_json::to_vec(v).expect("serializable protocol fields")
}
fn parse<T: serde::de::DeserializeOwned>(b: &[u8]) -> Result<T> {
    serde_json::from_slice(b).map_err(|_| "invalid JSON fields")
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Anchor {
    version: String,
    panel_sha256: String,
    cells: String,
    membership: String,
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Ticket {
    version: String,
    pin: String,
    top: usize,
    mode: Mode,
    groups: Groups,
    proof: String,
}

#[derive(Debug, Serialize)]
pub struct Verified {
    pub pin: String,
    pub top: usize,
    pub mode: Mode,
    pub groups: Groups,
    pub names: Vec<Vec<String>>,
    pub plan: Plan,
    pub rank_proof_bytes: usize,
    pub membership_proof_bytes: usize,
}

fn membership(panel_hash: &str) -> Transcript {
    let mut t = Transcript::new(b"ReproCheck/membership/v1");
    t.append_message(b"panel", panel_hash.as_bytes());
    t
}
fn ranking(ticket: &Ticket) -> Transcript {
    let mut t = Transcript::new(b"ReproCheck/prefix/v1");
    t.append_message(b"anchor", ticket.pin.as_bytes());
    t.append_message(
        b"statement",
        &encode(&(ticket.top, ticket.mode, &ticket.groups)),
    );
    t
}
fn unhex(s: &str, size: usize) -> Result<Vec<u8>> {
    ensure(
        s.len() == 2 * size
            && s.bytes()
                .all(|v| v.is_ascii_digit() || (b'a'..=b'f').contains(&v)),
        "hex encoding or length",
    )?;
    hex::decode(s).map_err(|_| "hex encoding")
}

fn check_ranges(
    mut pts: Vec<CompressedRistretto>,
    bits: usize,
    encoded: &str,
    mut t: Transcript,
) -> Result<()> {
    if pts.is_empty() {
        return ensure(encoded.is_empty(), "extraneous proof");
    }
    let count = pts.len().next_power_of_two();
    let len = 32 * (9 + 2 * (bits * count).ilog2() as usize);
    let raw = unhex(encoded, len)?;
    let proof = RangeProof::from_bytes(&raw).map_err(|_| "proof format")?;
    pts.resize(count, RistrettoPoint::identity().compress());
    proof
        .verify_multiple_with_rng(
            &BulletproofGens::new(bits, count),
            &PedersenGens::default(),
            &mut t,
            &pts,
            bits,
            &mut rand_core::OsRng,
        )
        .map_err(|_| "range verification failed")
}

// Every row has c-1 candidate classes. Store only c-2 points. Derive the
// last point so the complete row sums to the public commitment to 1.
fn open_public(panel: &Panel, anchor: &Anchor) -> Result<Vec<RistrettoPoint>> {
    let n = panel.rows.len();
    let stored = panel.classes - 2;
    let bytes = unhex(&anchor.cells, n * stored * 32)?;
    let mut packed = bytes.chunks_exact(32);
    let g = PedersenGens::default().B;
    let mut pts = Vec::with_capacity(n * (stored + 1));
    for _ in 0..n {
        let mut rest = g;
        for _ in 0..stored {
            let encoded = CompressedRistretto::from_slice(packed.next().ok_or("short enrollment")?)
                .map_err(|_| "point length")?;
            let pt = encoded.decompress().ok_or("point encoding")?;
            rest -= pt;
            pts.push(pt);
        }
        pts.push(rest);
    }
    check_ranges(
        pts.iter().map(|x| x.compress()).collect(),
        8,
        &anchor.membership,
        membership(&anchor.panel_sha256),
    )?;
    Ok(pts)
}

fn col(v: i16, old: usize) -> Option<usize> {
    if v < 0 || v as usize == old {
        None
    } else {
        Some(v as usize - usize::from(v as usize > old))
    }
}

fn committed_scores(p: &Panel, pts: &[RistrettoPoint]) -> Vec<RistrettoPoint> {
    let g = PedersenGens::default().B;
    let mut scores: Vec<_> = p
        .fixed
        .iter()
        .map(|&x| Scalar::from(x as u64) * g)
        .collect();
    for ((_, old, pred), chunk) in p.rows.iter().zip(pts.chunks_exact(p.classes - 1)) {
        for (point, &v) in scores.iter_mut().zip(pred) {
            if let Some(i) = col(v, *old) {
                *point += chunk[i];
            }
        }
    }
    scores
}

fn same_rows(left: &[u8], right: &[u8]) -> Result<()> {
    let a = Panel::parse(left)?;
    let b = Panel::parse(right)?;
    ensure(
        a.classes == b.classes && a.models == b.models && a.rows == b.rows,
        "different grading rows",
    )
}

pub struct Statement<'a> {
    pub panel: &'a [u8],
    pub anchor: &'a [u8],
    pub pin: &'a str,
    pub top: usize,
    pub report: &'a [u8],
}

pub fn verify_pair(a: Statement<'_>, b: Statement<'_>) -> Result<[Verified; 2]> {
    same_rows(a.panel, b.panel)?;
    let left = verify(a.panel, a.anchor, a.pin, a.top, a.report)?;
    let right = verify(b.panel, b.anchor, b.pin, b.top, b.report)?;
    let x: Anchor = parse(a.anchor)?;
    let y: Anchor = parse(b.anchor)?;
    ensure(x.cells == y.cells, "unlinked commitments")?;
    Ok([left, right])
}

pub fn verify(
    panel_bytes: &[u8],
    anchor_bytes: &[u8],
    expected_pin: &str,
    k: usize,
    report: &[u8],
) -> Result<Verified> {
    ensure(
        anchor_bytes.len() <= 96_000 && report.len() <= 16_384,
        "input size",
    )?;
    ensure(sha(anchor_bytes) == expected_pin, "untrusted enrollment")?;
    let a: Anchor = parse(anchor_bytes)?;
    let ticket: Ticket = parse(report)?;
    ensure(
        a.version == VERSION
            && ticket.version == VERSION
            && a.panel_sha256 == sha(panel_bytes)
            && ticket.pin == expected_pin
            && ticket.top == k,
        "different statement",
    )?;
    ensure(
        encode(&ticket) == report && encode(&a) == anchor_bytes,
        "noncanonical package",
    )?;
    let p = Panel::parse(panel_bytes)?;
    let plan = p.plan(&ticket.groups, k, ticket.mode)?;
    let pts = open_public(&p, &a)?;
    let scores = committed_scores(&p, &pts);
    let g = PedersenGens::default().B;
    let targets = plan
        .edges
        .iter()
        .map(|&Edge(i, j, t)| {
            let gap = scores[i] - scores[j];
            (if t == 1 { gap - g } else { gap }).compress()
        })
        .collect();
    check_ranges(targets, plan.bits, &ticket.proof, ranking(&ticket))?;
    let names = ticket
        .groups
        .iter()
        .map(|tier| tier.iter().map(|&j| p.models[j].clone()).collect())
        .collect();
    Ok(Verified {
        pin: ticket.pin,
        top: k,
        mode: ticket.mode,
        groups: ticket.groups,
        names,
        plan,
        rank_proof_bytes: ticket.proof.len() / 2,
        membership_proof_bytes: a.membership.len() / 2,
    })
}
