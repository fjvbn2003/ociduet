"""Compare a moving tag with the original digest using two local OCI fixtures."""

import argparse
from contextlib import ExitStack

from runtime import command, report
from sample import graph
from test_registry import start_peer


def exercise():
    with ExitStack() as stack:
        a, b = start_peer(stack.callback), start_peer(stack.callback)
        old, digest = graph()
        alias = "manifests/stable"
        a.store = old.copy()
        a.store[alias] = old["manifests/" + digest]
        tag = a.url + ":stable"
        plan = report("plan", tag, b.url)
        missing = plan["metrics"]["missing_objects"]
        if missing != len(old) or plan["root"] != digest:
            raise RuntimeError("Expected the original graph on A and an empty B")

        new, moved = graph(b"release 2")
        a.store.update(new)
        a.store[alias] = new["manifests/" + moved]
        if report("plan", tag, b.url)["root"] == digest:
            raise RuntimeError("The tag did not change")
        command("apply", tag, b.url, "--approve", plan["approval"], status=1)
        if a.writes or b.writes or b.store:
            raise RuntimeError("An expired review must not upload any data")
        writes = len(b.writes)

        # Simulate a standby with the full previous release already present.
        # The mock serves reads only. A live copy needs two real registries.
        b.store = old.copy()
        pinned = a.url + "@" + digest
        command("verify", pinned, b.url)
        checked = report("check", pinned, b.url)
        if not checked["healthy"] or a.writes or b.writes:
            raise RuntimeError("Expected the pinned release to verify without writes")
        return missing, writes, len(b.store)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--lang", choices=("en", "ko"), default="en")
    args = parser.parse_args()
    missing, writes, old = exercise()
    if args.lang == "ko":
        print(f"로컬 OCI 모의 서버에서 stable 태그를 검토했습니다. B에 없는 객체 {missing}개.")
        print(f"태그가 바뀌어 이전 승인을 거부했습니다. B에 쓰기 요청 {writes}건.")
        print(f"이전 버전이 있는 B를 가정하고 원래 해시로 객체 {old}개를 검증했습니다.")
    else:
        print(f"Local OCI fixtures. Reviewed stable with {missing} objects missing on B.")
        print(f"The tag moved. Old approval refused, {writes} write requests to B.")
        print(f"With the old release preloaded on B, the original digest verified all {old} objects.")


if __name__ == "__main__":
    main()
