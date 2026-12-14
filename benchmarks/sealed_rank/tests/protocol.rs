use reprocheck_rank::{
    enroll, issue,
    model::{rank, Edge, Mode, Panel},
    sha, verify,
};
use serde_json::{json, Value};
use std::collections::BTreeSet;

const PANEL:&[u8]=br#"{"models":["A","B","C","D"],"classes":4,"fixed":[2,2,2,2],"rows":[["1",1,[0,2,3,-1]],["2",3,[0,2,1,3]],["3",2,[1,0,3,3]]]}"#;
const R: &[u8] = br#"{"labels":[0,2,3]}"#;
fn edit(raw: &[u8], tag: &str) -> Vec<u8> {
    let text = std::str::from_utf8(raw).unwrap();
    let pos = text.find(tag).unwrap() + tag.len();
    let mut x = raw.to_vec();
    x[pos] = if x[pos] == b'1' { b'2' } else { b'1' };
    x
}

#[test]
fn tie_at_boundary_binds_both_directions() {
    let (a, s) = enroll(PANEL, R).unwrap();
    let pin = sha(&a);
    for mode in [Mode::Direct, Mode::Pruned] {
        let r = issue(PANEL, &a, &s, 2, mode).unwrap();
        let v = verify(PANEL, &a, &pin, 2, &r).unwrap();
        assert_eq!(v.groups, vec![vec![0, 1, 2, 3]]);
        assert_eq!(v.plan.required, 6);
        assert!(v.rank_proof_bytes > 0);
        let wrong = String::from_utf8(r.clone())
            .unwrap()
            .replace("[[0,1,2,3]]", "[[1],[0,2,3]]");
        assert!(verify(PANEL, &a, &pin, 2, wrong.as_bytes()).is_err());
        let q = edit(&r, "\"proof\":\"");
        assert!(verify(PANEL, &a, &pin, 2, &q).is_err());
        assert!(verify(PANEL, &a, &pin, 1, &r).is_err());
        let wrong = edit(&r, "\"top\":");
        assert!(verify(PANEL, &a, &pin, 1, &wrong).is_err());
        assert!(verify(PANEL, &a, "", 2, &r).is_err());
        assert!(verify(&edit(PANEL, "\"fixed\":["), &a, &pin, 2, &r).is_err());
        assert!(verify(PANEL, &a, &pin, 2, &r[..r.len() - 1]).is_err());
        assert!(verify(PANEL, &a, &pin, 2, &[r.as_slice(), b" "].concat()).is_err());
    }
}

#[test]
fn independent_enrollments_and_repeated_issues() {
    let (a, s) = enroll(PANEL, R).unwrap();
    let (b, u) = enroll(PANEL, R).unwrap();
    assert_ne!(a, b);
    assert!(issue(PANEL, &a, &u, 1, Mode::Pruned).is_err());
    assert!(issue(PANEL, &a, &edit(&s, "\"masks\":\""), 1, Mode::Pruned).is_err());
    assert!(issue(PANEL, &a, &edit(&s, "\"labels\":["), 1, Mode::Pruned).is_err());
    assert!(issue(PANEL, &a, &s, 0, Mode::Direct).is_err());
    let x = issue(PANEL, &a, &s, 1, Mode::Direct).unwrap();
    let y = issue(PANEL, &a, &s, 1, Mode::Direct).unwrap();
    assert_ne!(x, y);
    assert!(verify(PANEL, &b, &sha(&b), 1, &x).is_err());
    for q in [x, y] {
        assert!(verify(PANEL, &a, &sha(&a), 1, &q).is_ok());
    }
}

#[test]
fn changed_membership_fails_even_with_a_replaced_pin_and_no_rank_proof() {
    let panel = br#"{"models":["A","B"],"classes":3,"fixed":[100,0],"rows":[["i",2,[0,1]]]}"#;
    let (a, s) = enroll(panel, br#"{"labels":[0]}"#).unwrap();
    let report = issue(panel, &a, &s, 1, Mode::Pruned).unwrap();
    let v = verify(panel, &a, &sha(&a), 1, &report).unwrap();
    assert_eq!((v.rank_proof_bytes, v.plan.universal), (0, 1));
    for tag in ["\"membership\":\"", "\"cells\":\""] {
        let changed = edit(&a, tag);
        let r = String::from_utf8(report.clone())
            .unwrap()
            .replace(&sha(&a), &sha(&changed));
        assert!(verify(panel, &changed, &sha(&changed), 1, r.as_bytes()).is_err());
    }
    let extra = String::from_utf8(report)
        .unwrap()
        .replace("\"proof\":\"\"", "\"proof\":\"00\"");
    assert!(verify(panel, &a, &sha(&a), 1, extra.as_bytes()).is_err());
}

#[test]
fn domains_and_invalid_cuts() {
    for r in [
        r#"{"labels":[1,2,3]}"#,
        r#"{"labels":[]}"#,
        r#"{"labels":[0,2,4]}"#,
        r#"{"labels":[0,2,3],"labels":[]}"#,
    ] {
        assert!(enroll(PANEL, r.as_bytes()).is_err());
    }
    let p = Panel::parse(PANEL).unwrap();
    for (groups, k) in [
        (vec![vec![1], vec![0]], 1),
        (vec![vec![1, 0]], 1),
        (vec![vec![1, 1]], 1),
        (vec![vec![4]], 1),
        (vec![], 1),
        (vec![vec![1]], 2),
    ] {
        assert!(p.plan(&groups, k, Mode::Pruned).is_err());
    }
    let data: Value = serde_json::from_slice(PANEL).unwrap();
    for (key, item) in [
        ("rows", json!([["a", 1, [0, 1, 2, 4]]])),
        ("classes", json!(1)),
        ("fixed", json!([0, 0, 0, -1])),
        ("models", json!(["A", "A", "C", "D"])),
    ] {
        let mut x = data.clone();
        x[key] = item;
        assert!(Panel::parse(&serde_json::to_vec(&x).unwrap()).is_err());
    }
}

#[test]
fn dominates_duplicates_and_never_removes_strict_winner_requirement() {
    let p = Panel::parse(
        br#"{"models":["u","v","w"],"classes":3,"fixed":[0,0,0],"rows":[["i",2,[0,1,1]]]}"#,
    )
    .unwrap();
    let v = p.plan(&vec![vec![0]], 1, Mode::Pruned).unwrap();
    assert_eq!(
        (v.required, v.universal, v.dominated, v.edges.len()),
        (2, 0, 1, 1)
    );
    assert_eq!(v.edges[0], Edge(0, 1, 1));
    let panel = br#"{"models":["u","v"],"classes":2,"fixed":[0,0],"rows":[["i",0,[1,0]]]}"#;
    let (a, s) = enroll(panel, br#"{"labels":[1]}"#).unwrap();
    let r = issue(panel, &a, &s, 2, Mode::Pruned).unwrap();
    assert_eq!(
        verify(panel, &a, &sha(&a), 2, &r).unwrap().groups,
        vec![vec![0], vec![1]]
    );
}

#[test]
fn exhaustive_plans_including_invalid_predictions() {
    let mut seed = 997u64;
    let mut next = |n| {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (seed >> 24) % n
    };
    let mut checks = 0;
    for _ in 0..36 {
        let mut p = Panel::parse(PANEL).unwrap();
        for f in &mut p.fixed {
            *f = next(4) as i64;
        }
        for (_, _, v) in &mut p.rows {
            for x in v {
                *x = next(5) as i16 - 1;
            }
        }
        let mut worlds = vec![p.fixed.clone()];
        for (_, old, resp) in &p.rows {
            let mut all = vec![];
            for v in 0..p.classes {
                if v == *old {
                    continue;
                }
                for s in &worlds {
                    all.push(
                        s.iter()
                            .zip(resp)
                            .map(|(&a, &b)| a + i64::from(b == v as i16))
                            .collect::<Vec<_>>(),
                    );
                }
            }
            worlds = all;
        }
        for k in 1..=4 {
            let orders = worlds
                .iter()
                .map(|s| rank(s, k).unwrap())
                .collect::<BTreeSet<_>>();
            for g in orders {
                let plan = p.plan(&g, k, Mode::Pruned).unwrap();
                for s in &worlds {
                    let pass = plan.edges.iter().all(|&Edge(i, j, t)| s[i] - s[j] >= t);
                    assert_eq!(pass, rank(s, k).unwrap() == g);
                    checks += 1;
                }
            }
        }
    }
    assert!(checks > 10000);
    println!("integer equivalence comparisons {checks}");
}
