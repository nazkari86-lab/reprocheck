use reprocheck_rank::{enroll_pair, issue, model::Mode, sha, verify, verify_pair, Statement};

const A: &[u8] = br#"{"models":["N","W","E"],"classes":3,"fixed":[1,3,3],"rows":[["x",2,[0,1,2]],["y",2,[2,2,0]]]}"#;
const B: &[u8] = br#"{"models":["N","W","E"],"classes":3,"fixed":[1,0,2],"rows":[["x",2,[0,1,2]],["y",2,[2,2,0]]]}"#;
const KEY: &[u8] = br#"{"labels":[1,0]}"#;

#[test]
fn two_valid_statements_are_not_necessarily_linked() {
    let ((a, s), (b, t)) = enroll_pair(A, B, KEY).unwrap();
    let x = issue(A, &a, &s, 1, Mode::Pruned).unwrap();
    let y = issue(B, &b, &t, 1, Mode::Direct).unwrap();
    let pa = sha(&a);
    let pb = sha(&b);
    let first = || Statement {
        panel: A,
        anchor: &a,
        pin: &pa,
        top: 1,
        report: &x,
    };
    let second = || Statement {
        panel: B,
        anchor: &b,
        pin: &pb,
        top: 1,
        report: &y,
    };
    let pair = verify_pair(first(), second()).unwrap();
    assert_eq!(pair[0].groups, vec![vec![1, 2]]);
    assert_eq!(pair[1].groups, vec![vec![2]]);
    assert!(issue(A, &a, &t, 1, Mode::Direct).is_err());
    assert!(verify_pair(
        first(),
        Statement {
            pin: &pa,
            ..second()
        }
    )
    .is_err());
    assert!(verify_pair(first(), Statement { top: 2, ..second() }).is_err());
    for other in [KEY, &br#"{"labels":[0,0]}"#[..]] {
        let (_, (c, u)) = enroll_pair(A, B, other).unwrap();
        let z = issue(B, &c, &u, 1, Mode::Direct).unwrap();
        let pc = sha(&c);
        let right = verify(B, &c, &pc, 1, &z).unwrap();
        assert_eq!(pair[1].groups, right.groups);
        let swapped = Statement {
            panel: B,
            anchor: &c,
            pin: &pc,
            top: 1,
            report: &z,
        };
        assert_eq!(
            verify_pair(first(), swapped).unwrap_err(),
            "unlinked commitments"
        );
    }
}

#[test]
fn reject_relabelled_reordered_or_substituted_rows() {
    for (orig, replacement) in [
        ("\"x\"", "\"z\""),
        ("\"N\"", "\"M\""),
        ("[0,1,2]", "[1,0,2]"),
        ("\"x\",2", "\"x\",0"),
        ("\"classes\":3", "\"classes\":4"),
    ] {
        let modified = std::str::from_utf8(B).unwrap().replace(orig, replacement);
        assert_eq!(
            enroll_pair(A, modified.as_bytes(), KEY).unwrap_err(),
            "different grading rows"
        );
    }
    assert!(enroll_pair(A, B, br#"{"labels":[2,0]}"#).is_err());
}
