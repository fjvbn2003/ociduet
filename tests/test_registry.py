"""Untrusted replies, stale approvals and the read-only health contract."""

import base64
import json
import os
import signal
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from runtime import TOOL, command, report
from sample import INDEX, attest, digest, encode, graph


class MockRegistry(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.gets.append((self.path, self.headers.get("Authorization")))
        if self.path == "/v2/":
            self.send_response(200)
            self.end_headers()
            return
        path = self.path.split("/v2/team/demo/")[-1]
        if self.server.redirect:
            self.send_response(307)
            self.send_header("Location", self.server.redirect)
            self.end_headers()
            return
        if path not in self.server.store:
            self.send_error(404)
            return
        media, data = self.server.store[path]
        self.send_response(200)
        self.send_header("Content-Type", media)
        self.send_header("Docker-Content-Digest", self.server.header or digest(data))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if path == self.server.hold:
            self.wfile.write(data[:1])
            self.server.holding.set()
            self.server.release.wait(30)
            return
        self.wfile.write(data)

    def do_POST(self):
        self.server.writes.append(self.path)
        self.send_response(202)
        self.send_header("Location", self.server.upload)
        self.end_headers()

    def do_PUT(self):
        self.server.writes.append(self.path)
        self.send_error(400)


def start_peer(on_cleanup):
    r = ThreadingHTTPServer(("127.0.0.1", 0), MockRegistry)
    r.store = {}
    r.gets = []
    r.writes = []
    r.header = r.redirect = r.hold = None
    r.upload = "/v2/team/demo/blobs/uploads/test-id"
    r.url = "http://127.0.0.1:%s/team/demo" % r.server_port
    on_cleanup(r.server_close)
    threading.Thread(target=r.serve_forever, args=(0.01,), daemon=True).start()
    on_cleanup(r.shutdown)
    return r


class Registry(unittest.TestCase):
    def setUp(self):
        self.a, self.b = start_peer(self.addCleanup), start_peer(self.addCleanup)
        self.objects, self.root = graph()
        self.a.store = self.objects.copy()
        self.a.store["manifests/stable"] = self.objects["manifests/" + self.root]
        self.args = [self.a.url + ":stable", self.b.url]

    def plan(self, *more):
        return report("plan", *self.args, *more)

    def test_shared_blobs_are_counted_once_and_root_digest_is_pinned(self):
        p = self.plan()
        self.assertEqual(p["root"], self.root)
        self.assertEqual(p["target"], self.b.url + "@" + self.root)
        self.assertEqual(
            p["metrics"],
            {
                "manifests": 3,
                "blobs": 3,
                "total_bytes": sum(len(v) for _, v in self.objects.values()),
                "missing_objects": 6,
            },
        )
        self.assertRegex(p["approval"], "^[0-9a-f]{64}$")
        self.assertEqual((self.a.writes, self.b.writes), ([], []))
        self.assertEqual(self.plan(), p)

    def test_explicit_digest_source_needs_the_requested_hash(self):
        p = report("plan", self.a.url + "@" + self.root, self.b.url)
        self.assertEqual(p["root"], self.root)
        self.a.store["manifests/" + self.root] = (INDEX, b"{}")
        command("plan", self.a.url + "@" + self.root, self.b.url, status=1)

    def test_healthy_requires_bytes_from_every_blob_on_both_sides(self):
        self.b.store = self.objects.copy()
        r = report("check", *self.args)
        self.assertTrue(r["healthy"])
        self.assertEqual(r["nodes"], dict(a=True, b=True))
        self.assertEqual(r["reasons"], [])
        self.assertIn("ociduet_healthy 1", command("check", *self.args, "--prometheus"))
        command("verify", *self.args)
        self.b.store[next(iter(self.objects))] = ("application/octet-stream", b"broken")
        command("verify", *self.args, status=1)
        self.assertEqual(report("check", *self.args, status=1)["reasons"], ["target_invalid"])
        self.assertEqual(self.b.writes, [])

    def test_missing_target_is_a_degraded_reachable_node(self):
        r = report("check", *self.args, status=1)
        self.assertEqual(r["metrics"]["missing_objects"], 6)
        self.assertEqual(r["nodes"], {"a": True, "b": True})
        self.assertEqual(r["reasons"], ["missing_objects"])
        self.assertNotIn("demo", json.dumps(r))
        self.assertEqual(self.b.writes, [])

    def test_expired_plan_is_rejected_before_the_first_post(self):
        p = self.plan()
        name = next(iter(self.objects))
        self.b.store[name] = self.objects[name]
        command("apply", *self.args, "--approve", p["approval"], status=1)
        self.assertNotEqual(self.plan()["approval"], p["approval"])
        self.assertEqual(self.b.writes, [])

    def test_source_tag_movement_invalidates_review(self):
        old = self.plan()
        objects, root = graph(b"different")
        self.a.store.update(objects)
        self.a.store["manifests/stable"] = objects["manifests/" + root]
        command("apply", *self.args, "--approve", old["approval"], status=1)
        self.assertEqual(self.b.writes, [])

    def test_size_and_object_budgets(self):
        count = self.plan()["metrics"]["total_bytes"]
        self.assertEqual(self.plan("--max-bytes", count)["metrics"]["total_bytes"], count)
        command("plan", *self.args, "--max-bytes", count - 1, status=1)
        command("plan", *self.args, "--max-objects", 5, status=1)
        self.assertEqual(self.b.writes, [])

    def test_digest_header_and_same_length_corruption(self):
        self.a.header = "sha256:" + "f" * 64
        command("plan", *self.args, status=1)
        self.a.header = None
        key = next(iter(self.objects))
        media, layer = self.objects[key]
        self.a.store[key] = (media, b"x" * len(layer))
        command("plan", *self.args, status=1)
        self.assertEqual(self.b.writes, [])

    def test_descriptor_must_bind_size_type_and_digest(self):
        for change in (
            {"size": True},
            {"size": 1},
            {"mediaType": INDEX},
            {"digest": "sha256:../x"},
            {"urls": ["https://example.invalid/"]},
            {"data": "AA=="},
        ):
            d = json.loads(self.objects["manifests/" + self.root][1])
            d["manifests"][0].update(change)
            self.a.store["manifests/stable"] = (INDEX, encode(d))
            with self.subTest(change=change):
                command("plan", *self.args, status=1)
        self.assertEqual(self.b.writes, [])

    def test_duplicate_json_properties_and_subjects_are_refused(self):
        data = self.objects["manifests/" + self.root][1]
        for prefix in (b'{"schemaVersion":2,', b'{"subject":{},', b'{"layers":[],'):
            self.a.store["manifests/stable"] = (INDEX, prefix + data[1:])
            command("plan", *self.args, status=1)

    def test_basic_and_bearer_credentials_remain_scoped(self):
        env = {
            "OCIDUET_A_USER": "alice",
            "OCIDUET_A_PASSWORD": "local-secret",
            "OCIDUET_B_TOKEN": "other-secret",
        }
        output = command("plan", *self.args, env=env)
        self.assertNotIn("secret", output)
        self.assertEqual(
            {v for _, v in self.a.gets}, {"Basic " + base64.b64encode(b"alice:local-secret").decode()}
        )
        self.assertEqual({v for _, v in self.b.gets}, {"Bearer other-secret"})
        command("plan", *self.args, env=dict(env, OCIDUET_A_TOKEN="conflict"), status=2)

    def test_credentialed_calls_never_follow_download_redirects(self):
        self.a.redirect = self.b.url + "/leak"
        command("plan", *self.args, env={"OCIDUET_A_TOKEN": "secret"}, status=1)
        self.assertFalse(any(path.endswith("/leak") or auth for path, auth in self.b.gets))

    def test_upload_cannot_escape_destination(self):
        approved = self.plan()["approval"]
        for url in (
            self.a.url + "/steal",
            "//example.invalid/x",
            "/not-an-upload",
            "/v2/team/demo/blobs/uploads/../x",
            "/v2/other/blobs/uploads/test",
            "/v2/team/demo/blobs/uploads/x?digest=bad",
        ):
            self.b.upload = url
            self.b.writes.clear()
            command("apply", *self.args, "--approve", approved, status=1)
            self.assertEqual(self.b.writes, ["/v2/team/demo/blobs/uploads/"])
            self.assertEqual(self.a.writes, [])

    def test_urls_are_unambiguous_and_distinct(self):
        for source in [
            self.a.url,
            self.a.url + ":bad tag",
            self.a.url + "/../x:stable",
            "http://example.invalid/demo:stable",
            "https://name:secret@example.invalid/a:test",
            self.a.url + ":test?secret=abc",
            self.a.url + ":test#frag",
            self.a.url + "@sha256:1234",
            self.b.url + ":stable",
        ]:
            with self.subTest(source=source):
                command("plan", source, self.b.url, status=2)
        command("plan", self.args[0], self.b.url + ":stable", status=2)
        command("apply", *self.args, "--approve", "abc", status=2)
        self.assertEqual(self.a.gets + self.b.gets, [])

    def test_missing_source_and_malformed_credentials_fail_closed(self):
        self.a.store.clear()
        r = report("check", *self.args, status=1)
        self.assertFalse(r["healthy"])
        self.assertNotIn("stable", json.dumps(r))
        command("plan", *self.args, env={"OCIDUET_B_USER": "u"}, status=2)
        command("plan", *self.args, env={"OCIDUET_B_TOKEN": "bad\nheader"}, status=2)
        self.assertEqual(self.b.writes, [])

    def test_nested_index_and_duplicate_child_references(self):
        child = self.objects["manifests/" + self.root][1]
        desc = dict(digest=self.root, mediaType=INDEX, size=len(child))
        nested = encode(dict(schemaVersion=2, mediaType=INDEX, manifests=[desc, desc]))
        self.a.store["manifests/stable"] = (INDEX, nested)
        self.assertEqual(self.plan()["metrics"]["manifests"], 4)
        self.assertEqual(sum(path.endswith(self.root) for path, _ in self.a.gets), 1)

    def test_repeated_blob_with_inconsistent_descriptor_blocks_the_entire_plan(self):
        doc = json.loads(self.objects["manifests/" + self.root][1])
        desc = dict(doc["manifests"][0])
        desc["size"] += 1
        doc["manifests"].append(desc)
        self.a.store["manifests/stable"] = (INDEX, encode(doc))
        command("plan", *self.args, status=1)
        self.assertEqual(self.b.writes, [])

    def attested(self, **options):
        objects, root = attest(self.objects, self.root, **options)
        self.a.store = dict(objects)
        self.a.store["manifests/stable"] = objects["manifests/" + root]
        return objects, root

    def test_index_with_build_attestations_is_copied_whole_and_exported(self):
        for artifact in (False, True):
            with self.subTest(artifact=artifact):
                objects, root = self.attested(artifact=artifact)
                self.b.store = {}
                p = self.plan()
                self.assertEqual(p["root"], root)
                self.assertEqual((p["metrics"]["manifests"], p["metrics"]["blobs"]), (4, 5))
                self.b.store = dict(objects)
                command("verify", *self.args)
                self.assertTrue(report("audit", p["target"])["verified"])
                with tempfile.TemporaryDirectory() as work:
                    out = Path(work) / "release.tar"
                    report("export", p["target"], "--out", out)
                    with tarfile.open(out, "r:") as archive:
                        for name, (_, data) in objects.items():
                            stored = archive.extractfile("blobs/sha256/" + name.split(":")[1]).read()
                            self.assertEqual(stored, data)

    def test_only_an_attestation_of_a_listed_image_is_accepted_as_an_artifact(self):
        elsewhere = dict(mediaType=INDEX, digest="sha256:" + "0" * 64, size=5)
        for change in (
            dict(artifactType="application/vnd.example.signature.v1"),
            dict(subject=elsewhere),
            dict(subject=["list"]),
            dict(subject=None),
            dict(config=dict(mediaType="application/vnd.oci.empty.v1+json", digest="x", size=2)),
            dict(layers=[json.loads(self.objects["manifests/" + self.root][1])["manifests"][0]]),
        ):
            objects, root = self.attested(artifact=True)
            index = json.loads(objects["manifests/" + root][1])
            entry = index["manifests"][-1]
            media, data = objects["manifests/" + entry["digest"]]
            data = encode(dict(json.loads(data), **change))
            entry.update(digest=digest(data), size=len(data))
            self.a.store["manifests/" + digest(data)] = (media, data)
            self.a.store["manifests/stable"] = (INDEX, encode(index))
            with self.subTest(change=change):
                with self.assertRaisesRegex(RuntimeError, "are unsupported|unsupported media type"):
                    self.plan()
        # On its own, an attestation would leave its subject behind.
        objects, root = self.attested(artifact=True)
        entry = json.loads(objects["manifests/" + root][1])["manifests"][-1]
        self.a.store["manifests/stable"] = objects["manifests/" + entry["digest"]]
        with self.assertRaisesRegex(RuntimeError, "referrers and artifacts are unsupported"):
            self.plan()

    def test_unsupported_media_type_is_named_in_the_error(self):
        for media, shown in (
            ("application/vnd.example.model.v1", '"application/vnd.example.model.v1"'),
            ("bad\x1b[31m\nname" + "x" * 500, r'"bad\u001b[31m\nname'),
            (["list"], '["list"]'),
        ):
            doc = json.loads(self.objects["manifests/" + self.root][1])
            doc["manifests"][0]["mediaType"] = media
            self.a.store["manifests/stable"] = (INDEX, encode(doc))
            with self.subTest(media=media):
                with self.assertRaisesRegex(RuntimeError, "unsupported media type") as failure:
                    self.plan()
                self.assertIn(shown, str(failure.exception))
                self.assertNotIn("\x1b", str(failure.exception))
                self.assertLess(len(str(failure.exception)), 350)

    def test_docker_schema_two_image_with_untyped_manifest_body(self):
        config = "application/vnd.docker.container.image.v1+json"
        body = b"{}"
        d = dict(digest=digest(body), size=len(body), mediaType=config)
        self.a.store["blobs/" + digest(body)] = (config, body)
        image = encode(dict(schemaVersion=2, config=d, layers=[]))
        self.a.store["manifests/stable"] = ("application/vnd.docker.distribution.manifest.v2+json", image)
        p = self.plan()
        self.assertEqual((p["metrics"]["manifests"], p["metrics"]["blobs"]), (1, 1))

    def test_audit_reads_every_standby_object_without_source_access(self):
        self.b.store = self.objects.copy()
        p = self.plan()
        self.assertEqual(p["standby_sha256"], self.root[7:])
        self.a.gets.clear()
        self.b.gets.clear()
        credentials = {"OCIDUET_A_USER": "ignored", "OCIDUET_B_TOKEN": "test-b"}
        r = report("audit", p["target"], env=credentials)
        self.assertTrue(r["verified"])
        self.assertEqual(r["metrics"], {k: v for k, v in p["metrics"].items() if k != "missing_objects"})
        self.assertEqual({k for k, v in self.b.gets}, {"/v2/team/demo/" + x for x in self.objects})
        self.assertTrue(all(v == "Bearer test-b" for k, v in self.b.gets))
        self.assertEqual(r, report("audit", self.b.url, "--expect-sha256", p["standby_sha256"]))
        self.assertEqual(r, report("audit", self.b.url, "--expect-sha256", self.root))
        self.assertEqual(self.a.gets, self.a.writes)
        self.assertEqual(self.b.writes, [])
        for name in self.objects:
            with self.subTest(missing=name):
                self.b.store.pop(name)
                self.assertEqual(command("audit", p["target"], status=1), "")
                self.b.store[name] = self.objects[name]

    def test_audit_never_resolves_a_tag_or_accepts_conflicting_pins(self):
        for target in (
            self.b.url,
            self.b.url + ":latest",
            self.b.url + "@sha256:123",
            self.b.url + "@evil",
        ):
            command("audit", target, status=2)
        for target in (self.b.url + ":stable", self.b.url + "@" + self.root):
            command("audit", target, "--expect-sha256", self.root, status=2)
        for invalid in ("", "0" * 65, "0" * 63, "sha256:" + "a" * 63, "x" * 64):
            command("audit", self.b.url, "--expect-sha256", invalid, status=2)
        self.assertEqual(self.b.gets + self.b.writes, [])

    def test_export_writes_a_deterministic_complete_layout_and_never_overwrites(self):
        self.b.store = self.objects.copy()
        with tempfile.TemporaryDirectory() as work:
            t = Path(work)
            first, second = t / "release.oci.tar", t / "copy.oci.tar"
            args = ["export", self.b.url + "@" + self.root, "--out"]
            result = report(*args, first)
            self.assertTrue(result["verified"])
            self.assertEqual(result["archive_sha256"], digest(first.read_bytes())[7:])
            self.assertEqual(result["archive_bytes"], first.stat().st_size)
            self.assertEqual(first.stat().st_mode & 0o777, 0o600)
            self.assertEqual(result, report(*args, second))
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with tarfile.open(first, "r:") as archive:
                members = archive.getmembers()
                self.assertEqual(len(members), len(self.objects) + 4)
                self.assertTrue(all(m.mtime == 0 for m in members))
                self.assertEqual({m.name for m in members if m.isdir()}, {"blobs", "blobs/sha256"})
                self.assertEqual(sum(m.isfile() for m in members), len(self.objects) + 2)
                self.assertEqual(
                    json.load(archive.extractfile("oci-layout")), {"imageLayoutVersion": "1.0.0"}
                )
                index = json.load(archive.extractfile("index.json"))
                self.assertEqual(index["schemaVersion"], 2)
                (root,) = index["manifests"]
                self.assertNotIn("annotations", root)
                self.assertEqual(root["digest"], self.root)
                self.assertEqual(root["mediaType"], INDEX)
                self.assertEqual(root["size"], len(self.objects["manifests/" + self.root][1]))
                for name, (_, data) in self.objects.items():
                    self.assertEqual(
                        archive.extractfile("blobs/sha256/" + name.split(":")[1]).read(), data
                    )
            before = first.read_bytes()
            command(*args, first, status=1)
            link = t / "symlink"
            link.symlink_to(t / "other")
            command(*args, link, status=1)
            self.assertTrue(link.is_symlink())
            self.assertFalse((t / "other").exists())
            self.assertEqual(first.read_bytes(), before)
            self.assertEqual(self.a.gets + self.b.writes, [])

    def test_export_failure_never_publishes_a_partial_image(self):
        self.b.store = self.objects.copy()
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / "release.tar"
            args = ["export", self.b.url, "--expect-sha256", self.root, "--out", target]
            command(*args, "--max-objects", "5", status=1)
            command(*args, "--max-bytes", "1024", status=1)
            key = next(iter(self.objects))
            media, layer = self.objects[key]
            self.b.store[key] = media, b"x" * len(layer)
            command(*args, status=1)
            self.assertEqual(list(Path(work).iterdir()), [])

    def test_docker_manifests_can_be_audited_but_are_never_rewritten_for_export(self):
        media = "application/vnd.docker.distribution.manifest.list.v2+json"
        _, data = self.objects["manifests/" + self.root]
        changed = encode(dict(json.loads(data), mediaType=media))
        key = digest(changed)
        self.b.store = self.objects.copy()
        self.b.store["manifests/" + key] = (media, changed)
        url = self.b.url + "@" + key
        self.assertTrue(report("audit", url)["verified"])
        with tempfile.TemporaryDirectory() as directory:
            command("export", url, "--out", Path(directory) / "immutable.tar", status=1)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def stop(self, peer, key, place, args, signum, reader=True):
        """Send a signal while the command holds a private copy and waits for the rest of one body."""
        peer.hold, peer.holding, peer.release = key, threading.Event(), threading.Event()
        self.addCleanup(peer.release.set)
        with subprocess.Popen(
            [sys.executable, str(TOOL), *map(str, args)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=dict(os.environ, TMPDIR=str(place)),
        ) as p:
            self.assertTrue(peer.holding.wait(15), "the transfer did not start")
            self.assertEqual(len(list(place.iterdir())), 1)
            if not reader:
                p.stderr.close()
            p.send_signal(signum)
            p.send_signal(signal.SIGTERM)  # a second signal must not interrupt the cleanup
            self.assertIn(p.wait(timeout=10), (-signum, -signal.SIGTERM))
            errors = p.stderr.read() if reader else None
        peer.hold = None
        peer.release.set()
        if reader:
            self.assertIn(b"stopped by a signal", errors)
            self.assertNotIn(b"Traceback", errors)
        self.assertEqual(list(place.iterdir()), [])

    def test_stop_signals_remove_the_private_copy(self):
        approval = self.plan()["approval"]
        blob = [x for x in self.objects if x.startswith("blobs/")][-1]
        self.b.store = self.objects.copy()
        with tempfile.TemporaryDirectory() as directory:
            place = Path(directory)
            pinned = self.b.url + "@" + self.root
            for signum in (signal.SIGTERM, signal.SIGHUP):
                with self.subTest(signal=signum):
                    self.stop(self.a, blob, place, ["apply", *self.args, "--approve", approval], signum)
                    self.stop(self.b, blob, place, ["export", pinned, "--out", place / "x.tar"], signum)
            # The terminal is gone after SIGHUP, so the message cannot be written.
            self.stop(self.b, blob, place, ["export", pinned, "--out", place / "x.tar"], signal.SIGHUP, False)
            self.assertEqual(self.b.writes, [])
            command("export", pinned, "--out", place / "x.tar")

    def test_a_signal_ignored_by_the_caller_stays_ignored(self):
        code = (
            "import os, runpy, signal, sys\n"
            "m = runpy.run_path(sys.argv[1])\n"
            "g = m['main'].__globals__\n"
            "g['perform'] = lambda *args: [os.kill(os.getpid(), x) for x in m['STOP_SIGNALS']] and 0\n"
            "sys.argv = sys.argv[1:]\n"
            "sys.exit(m['main']())\n"
        )

        def ignore():
            for name in (signal.SIGTERM, signal.SIGHUP):
                signal.signal(name, signal.SIG_IGN)

        call = [sys.executable, "-c", code, str(TOOL), "apply", *self.args, "--approve", "a" * 64]
        p = subprocess.run(call, capture_output=True, preexec_fn=ignore, timeout=8)
        self.assertEqual((p.returncode, p.stderr), (0, b""))

    def test_a_copy_left_by_a_killed_export_is_reported_and_kept(self):
        self.b.store = self.objects.copy()
        with tempfile.TemporaryDirectory() as directory:
            old = Path(directory) / ".ociduet-old"
            old.mkdir()
            (old / "image.tar").write_bytes(b"partial")
            (Path(directory) / ".ociduet-running").mkdir()
            os.utime(old, (time.time() - 90000,) * 2)
            call = ["export", self.b.url + "@" + self.root, "--out", str(Path(directory) / "x.tar")]
            p = subprocess.run([sys.executable, str(TOOL), *call], capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("unfinished copies older than one day beside --out: 1,", p.stderr)
            self.assertIn(".ociduet-old", p.stderr)
            self.assertNotIn("running", p.stderr)
            self.assertEqual((old / "image.tar").read_bytes(), b"partial")
