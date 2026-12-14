"""Untrusted replies, stale approvals and the read-only health contract."""

import base64
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from runtime import command, report
from sample import INDEX, digest, encode, graph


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
        self.wfile.write(data)

    def do_POST(self):
        self.server.writes.append(self.path)
        self.send_response(202)
        self.send_header("Location", self.server.upload)
        self.end_headers()

    def do_PUT(self):
        self.server.writes.append(self.path)
        self.send_error(400)


class Registry(unittest.TestCase):
    def start(self):
        r = ThreadingHTTPServer(("127.0.0.1", 0), MockRegistry)
        r.store = {}
        r.gets = []
        r.writes = []
        r.header = r.redirect = None
        r.upload = "/v2/team/demo/blobs/uploads/test-id"
        r.url = "http://127.0.0.1:%s/team/demo" % r.server_port
        self.addCleanup(r.server_close)
        self.addCleanup(r.shutdown)
        threading.Thread(target=r.serve_forever, args=(0.01,), daemon=True).start()
        return r

    def setUp(self):
        self.a, self.b = self.start(), self.start()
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

    def test_docker_schema_two_image_with_untyped_manifest_body(self):
        config = "application/vnd.docker.container.image.v1+json"
        body = b"{}"
        d = dict(digest=digest(body), size=len(body), mediaType=config)
        self.a.store["blobs/" + digest(body)] = (config, body)
        image = encode(dict(schemaVersion=2, config=d, layers=[]))
        self.a.store["manifests/stable"] = ("application/vnd.docker.distribution.manifest.v2+json", image)
        p = self.plan()
        self.assertEqual((p["metrics"]["manifests"], p["metrics"]["blobs"]), (1, 1))
