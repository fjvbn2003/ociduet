"""Start only disposable, loopback-bound instances, and remove them by full ID."""

import contextlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "bin" / "ociduet"
IMAGE = (
    "docker.io/library/registry@sha256:478f5cb50b0be69cec368703677c25cfc92f69b47dc35ad0d79f797f461f00d2"
)
PORT = 5000


def command(*args, status=0, env=None, timeout=45):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("OCIDUET_")}
    if env:
        clean.update(env)
    proc = subprocess.run(
        [sys.executable, str(TOOL), *map(str, args)],
        capture_output=True,
        text=True,
        timeout=timeout,
        env=clean,
    )
    if proc.returncode != status:
        raise RuntimeError(
            "unexpected %s exit %d, expected %d\n%s"
            % (args[0], proc.returncode, status, (proc.stderr or proc.stdout)[:500])
        )
    return proc.stdout


def report(*args, **kwargs):
    return json.loads(command(*args, "--json", **kwargs))


@contextlib.contextmanager
def instance(options=(), entry=(), env=None):
    rt = os.getenv("RUNTIME") or ("docker" if shutil.which("docker") else "podman")
    if rt not in ("docker", "podman"):
        raise ValueError("RUNTIME must be docker or podman")
    name = "ociduet-test-" + secrets.token_hex(8)

    def run(*cmd, **kwargs):
        return subprocess.run(
            [rt, *cmd], text=True, check=True, stdout=subprocess.PIPE, timeout=300, **kwargs
        ).stdout.strip()

    params = [x for key in env or {} for x in ("-e", key)]
    cid = run(
        "run",
        "-d",
        "--name",
        name,
        "--label",
        "ociduet.trial=" + name,
        "-p",
        "127.0.0.1::" + str(PORT),
        *params,
        *options,
        IMAGE,
        *entry,
        env=dict(os.environ, **(env or {})),
    )
    if not re.fullmatch("[0-9a-f]{64}", cid):
        raise RuntimeError("runtime did not return a full container ID")
    try:
        binding = run("port", cid, str(PORT) + "/tcp")
        match = re.fullmatch(r"127\.0\.0\.1:([0-9]+)", binding)
        if not match:
            raise RuntimeError("expected one loopback port")
        host, port = "127.0.0.1", int(match[1])
        for _ in range(120):
            try:
                with socket.create_connection((host, port), timeout=1):
                    break
            except OSError:
                time.sleep(0.25)
        else:
            raise RuntimeError("timed out waiting for the test service")
        yield host + ":" + str(port)
    finally:
        run("rm", "-fv", cid)
