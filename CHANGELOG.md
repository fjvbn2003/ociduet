# Changelog

All notable changes to ociduet are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the version
numbers follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
While the version is 0.x, any release may change commands, options or output.

## [Unreleased]

- Remove the private copy when `apply` or `export` gets `SIGTERM` or `SIGHUP`.
  A job stopped by `timeout` or `systemctl stop` left up to a full image in
  `TMPDIR` or beside `--out` each time. The exit status is unchanged. A signal
  that the caller ignores, for example with `nohup`, stays ignored. `SIGKILL` and
  power loss still leave a copy, and `export` names one that is older than a day.
- Copy, verify and export image indexes that contain BuildKit attestation
  manifests, with their `application/vnd.in-toto+json` layers as opaque blobs.
  Both the image form and the artifact form, the default since BuildKit 0.32,
  are accepted. Other artifacts and referrers are still refused.
  Such images, for example `python:3.12-alpine` on Docker Hub, used to be refused.
  Digests, approvals and exports of other images are unchanged.
- Name the media type when a descriptor is refused as unsupported. The old
  message, `invalid descriptor type or size`, read like corruption.
- `tests/demo.py` runs a short local example with synthetic data, in English
  or Korean. The offline tests check its command and output against both READMEs.
- `make compare` runs approved transfers beside Skopeo tag and digest copies.
  The observations are in [tests/skopeo.json](tests/skopeo.json).
- `make offline-reader` checks an exported archive with Skopeo.

## 0.2.0 (2026-12-15)

- Add `audit`, which verifies a digest-pinned image on the standby alone.
- Add `export`, which writes that image to a new, untagged OCI archive and
  reads every entry back before publishing the file. It refuses images that
  use non-OCI media types.
- `plan` reports the image digest as `standby_sha256`.

## 0.1.0 (2026-12-15)

- `plan`, `apply`, `verify` and `check` for copying a multi-platform OCI image
  to a second registry by digest.

Versions 0.1.0 and 0.2.0 were set in the source on these dates. Neither
has a Git tag. `ociduet --version` reports the version of a checkout.
