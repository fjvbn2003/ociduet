"""A deterministic two-platform OCI graph with a shared layer."""

import hashlib
import io
import json
import tarfile

INDEX = "application/vnd.oci.image.index.v1+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
CONFIG = "application/vnd.oci.image.config.v1+json"
LAYER = "application/vnd.oci.image.layer.v1.tar"
ATTESTATION = "application/vnd.in-toto+json"
EMPTY = "application/vnd.oci.empty.v1+json"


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


def attest(objects, root, artifact=False):
    """Add a build attestation to the index, as BuildKit does.

    BuildKit 0.32 and later write the artifact form by default, earlier versions
    and oci-artifact=false the image form.
    """
    objects = dict(objects)
    index = json.loads(objects.pop("manifests/" + root)[1])

    def add(kind, media, data):
        sha = digest(data)
        objects[kind + "/" + sha] = (media, data)
        return dict(mediaType=media, digest=sha, size=len(data))

    target = {k: index["manifests"][0][k] for k in ("mediaType", "digest", "size")}
    subject = target["digest"]
    statement = add(
        "blobs", ATTESTATION, encode(dict(_type="https://in-toto.io/Statement/v0.1", subject=[subject]))
    )
    statement["annotations"] = {"in-toto.io/predicate-type": "https://slsa.dev/provenance/v0.2"}
    nowhere = dict(os="unknown", architecture="unknown")
    if artifact:
        config = dict(add("blobs", EMPTY, b"{}"), data="e30=")
        extra = dict(artifactType="application/vnd.docker.attestation.manifest.v1+json", subject=target)
    else:
        rootfs = dict(type="layers", diff_ids=[statement["digest"]])
        config = add("blobs", CONFIG, encode(dict(**nowhere, rootfs=rootfs)))
        extra = {}
    manifest = add(
        "manifests",
        MANIFEST,
        encode(dict(schemaVersion=2, mediaType=MANIFEST, config=config, layers=[statement], **extra)),
    )
    notes = {
        "vnd.docker.reference.digest": subject,
        "vnd.docker.reference.type": "attestation-manifest",
    }
    index["manifests"].append(dict(manifest, platform=nowhere, annotations=notes))
    top = add("manifests", INDEX, encode(index))
    return objects, top["digest"]
