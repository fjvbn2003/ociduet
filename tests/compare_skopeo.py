"""Which release is copied when a tag moves after review? Two local registries only."""

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from integration import BASE, OPTIONS, registry_call, seed, wait_ready
from runtime import IMAGE, command, instance, report
from sample import digest


def references(a, b, mode, original):
    for addr in (a, b):
        if not re.fullmatch(r"127\.0\.0\.1:[1-9][0-9]{0,4}", addr) or int(addr.split(":")[1]) > 65535:
            raise ValueError("expected a loopback port")
    if a == b or mode not in ("tag", "digest") or not re.fullmatch(r"sha256:[0-9a-f]{64}", original):
        raise ValueError("invalid comparison")
    suffix = ":stable" if mode == "tag" else "@" + original
    return ["docker://" + addr + "/team/demo" + suffix for addr in (a, b)]


def transfer(binary, folder, *args):
    # Keep the system policy in force. No inherited profile or remote credentials.
    result = subprocess.run(
        [binary, *args],
        cwd=folder,
        stdin=subprocess.DEVNULL,
        text=True,
        capture_output=True,
        timeout=90,
        env={"HOME": str(folder), "XDG_RUNTIME_DIR": str(folder), "TMPDIR": str(folder)},
    )
    if result.returncode:
        raise RuntimeError(f"Skopeo exited {result.returncode}: {result.stderr[-400:]}")
    return result.stdout.strip()


def read_tag(addr):
    return digest(registry_call(addr, "GET", BASE + "manifests/stable")[0])


def compare(binary, folder):
    version = transfer(binary, folder, "--version")
    if not version.startswith("skopeo version "):
        raise RuntimeError("unexpected Skopeo version")
    auth = folder / "auth.json"
    auth.write_text('{"auths":{}}', encoding="ascii")
    observations = {}
    for mode in ("tag", "digest", "duet"):
        # Each policy starts with the same independent destination tag.
        with instance(OPTIONS) as a, instance(OPTIONS) as b:
            wait_ready(a)
            wait_ready(b)
            _, old = seed(b, "stable", b"standby")
            reviewed, first = seed(a, "stable", b"reviewed")
            assert read_tag(a) == first and read_tag(b) == old
            source = "http://" + a + "/team/demo"
            dest = "http://" + b + "/team/demo"
            args = [source + ":stable", dest, "--allow-http"]
            if mode == "duet":
                plan = report("plan", *args)
                assert plan["root"] == first
            latest, second = seed(a, "stable", b"moved")
            assert len({first, second, old}) == 3 and read_tag(a) == second
            if mode == "duet":
                command("apply", *args, "--approve", plan["approval"], status=1)
                for key in (first, second):
                    registry_call(b, "GET", BASE + "manifests/" + key, code=404)
                assert read_tag(b) == old
                # Review the original digest explicitly instead of trusting stable.
                pinned = [source + "@" + first, dest, "--allow-http"]
                fresh = report("plan", *pinned)
                assert fresh["root"] == first
                command("apply", *pinned, "--approve", fresh["approval"])
                command("verify", *pinned)
            else:
                transfer(
                    binary,
                    folder,
                    "copy",
                    "--all",
                    "--preserve-digests",
                    "--authfile",
                    str(auth),
                    "--src-tls-verify=false",
                    "--dest-tls-verify=false",
                    *references(a, b, mode, first),
                )
            expected, root, absent = (
                (latest, second, first) if mode == "tag" else (reviewed, first, second)
            )
            assert len(expected) == 6
            for name, (_, data) in expected.items():
                actual = registry_call(b, "GET", BASE + name)[0]
                assert actual == data and digest(actual) == name.split("/", 1)[1]
            registry_call(b, "GET", BASE + "manifests/" + absent, code=404)
            stable = read_tag(b)
            assert stable == (second if mode == "tag" else old)
            observations[mode] = dict(
                target_tag_unchanged=stable == old,
                copied_reviewed_digest=root == first,
                verified_objects=len(expected),
            )
    return dict(schema=1, image=IMAGE, skopeo=version, results=observations, stale_plan_refused=True)


if __name__ == "__main__":
    binary = shutil.which("skopeo")
    if not binary or not __debug__:
        raise SystemExit("Use Skopeo and run Python without -O.")
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(compare(os.path.abspath(binary), Path(tmp)), indent=2, sort_keys=True))
