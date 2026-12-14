# Security

[Privately report a vulnerability](https://github.com/fjvbn2003/ociduet/security/advisories/new).
Please include the tool commit, platform, engine version, observed impact
and the smallest reproducer using synthetic data. Keep real credentials,
internal addresses and customer data out of public issues and CI logs.
Fixes target the current `main` branch.

Treat both endpoints and the local account as trusted. Keep tool binaries,
configuration and work directories under administrative control. Protect
credentials and backups separately. Run from a dedicated account with
only the permissions required for the selected operation.

Use isolated copies for testing. Verify identities and data independently
before changing traffic. A failure or timeout never authorizes a promotion.
See the [README](README.md) for engine-specific assumptions and limits.
