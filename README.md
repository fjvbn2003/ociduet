# ociduet

[한국어](README.ko.md) · [Illustrated drill](#a-tag-moved-after-approval) · [Try locally](#move-a-tag-after-review) · [Interactive drill](https://fjvbn2003.github.io/duet-lab/tools.html?tool=ociduet) · [Wiki](https://github.com/fjvbn2003/ociduet/wiki) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [CI](https://github.com/fjvbn2003/ociduet/actions/workflows/ci.yml)

**Keep a verified, digest-addressed copy of a release on a second OCI registry.**

A tag moves between review and deployment. Someone interrupts a copy after
the first layer. A standby already has its own `stable` tag. In each case,
inspect the complete image graph and make an explicit decision before writing.

Use [bin/ociduet](bin/ociduet) on Linux or macOS with Python 3.9+. It needs
no daemon or Docker socket. For a real transfer, use two distinct registries.
The command never pushes or deletes a tag.

## Move a tag after review

On `main`, choose **Code → Download ZIP** and open the extracted `ociduet-main` directory. From a clone, use the root of the same branch.

Use the real client and two temporary loopback registry fixtures. The second check starts with the original release already on B. No container or account is needed.

```sh
python3 -B tests/demo.py
```

Expected output

```text
Local OCI fixtures. Reviewed stable with 6 objects missing on B.
The tag moved. Old approval refused, 0 write requests to B.
With the old release preloaded on B, the original digest verified all 6 objects.
```

Review the new digest before copying. The last line checks preloaded content. Use `make integration` below to exercise a live upload.

The digest identifies the reviewed index and the objects it references.

```text
A  team/app:stable  ──►  image index  ──►  amd64 image ─┐
                                   └───►  arm64 image ─┴─► shared layer
                                                 │
                                       check SHA-256 and size
                                                 ▼
B  team/app@sha256:…  ◄────  write missing blobs, images, then the index
```

[See the experiment and alternatives](https://fjvbn2003.github.io/duet-lab/cases/ociduet.html) · [Two-VM trial](tests/two-guest.json)

### A tag moved after approval

[![The source tag moved to D2. B still names B0. The reviewed digest was D1.](docs/recovery.svg)](https://fjvbn2003.github.io/duet-lab/flow.html?tool=ociduet&lang=en&step=1)

The local demo starts with the approved image already on B. In this trial, the source tag moves before the copy. D1, D2 and B0 stand for full digests. Use the full approved digest on B to verify the manifest and layers before deploying.

[Interactive walkthrough](https://fjvbn2003.github.io/duet-lab/flow.html?tool=ociduet&lang=en&step=1) · [Watch the GIF](https://fjvbn2003.github.io/duet-lab/animations/ociduet.gif) · [Recovery checklist](https://github.com/fjvbn2003/duet-lab/wiki/Recovery-decisions)

## Do you already pin both references?

[Skopeo](https://github.com/containers/skopeo/blob/main/docs/skopeo-copy.1.md)
can copy the reviewed image **and** leave the destination tag alone when
you set both references by digest. This may cover your needs. ociduet adds
a reviewable plan, a check for moved tags before applying, and a standby
audit and export by digest.

For each of the three copy methods we created a fresh pair of registries,
inspected the source tag, then moved it before copying. Ubuntu 24.04 with
Skopeo 1.13.3 and Rocky Linux 9.8 with Skopeo 1.22.2 gave the same results.
Each release was a two-platform image index. Both Skopeo cases used
`copy --all --preserve-digests`. Independent
GETs checked all six objects byte for byte and the final destination tag.

| Copy after the tag moved | Image on B | B's previous stable tag |
| --- | --- | --- |
| Skopeo, `:stable` on both sides | New image | Replaced |
| Skopeo, `@sha256:…` on both sides | Originally reviewed image | Preserved |
| ociduet, stale plan | Refused before copying the index | Preserved |
| ociduet, new plan for the original digest | Originally reviewed image | Preserved |

Run `make compare` on a disposable Linux host with Docker or Podman and
Skopeo. The registries accept HTTP on temporary loopback ports and use
synthetic data. System image policy still applies. Check your registry's
retention of untagged manifests. Signatures and referrers require a separate test.
[Source](tests/compare_skopeo.py) · [Observed versions and results](tests/skopeo.json).

## Try it with two disposable registries

```sh
make lint test       # local HTTP fixtures, no external services
make integration     # two pinned Distribution containers on loopback
```

Docker or rootless Podman is required only for the integration test.
Select Podman with `RUNTIME=podman make integration`. The fixture builds a
tiny OCI image index for Linux amd64 and arm64 with a shared layer. It
moves a tag after review, simulates an interrupted upload, then reads all
six objects back independently and checks that B kept its original tag.
[Recorded on separate VMs](tests/two-guest.json).

## Review one release

```sh
src=https://registry-a.example.org/team/app:stable
dst=https://registry-b.example.org/recovery/app
bin/ociduet plan "$src" "$dst"
```

Review the source, pinned destination digest, missing object list and
byte total. Match the root digest to a trusted release record. Copy the
printed 64-character approval into `REVIEWED_PLAN` after review.

```sh
bin/ociduet apply "$src" "$dst" --approve "$REVIEWED_PLAN"
bin/ociduet verify "$src" "$dst"
bin/ociduet check "$src" "$dst" --json
```

Keep the verified target reference with your recovery record. For a
repeatable audit, replace `:stable` on the source with the recorded
`@sha256:…` digest. A client pulling the image uses the registry host,
repository and digest without the URL scheme. Check B's retention policy
first. A garbage collector configured to remove untagged images can remove
a digest-only copy. Reserve a protected repository and test retention over
a full cleanup cycle before relying on it.

### What the approval covers

- `plan --json` reads and hashes the entire source graph and every present
  object on B. It binds both endpoints, the root, descriptors and missing set.
- `apply` repeats those reads and stages verified source bytes in a private
  temporary directory. An expired plan stops before the first upload.
  A later move of the source tag cannot change the staged bytes.
- Publication uses children before parents and verifies the destination.
  An interrupted upload can leave partial content. Inspect a new plan
  and approve only the remaining work. There is no cross-registry transaction.
- On `SIGTERM` or `SIGHUP`, for example from `timeout` or `systemctl stop`,
  `apply` and `export` remove their private copy and end with that signal.
  `SIGKILL` and power loss leave it, with readable image data. `apply` keeps it
  in `TMPDIR` and `export` in `.ociduet-*` beside `--out`. The next `export` into
  that directory names one that is older than a day and deletes nothing.
- `check` and `verify` read complete payloads. Schedule for the expected
  storage and network load. The approval hash is reproducible and grants
  no access by itself. Control who has write credentials separately.

### Credentials and bounds

Use short-lived credentials injected by the environment. Set
`OCIDUET_A_TOKEN` and `OCIDUET_B_TOKEN` for existing bearer tokens, or pair
`OCIDUET_A_USER` with `OCIDUET_A_PASSWORD` and likewise for B. Anonymous
access is possible if unset. Grant A pull and B pull plus push only during
`apply`. Supply trusted PEM roots with `--ca-file`. Use HTTPS. Plain HTTP
outside literal loopback requires `--allow-http` and exposes credentials
to the test network. Redirects and external upload locations are refused.
Use a registry that serves blobs directly and returns same-origin upload
URLs. Credential helpers and challenge-based token exchange are unsupported.

| Option | Default | Scope |
| --- | --- | --- |
| `--max-objects` | 1,024 | Unique descriptors, including the root |
| `--max-bytes` | 4 GiB | Sum of unique payload sizes, excluding repeated transfers |
| `--timeout` | 300 s | Deadline for one invocation |

Allow disk space on the operator host for a full copy during `apply`.
Manifest limits are 4 MiB each, 64 MiB in total and eight levels below
the root. `check --prometheus` emits fixed metrics and reason codes without
repository names. Exit 0 means verified, 1 means drift or operational
failure, and 2 indicates invalid arguments or configuration.

## Recover with only B available

Before an outage, save `standby_sha256` from `plan --json` in an independent
release record after reviewing and verifying the copy. It is the 64-digit
root hash. Keep the repository, release identity and signature verification
result alongside it. Treat a new plan as a new recovery point.

With only B pull access, set `SAVED_STANDBY_SHA256` from that trusted record.
Use a new file in a private directory on a filesystem supporting hard links.

```sh
dst=https://registry-b.example.org/recovery/app
bin/ociduet audit "$dst" --expect-sha256 "$SAVED_STANDBY_SHA256" --json
pinned="$dst@sha256:$SAVED_STANDBY_SHA256"
bin/ociduet export "$pinned" --out release.oci.tar --json
```

Both commands read every reachable descriptor and payload by digest. No tag,
A address, A credentials or write permission on B is needed. An audit covers
this graph only. It cannot detect newer releases. Export requires OCI media
types throughout, apart from the attestation content described below. It writes an untagged [OCI image layout](https://github.com/opencontainers/image-spec/blob/v1.1.1/image-layout.md)
in a reproducible tar file, without unpacking any layers. Budget twice the
image size plus tar overhead for staging. The command rechecks the archive
before publishing it with mode `0600` and refuses to replace an existing path.
Record `archive_sha256` separately to check the tar bytes after transfer.

On a Linux recovery host, inspect the index and restore all platforms into
a fresh local layout. Verify the saved digest and signatures before deployment.

```sh
skopeo inspect --raw oci-archive:release.oci.tar | sha256sum
skopeo copy --all --preserve-digests oci-archive:release.oci.tar oci:restored:copy
```

Run `make offline-reader` with Skopeo and a container runtime to reproduce the
[fixture](tests/offline.py). We removed the registry before reading the export.
Both platform configs and all six original objects matched on Ubuntu with
Skopeo 1.13.3 and on Rocky Linux with Skopeo 1.22.2.
Podman 4.9.3 also loaded the host image without assigning a local tag.
The fixture tests data recovery only. It does not start application code.

With A stopped, the [Ubuntu run](tests/ubuntu/two-guest.json) read three
manifests and three blobs back from B. They occupied 11,829 bytes. The exported
tar was 20,480 bytes including the index and padding. To check the release,
we opened the tar and compared each of those six objects byte for byte.

## Recovery boundary

Supports SHA-256 [OCI image manifests and indexes](https://github.com/opencontainers/image-spec/blob/main/manifest.md)
and common Docker schema 2 images over the
[Distribution API](https://github.com/opencontainers/distribution-spec/blob/main/spec.md).
Provenance and SBOM attestations that BuildKit lists inside the image index are
copied and exported as opaque blobs, in the older image form and in the artifact
form that BuildKit 0.32 made the default. Their contents are not checked.
External layers, embedded data and any other manifest with a subject or artifact
type are rejected. One such entry in an index stops the whole image. Attestations
attached only as referrers, signatures, ACLs and other tags are outside this copy.
Verify release signatures separately.
A matching digest alone cannot establish who built the image or whether
the application is safe to run.

Before a cutover, isolate old writers, verify the pinned release on B
and test it in isolation. Only an operator may change deployment references.
No automatic promotion or traffic redirection occurs.

Use `main` for the local example. The [v0.1.0-rc.2 offline kit](https://github.com/fjvbn2003/duet-lab/releases/tag/v0.1.0-rc.2) contains an earlier build of `ociduet`. Use the instructions inside that kit.

Two-node tools in the same series: [pgduet](https://github.com/fjvbn2003/pgduet) (PostgreSQL) · [mariaduet](https://github.com/fjvbn2003/mariaduet) (MariaDB) · [valkeyduet](https://github.com/fjvbn2003/valkeyduet) (Valkey) · [clickduet](https://github.com/fjvbn2003/clickduet) (ClickHouse) · [etcdduet](https://github.com/fjvbn2003/etcdduet) (etcd) · [weedduet](https://github.com/fjvbn2003/weedduet) (SeaweedFS) · [sqliteduet](https://github.com/fjvbn2003/sqliteduet) (SQLite) · [couchduet](https://github.com/fjvbn2003/couchduet) (CouchDB) · [natsduet](https://github.com/fjvbn2003/natsduet) (NATS JetStream) · [s3duet](https://github.com/fjvbn2003/s3duet) (S3) · [gitduet](https://github.com/fjvbn2003/gitduet) (Git). [Duet Lab](https://github.com/fjvbn2003/duet-lab) compares them and ships the offline kit.

[Install and roll back](https://github.com/fjvbn2003/duet-lab/blob/main/docs/deployment.md) · [Report a problem or share a trial](https://github.com/fjvbn2003/ociduet/issues/new/choose) · [Branch policy](BRANCHING.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)
