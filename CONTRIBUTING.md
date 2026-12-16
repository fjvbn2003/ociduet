# Contributing to ociduet

[한국어](CONTRIBUTING.ko.md) · [Branches and releases](BRANCHING.md) · [Security](SECURITY.md)

A useful first contribution can be a failing test, clearer example,
translation or a brief account of a restore drill. Test a truncated blob or a nested image index.

## Start with a small reproduction

1. Check the [issues](https://github.com/fjvbn2003/ociduet/issues) for related work.
   Include the command, versions, expected behavior and the smallest
   synthetic fixture that demonstrates the problem.
2. Fork the project and create a short-lived branch from current `main`.
3. Run the offline checks below, add a failing regression and run them again
   after the fix. Exercise the changed behavior on a disposable host.
4. Open a focused pull request against `main`. Describe the risk to existing
   data, test output, compatibility and how an operator can roll back.
   Drafts are welcome for early feedback.

### Offline

```sh
make lint test
```

`tests/test_demo.py` runs the local example with an empty home directory and
checks what readers see in [English](README.md) and [Korean](README.ko.md).
If behavior changes, run `python3 -B tests/demo.py` and `python3 -B tests/demo.py --lang ko`.
Explain the new result in both guides. Keep real addresses and credentials out of examples.

### Small live test

Use a clean test account and a separate host. Integration scripts can
create and remove containers, networks, volumes or local fixtures with
reserved names. Keep production credentials and data off this host.

```sh
make integration
```

## Safety and review

Keep exactly two service endpoints. A third host may observe a test.
A failed probe must never promote, replace, redirect or delete a writer.
Show both refused and successful operations when changing recovery behavior.
Cover a retry after interruption and preserve both originals on uncertainty.
Redact identifiers, secrets, local paths and private network details from
public output. Use [private reporting](SECURITY.md) for vulnerabilities.
