"""Run against two real Distribution registries with no Docker image builds."""

import http.client
import json
import time
from urllib.parse import quote, urlsplit

from runtime import command, instance, report
from sample import INDEX, MANIFEST, graph

BASE = "/v2/team/demo/"
OPTIONS = ["-e", "REGISTRY_HTTP_RELATIVEURLS=true"]


def registry_call(addr, method, path, body=None, media="application/octet-stream", code=200):
    c = http.client.HTTPConnection(addr, timeout=15)
    try:
        c.request(method, path, body, {"Content-Type": media, "Accept": INDEX + ", " + MANIFEST})
        with c.getresponse() as response:
            data = response.read()
            if response.status != code:
                raise RuntimeError(
                    "fixture expected %d, got %d on %s %s"
                    % (code, response.status, method, path.split("?")[0])
                )
            return data, response.getheader("Location")
    finally:
        c.close()


def seed_blob(addr, name, data):
    _, location = registry_call(addr, "POST", BASE + "blobs/uploads/", b"", code=202)
    u = urlsplit(location)
    path = (
        u.path + "?" + (u.query + "&" if u.query else "") + "digest=" + quote(name.split("/")[1], safe="")
    )
    registry_call(addr, "PUT", path, data, code=201)


def seed(addr, tag, message):
    objects, root = graph(message)
    for name, (media, data) in objects.items():
        if name.startswith("blobs/"):
            seed_blob(addr, name, data)
        else:
            registry_call(addr, "PUT", BASE + name, data, media, code=201)
    registry_call(
        addr, "PUT", BASE + "manifests/" + tag, objects["manifests/" + root][1], INDEX, code=201
    )
    return objects, root


def exercise(a, b):
    for addr in [a, b]:
        for _ in range(120):
            try:
                registry_call(addr, "GET", "/v2/")
                break
            except (OSError, http.client.HTTPException):
                time.sleep(0.25)
        else:
            raise RuntimeError("registry startup failed")
    before, old = seed(b, "stable", b"standby-only")
    seed(a, "stable", b"first")
    source = "http://" + a + "/team/demo"
    dest = "http://" + b + "/team/demo"
    args = [source + ":stable", dest, "--allow-http"]
    initial = report("check", *args, status=1)
    assert initial["reasons"] == ["missing_objects"]
    stale = report("plan", *args)
    objects, key = seed(a, "stable", b"second")
    command("apply", *args, "--approve", stale["approval"], status=1)
    registry_call(b, "GET", BASE + "manifests/" + stale["root"], code=404)
    p = report("plan", *args)
    assert p["root"] == key and len(p["missing"]) == 6
    # Simulate a previous process that uploaded one layer and stopped.
    layer = next(iter(objects))
    seed_blob(b, layer, objects[layer][1])
    command("apply", *args, "--approve", p["approval"], status=1)
    p = report("plan", *args)
    assert len(p["missing"]) == 5 and layer.split("/")[1] not in p["missing"]
    command("apply", *args, "--approve", p["approval"])
    command("verify", *args)
    after = report("check", *args)
    assert after["healthy"] and after["metrics"]["missing_objects"] == 0
    assert report("plan", *args)["missing"] == []
    command("apply", *args, "--approve", p["approval"], status=1)
    for name, (_, data) in objects.items():
        assert registry_call(b, "GET", BASE + name)[0] == data
    assert registry_call(b, "GET", BASE + "manifests/stable")[0] == before["manifests/" + old][1]
    new, latest = seed(a, "stable", b"third")
    command("verify", *args, status=1)
    command("verify", source + "@" + key, dest, "--allow-http")
    registry_call(b, "GET", BASE + "manifests/" + latest, code=404)
    return dict(
        initial=initial,
        verified=after,
        root=key,
        unchanged_target_tag=True,
        reviewed_tag_moved_and_apply_refused=True,
        independent_gets=len(objects),
        reused_previously_uploaded_layer=True,
        verified_old_digest_after_tag_moved=True,
        platforms=["linux/amd64", "linux/arm64"],
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("do not run the drills with optimized Python")
    with instance(OPTIONS) as a, instance(OPTIONS) as b:
        print(json.dumps(exercise(a, b), sort_keys=True))
