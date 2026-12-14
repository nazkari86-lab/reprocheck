//! Public ranking logic. This module cannot read labels, openings or group points.
use super::{ensure, Result};
use serde::{Deserialize, Serialize};
use std::collections::HashSet;

#[derive(Deserialize, Debug)]
#[serde(deny_unknown_fields)]
pub struct Panel {
    pub classes: usize,
    pub models: Vec<String>,
    pub fixed: Vec<i64>,
    pub rows: Vec<(String, usize, Vec<i16>)>,
}

#[derive(Debug, Copy, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum Mode {
    Direct,
    Pruned,
}

pub type Groups = Vec<Vec<usize>>;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
pub struct Edge(pub usize, pub usize, pub i64);

#[derive(Debug, Serialize)]
pub struct Plan {
    pub required: usize,
    pub universal: usize,
    pub dominated: usize,
    pub edges: Vec<Edge>,
    pub bits: usize,
}

fn name(id: &str) -> bool {
    !id.is_empty() && id.len() <= 1024 && id.trim() == id
}

impl Panel {
    pub fn parse(bytes: &[u8]) -> Result<Self> {
        ensure(bytes.len() <= 512_000, "oversize panel")?;
        let p: Self = serde_json::from_slice(bytes).map_err(|_| "panel JSON")?;
        let n = p.rows.len();
        let m = p.models.len();
        ensure(
            (2..=128).contains(&m)
                && (2..=32).contains(&p.classes)
                && (1..=256).contains(&n)
                && n * (p.classes - 1) <= 1024,
            "panel dimensions",
        )?;
        let mut ids = HashSet::new();
        ensure(
            p.models.iter().all(|x| name(x) && ids.insert(x))
                && p.fixed.len() == m
                && p.fixed.iter().all(|x| (0..=1_000_000_000).contains(x)),
            "columns",
        )?;
        ids.clear();
        for (id, old, v) in &p.rows {
            ensure(
                name(id)
                    && ids.insert(id)
                    && *old < p.classes
                    && v.len() == m
                    && v.iter().all(|x| (-1..p.classes as i16).contains(x)),
                "edited row",
            )?;
        }
        Ok(p)
    }

    pub fn claims(&self, groups: &Groups, k: usize) -> Result<Vec<Edge>> {
        let m = self.models.len();
        ensure((1..=m).contains(&k) && !groups.is_empty(), "cutoff")?;
        let mut seen = vec![false; m];
        let mut count = 0;
        let mut claims = Vec::new();
        for (j, g) in groups.iter().enumerate() {
            ensure(
                !g.is_empty() && count < k && g.windows(2).all(|z| z[0] < z[1]),
                "tie boundary",
            )?;
            for &v in g {
                ensure(v < m && !seen[v], "unknown or repeated column")?;
                seen[v] = true;
                count += 1;
            }
            if j > 0 {
                claims.push(Edge(groups[j - 1][0], g[0], 1));
            }
            for &v in &g[1..] {
                claims.push(Edge(g[0], v, 0));
                claims.push(Edge(v, g[0], 0));
            }
        }
        ensure(count >= k, "short order")?;
        let cutoff = groups[groups.len() - 1][0];
        for (j, used) in seen.iter().enumerate() {
            if !used {
                claims.push(Edge(cutoff, j, 1));
            }
        }
        Ok(claims)
    }

    pub fn base(&self, Edge(a, b, t): Edge) -> i64 {
        self.fixed[a] - self.fixed[b] - t
    }

    fn effects(&self, Edge(a, b, _): Edge) -> Vec<i8> {
        self.rows
            .iter()
            .flat_map(|(_, old, vs)| {
                (0..self.classes)
                    .filter(move |c| c != old)
                    .map(move |c| i8::from(vs[a] == c as i16) - i8::from(vs[b] == c as i16))
            })
            .collect()
    }

    pub fn plan(&self, groups: &Groups, k: usize, mode: Mode) -> Result<Plan> {
        let all = self.claims(groups, k)?;
        let required = all.len();
        if mode == Mode::Direct {
            return Ok(Plan {
                required,
                universal: 0,
                dominated: 0,
                edges: all,
                bits: 32,
            });
        }
        let width = self.classes - 1;
        let mut live = Vec::new();
        for e in all {
            let row = self.effects(e);
            let mut lo = self.base(e);
            let mut hi = lo;
            for choices in row.chunks_exact(width) {
                lo += i64::from(*choices.iter().min().unwrap());
                hi += i64::from(*choices.iter().max().unwrap());
            }
            ensure(hi >= 0, "impossible order")?;
            if lo < 0 {
                live.push((e, row, lo, hi));
            }
        }
        // Strong implies weak if min_key(slack_weak - slack_strong) >= 0.
        // Equality in all worlds is broken by original claim index.
        let implies = |i: usize, j: usize| {
            let (a, x, l1, h1) = &live[i];
            let (b, y, l2, h2) = &live[j];
            if l1 > l2 || h1 > h2 {
                return false;
            }
            let mut gap = self.base(*b) - self.base(*a);
            for (u, v) in x.chunks_exact(width).zip(y.chunks_exact(width)) {
                gap += i64::from(u.iter().zip(v).map(|(s, t)| t - s).min().unwrap());
            }
            gap >= 0
        };
        let mut edges = Vec::new();
        let mut upper = 0;
        for (j, (edge, _, _, max)) in live.iter().enumerate() {
            if !(0..live.len()).any(|i| i != j && implies(i, j) && (i < j || !implies(j, i))) {
                edges.push(*edge);
                upper = upper.max(*max);
            }
        }
        let bits = if edges.is_empty() {
            0
        } else if upper < 256 {
            8
        } else {
            16
        };
        Ok(Plan {
            required,
            universal: required - live.len(),
            dominated: live.len() - edges.len(),
            edges,
            bits,
        })
    }
}

pub fn rank(scores: &[i64], k: usize) -> Result<Groups> {
    ensure((1..=scores.len()).contains(&k), "invalid cutoff")?;
    let mut order: Vec<usize> = (0..scores.len()).collect();
    order.sort_by_key(|&j| std::cmp::Reverse(scores[j]));
    let mut groups: Groups = Vec::new();
    for (i, j) in order.into_iter().enumerate() {
        if let Some(g) = groups.last_mut() {
            if scores[g[0]] == scores[j] {
                g.push(j);
                continue;
            }
        }
        if i >= k {
            break;
        }
        groups.push(vec![j]);
    }
    Ok(groups)
}
