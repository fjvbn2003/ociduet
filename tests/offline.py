"""Verify an exported archive with Skopeo after removing the fixture registry."""

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from integration import OPTIONS, seed, wait_ready
from runtime import instance, report


def skopeo(*args):
    return subprocess.run(["skopeo", *args], stdout=subprocess.PIPE, check=True, timeout=90).stdout


def recover(folder):
    version = skopeo("--version").decode().strip()
    archive = folder / "release.tar"
    with instance(OPTIONS) as b:
        wait_ready(b)
        objects, key = seed(b, "stable", b"second")
        receipt = report("export", "http://" + b + "/team/demo@" + key, "--out", archive)
        assert receipt["archive_sha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
    image = "oci-archive:" + str(archive)
    assert skopeo("inspect", "--raw", image) == objects["manifests/" + key][1]
    for arch in ("amd64", "arm64"):
        config = skopeo("--override-os", "linux", "--override-arch", arch, "inspect", "--config", image)
        assert json.loads(config)["architecture"] == arch
    restored = folder / "restored"
    skopeo("copy", "--all", "--preserve-digests", image, "oci:" + str(restored) + ":copy")
    for name, (_, data) in objects.items():
        blob = restored / "blobs" / "sha256" / name.split(":")[1]
        assert blob.read_bytes() == data
    return dict(reader=version, root=key, archive_sha256=receipt["archive_sha256"], matched=len(objects))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("do not run the trial with optimized Python")
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(recover(Path(work).resolve()), sort_keys=True))
