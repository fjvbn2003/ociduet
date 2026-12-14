"""A deterministic two-platform OCI graph with a shared layer."""

import hashlib
import io
import json
import tarfile

INDEX = "application/vnd.oci.image.index.v1+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
CONFIG = "application/vnd.oci.image.config.v1+json"
LAYER = "application/vnd.oci.image.layer.v1.tar"


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def encode(doc):
    return json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()


def graph(message=b"verified\n"):
    objects = {}

    def add(kind, media, data):
        sha = digest(data)
        objects[kind + "/" + sha] = (media, data)
        return dict(mediaType=media, digest=sha, size=len(data))

    out = io.BytesIO()
    with tarfile.open(mode="w", fileobj=out, format=tarfile.USTAR_FORMAT) as tf:
        info = tarfile.TarInfo("message.txt")
        info.size = len(message)
        tf.addfile(info, io.BytesIO(message))
    layer = add("blobs", LAYER, out.getvalue())
    children = []
    for arch in ["amd64", "arm64"]:
        platform = dict(os="linux", architecture=arch)
        config = add(
            "blobs",
            CONFIG,
            encode(dict(**platform, rootfs=dict(type="layers", diff_ids=[layer["digest"]]))),
        )
        child = add(
            "manifests",
            MANIFEST,
            encode(dict(schemaVersion=2, mediaType=MANIFEST, config=config, layers=[layer])),
        )
        children.append(dict(child, platform=platform))
    root = add("manifests", INDEX, encode(dict(schemaVersion=2, mediaType=INDEX, manifests=children)))
    return objects, root["digest"]
