# Contributing to ociduet

[한국어](CONTRIBUTING.ko.md) · [Branches and releases](BRANCHING.md) · [Security](SECURITY.md)

A’s `stable` tag moves after review. A layer is already on B when you come
back to the transfer. How many objects should the next plan list?

## Stop before the first write

Run the [registry tests](tests/test_registry.py) with Python 3.9+ on Linux
or macOS. The fixtures run without a registry account.

```sh
python3 -B -m unittest discover -s tests -p test_registry.py -k test_source_tag_movement -k test_expired_plan
```

One test moves the source tag. The other puts an object on B after review.
Both must reject the old approval. Check that B received zero writes
from the rejected operation.

## Upload one layer ahead of the copy

The [runtime helper](tests/runtime.py) starts two pinned registries with HTTP
on temporary loopback ports. Use local Docker or replace `docker` with
`podman` for local Podman.

```sh
RUNTIME=docker make integration
```

In the [integration test](tests/integration.py), the fresh plan after the tag
moves lists six missing objects. Upload one layer and review again. Five
should remain. Look for `reused_previously_uploaded_layer` and
`unchanged_target_tag` set to `true` in the last JSON line. B must keep
its original `stable` tag.

The [two-VM exercise](https://fjvbn2003.github.io/duet-lab/cases/ociduet.html#ubuntu)
shows 11,829 bytes of image objects and a 20,480-byte exported tar file.
Check each object against its digest when comparing the two.

## Start with a small reproduction

1. Check the [issues](https://github.com/fjvbn2003/ociduet/issues) for related work.
   Include the command, versions, expected behavior and the smallest
   synthetic fixture that demonstrates the problem.
2. Fork the project and create a short-lived branch from current `main`.
3. For a bug, show the failing case before the fix and run the full checks
   after the change.
4. Open a focused pull request against `main`. Describe the risk to existing
   data, test output, compatibility and how an operator can roll back.
   Drafts are welcome for early feedback.

### Other local tests

```sh
make lint test
```

`tests/test_demo.py` runs the local example with an empty home directory and
checks what readers see in [English](README.md) and [Korean](README.ko.md).
If behavior changes, run `python3 -B tests/demo.py` and `python3 -B tests/demo.py --lang ko`.
Explain the new result in both guides. Keep real addresses and credentials out of examples.

## Safety and review

Keep exactly two service endpoints. A third host may observe a test.
A failed probe must never promote, replace, redirect or delete a writer.
Show both refused and successful operations when changing recovery behavior.
Cover a retry after interruption and preserve both originals on uncertainty.
Redact identifiers, secrets, local paths and private network details from
public output. Use [private reporting](SECURITY.md) for vulnerabilities.
