## Check which conclusions survive missing IDs

The **study ZIP** contains English and Russian Word reports and PDFs,
interactive presentations, captioned talks, examples and study tables.
Open `docs/infomatrix/README.md` in the archive. The Python wheel is the
installable application.

* Use **Studio → Research lab** to test a saved certificate against the
  original CSV, or load the three-row example and inspect the effect of
  breaking the pairing.
* Run `reprocheck link-stress --rows examples/shared-three.csv` for
  the full curve and a smallest set of blocks that can remove a strict lead.
* On the fixed ImageNet panel, 1,515 of 5,151 comparisons retain a strict
  winner if up to ten classes can lose the pairing. The study measures
  sensitivity to a hypothetical error. Human review time remains unmeasured.

[Methods and reproduction](https://github.com/nazkari86-lab/reprocheck/tree/7302b8fcd9efeb554bba9c417462071c529e81ac/benchmarks/pairing_stress/)
