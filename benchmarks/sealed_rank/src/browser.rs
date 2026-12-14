//! The JS host supplies exactly one UTF-8 packet and fresh Web Crypto entropy.
use super::*;

#[link(wasm_import_module = "env")]
extern "C" {
    fn read_request(dst: *mut u8, len: usize);
    fn random_fill(dst: *mut u8, len: usize);
}

fn entropy(b: &mut [u8]) -> std::result::Result<(), getrandom::Error> {
    // SAFETY: the bundled host writes exactly len bytes using getRandomValues.
    unsafe {
        random_fill(b.as_mut_ptr(), b.len());
    }
    Ok(())
}
getrandom::register_custom_getrandom!(entropy);

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    panel: String,
    anchor: String,
    pin: String,
    top: usize,
    report: String,
}

impl Request {
    fn statement(&self) -> Statement<'_> {
        Statement {
            panel: self.panel.as_bytes(),
            anchor: self.anchor.as_bytes(),
            pin: &self.pin,
            top: self.top,
            report: self.report.as_bytes(),
        }
    }
}

#[no_mangle]
pub extern "C" fn verify_gap_request(len: usize) -> u32 {
    if !(1..=1_500_000).contains(&len) {
        return 0;
    }
    let mut raw = vec![0u8; len];
    // SAFETY: the bundled host copies exactly len bytes into this allocation.
    unsafe { read_request(raw.as_mut_ptr(), len) };
    let Ok([p, a, pin, r]) = parse::<[String; 4]>(&raw) else {
        return 0;
    };
    match gap::verify(p.as_bytes(), a.as_bytes(), &pin, r.as_bytes()) {
        Ok(checked) => 1 + u32::from(checked.certified),
        Err(_) => 0,
    }
}

#[no_mangle]
pub extern "C" fn verify_pair_request(len: usize) -> u32 {
    if !(1..=3_000_000).contains(&len) {
        return 0;
    }
    let mut raw = vec![0u8; len];
    // SAFETY: read_request copies the request into this newly allocated slice.
    unsafe { read_request(raw.as_mut_ptr(), len) };
    let Ok([a, b]) = parse::<[Request; 2]>(&raw) else {
        return 0;
    };
    u32::from(verify_pair(a.statement(), b.statement()).is_ok())
}

#[no_mangle]
pub extern "C" fn verify_request(len: usize) -> u32 {
    if !(1..=1_500_000).contains(&len) {
        return 0;
    }
    let mut raw = vec![0u8; len];
    // SAFETY: read_request copies the request into this newly allocated slice.
    unsafe {
        read_request(raw.as_mut_ptr(), len);
    }
    let Ok(r) = parse::<Request>(&raw) else {
        return 0;
    };
    u32::from(
        verify(
            r.panel.as_bytes(),
            r.anchor.as_bytes(),
            &r.pin,
            r.top,
            r.report.as_bytes(),
        )
        .is_ok(),
    )
}
