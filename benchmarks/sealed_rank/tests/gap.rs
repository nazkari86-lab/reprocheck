use reprocheck_rank::{
    gap::{enroll, issue, verify},
    sha,
};
use serde_json::{json, Value};
use std::collections::HashMap;

fn fixture(d: usize, t: usize) -> (Vec<u8>, Vec<u8>) {
    let mut rows = vec!["00", "11"];
    let mut y = String::from("10");
    for i in 0..d {
        let row = if i % 3 == 0 { "10" } else { "01" };
        y.push(row.as_bytes()[usize::from(i >= t)] as char);
        rows.push(row);
    }
    (
        json!({"models":["first","second"],"rows":rows})
            .to_string()
            .into_bytes(),
        json!({"labels":y}).to_string().into_bytes(),
    )
}

#[test]
fn every_hit_count_matches_the_pinned_forecast() {
    let raw = include_bytes!("../../conditional_gap/forecast.json");
    assert_eq!(
        sha(raw),
        "be95bb909c225ae87408e7f9dda681cc42b2083cefeea0b992b7a77512f55120"
    );
    let forecast: Value = serde_json::from_slice(raw).unwrap();
    let mut lengths = HashMap::new();
    let mut cases = 0;
    for d in 0usize..=32 {
        let allowed = forecast["rules"][format!("{d}/1")]["optimal"]["gaps"]
            .as_array()
            .unwrap();
        for t in 0..=d {
            let expected = allowed.contains(&json!((2 * t).abs_diff(d)));
            let (p, y) = fixture(d, t);
            let (a, s) = enroll(&p, &y, "test").unwrap();
            let pin = sha(&a);
            let r = issue(&p, &a, &pin, &s).unwrap();
            let got = verify(&p, &a, &pin, &r).unwrap();
            assert_eq!(got.certified, expected, "d={d}, t={t}");
            assert_eq!((got.rows, got.disagreements), (d + 2, d));
            let sizes = (a.len(), r.len());
            assert_eq!(*lengths.entry((d, expected)).or_insert(sizes), sizes);
            cases += 1;
        }
    }
    assert_eq!(cases, 561);
}

fn field(raw: &[u8], name: &str) -> String {
    serde_json::from_slice::<Value>(raw).unwrap()[name]
        .as_str()
        .unwrap()
        .to_owned()
}
fn edit(raw: &[u8], from: &str, to: &str) -> Vec<u8> {
    let text = std::str::from_utf8(raw).unwrap();
    assert!(text.contains(from));
    text.replacen(from, to, 1).into_bytes()
}
fn change(raw: &[u8], name: &str, first: &str) -> Vec<u8> {
    let old = field(raw, name);
    edit(raw, &old, &format!("{first}{}", &old[first.len()..]))
}

#[test]
fn control_enrollment_binary_and_outcome_bindings() {
    let (p, y) = fixture(4, 1);
    let (a, s) = enroll(&p, &y, "task/0").unwrap();
    let pin = sha(&a);
    let r = issue(&p, &a, &pin, &s).unwrap();
    assert!(verify(&p, &a, &pin, &r).unwrap().certified);
    let (other, os) = enroll(&p, &y, "task/0").unwrap();
    assert_ne!(a, other);
    let or = issue(&p, &other, &sha(&other), &os).unwrap();
    let swapped = edit(&or, &sha(&other), &pin);
    assert_eq!(
        verify(&p, &a, &pin, &swapped).unwrap_err(),
        "invalid disjunction"
    );
    assert!(issue(&p, &a, &pin, &os).is_err());
    assert!(issue(&p, &a, &pin, &edit(&s, "[1,1,1,0]", "[0,1,1,0]")).is_err());
    for bad in [
        edit(&a, "task/0", "task/1"),
        edit(&a, "\"gap_mask\":4", "\"gap_mask\":8"),
        edit(&a, &field(&a, "binary"), &field(&other, "binary")),
        change(&a, "cells", &"ff".repeat(32)),
        change(&a, "cells", &"00".repeat(32)),
        change(&a, "binary", &"ff".repeat(32)),
        edit(&a, &field(&a, "cells"), &field(&a, "cells")[64..]),
        edit(&a, "\"schema\"", "\"extra\":0,\"schema\""),
    ] {
        // Recompute the outer pin so these tests exercise the *inner* equations.
        let new_pin = sha(&bad);
        assert!(verify(&p, &bad, &new_pin, &edit(&r, &pin, &new_pin)).is_err());
        assert!(issue(&p, &bad, &new_pin, &edit(&s, &pin, &new_pin)).is_err());
    }
    for bad in [
        edit(&r, "true", "false"),
        edit(&r, "true", "1"),
        edit(&r, "true", "true,\"certified\":true"),
        edit(&r, "true", "true,\"other\":0"),
        edit(&r, &field(&r, "proof"), ""),
        change(&r, "proof", &"ff".repeat(32)),
        change(&r, "proof", &"00".repeat(32)),
        edit(&r, "{", "{ "),
    ] {
        assert!(verify(&p, &a, &pin, &bad).is_err());
    }
    assert!(verify(&edit(&p, "{", "{ "), &a, &pin, &r).is_err());
    assert!(verify(&edit(&p, "\"10\",\"01\"", "\"01\",\"10\""), &a, &pin, &r).is_err());
    assert!(verify(&p, &a, &sha(&other), &r).is_err());
    let (q, y2) = fixture(4, 4);
    assert_eq!(p, q);
    let (b, z) = enroll(&q, &y2, "task/0").unwrap();
    let rr = issue(&q, &b, &sha(&b), &z).unwrap();
    assert!(!verify(&p, &b, &sha(&b), &rr).unwrap().certified);
    assert_eq!(
        verify(&p, &a, &pin, &edit(&rr, &sha(&b), &pin)).unwrap_err(),
        "invalid disjunction"
    );
}

#[test]
fn strict_limits_and_impossible_outcome() {
    let (p, y) = fixture(0, 0);
    let (a, s) = enroll(&p, &y, "edge").unwrap();
    let pin = sha(&a);
    let r = issue(&p, &a, &pin, &s).unwrap();
    let forged = edit(&edit(&r, "false", "true"), &field(&r, "proof"), "");
    assert!(verify(&p, &a, &pin, &forged).is_err());
    assert!(enroll(&p, &y, "one\ntwo").is_err());
    assert!(enroll(&p, &y, "").is_err());
    assert!(enroll(&p, br#"["10"]"#, "edge").is_err());
    assert!(enroll(br#"[["a","b"],["00","01"]]"#, &y, "edge").is_err());
    assert!(enroll(&edit(&p, "00", "02"), &y, "edge").is_err());
    assert!(enroll(&edit(&p, "first", "second"), &y, "edge").is_err());
    assert!(enroll(&p, &edit(&y, "10", "x0"), "edge").is_err());
    let (p, y) = fixture(33, 15);
    assert!(enroll(&p, &y, "edge").is_err());
    for n in [20_000, 20_001] {
        let p = json!({"models":["a","b"],"rows":vec!["11";n]}).to_string();
        let y = json!({"labels":"0".repeat(n)}).to_string();
        assert_eq!(
            enroll(p.as_bytes(), y.as_bytes(), "edge").is_ok(),
            n == 20000
        );
    }
}
