# Security policy

ReproCheck treats all uploads as untrusted data. The regular review form
limits each file to 20 MB. The Studio lab accepts class panels up to 24 MB,
linkage CSVs up to 16 MB and proof JSON up to 32 MB. The linkage form also
limits analysis to 2,000 rows and 32 per block. Uploaded scripts and notebooks
are never executed.

### Archived study inputs

The three third-party requirements files under
`benchmarks/reprocheck_ml_v1/data/materialized-development-v1/sources/`
are frozen benchmark evidence. Do not install them. They can trigger Dependabot
alerts for packages outside the application environment. Use the project
lockfile and report dependency issues against the specific manifest.

DOCX expanded content is capped at 100 MB and PDF reports at 1000 pages.
Certificate verification rejects path traversal, malformed digests, malformed
sizes, and duplicate artifact descriptors. CPU-heavy audits run outside the
FastAPI event loop.

The web interface is designed for local use. It has no authentication or rate
limiting and must not be exposed directly to the public Internet. Put it behind
an authenticated, rate-limited reverse proxy if remote access is required.

Do not add notebook execution directly to the web process. A future execution
worker must use an isolated container with no network access, a read-only base
filesystem, a non-root user, CPU/memory/time limits, and disposable storage.

The built-in SHA-256 certificate is an integrity checksum, not an authenticated
digital signature. ReproCheck can add a detached Ed25519 signature using an
encrypted private key. That signature proves possession of the corresponding
private key; author identity is established only when the public key or its
fingerprint is authenticated through an independent trusted channel. ReproCheck
does not provide trusted timestamping. Never commit a private signing key or
its password.

Official release assets also carry GitHub-hosted Sigstore/SLSA provenance.
Verify it with `gh attestation verify` as documented in
`docs/REPRODUCIBILITY.md`; SHA-256 alone detects changed bytes but does not
establish which workflow produced them.
# Network exposure

`reprocheck serve` binds to `127.0.0.1` by default. Binding to a non-loopback
address requires `--allow-network` and emits a warning. ReproCheck does not
provide authentication, TLS, tenant isolation, or authorization; the override
is appropriate only on a trusted isolated network and does not make the server
safe for public exposure.

# Human-study secrets

Gold labels and the randomization salt live under
`benchmarks/human_study_v1/master/private/`. Preparation restricts directory
and file modes to the current user, verification fails closed on broader modes,
and Git ignores the private tree. Treat it as study-secret material.
