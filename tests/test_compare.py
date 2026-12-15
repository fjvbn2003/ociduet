"""The optional Skopeo experiment must stay within the scratch registries."""

import unittest

from compare_skopeo import references


class Comparison(unittest.TestCase):
    digest = "sha256:" + "9" * 64

    def test_compare_a_moving_tag_with_a_pinned_copy(self):
        a, b = "127.0.0.1:31001", "127.0.0.1:31002"
        by_tag = references(a, b, "tag", self.digest)
        by_digest = references(a, b, "digest", self.digest)
        self.assertEqual(by_tag, [f"docker://{host}/team/demo:stable" for host in (a, b)])
        self.assertEqual(by_digest, [f"docker://{host}/team/demo@{self.digest}" for host in (a, b)])

    def test_no_other_destination_or_ambiguous_references(self):
        a = "127.0.0.1:31001"
        for b in (
            a,
            "127.0.0.1:00",
            "127.0.0.1:65536",
            "localhost:443",
            "192.0.2.1:443",
            "127.0.0.1:2/path",
            "127.0.0.1:13\n",
            "127.0.0.1:2@host",
            "[::1]:443",
        ):
            for left, right in ((a, b), (b, a)):
                with self.subTest(left=left, right=right), self.assertRaises(ValueError):
                    references(left, right, "tag", self.digest)
        for kind, key in [
            ("other", self.digest),
            ("tag", "sha256:abcd"),
            ("digest", self.digest + "more"),
        ]:
            with self.assertRaises(ValueError):
                references(a, "127.0.0.1:31002", kind, key)
