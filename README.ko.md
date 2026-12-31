# ociduet

[English](README.md) · [그림으로 보기](#승인한-뒤-바뀐-태그) · [로컬 실습](#검토가-끝난-뒤-태그-바꾸기) · [실패·복구 데모](https://fjvbn2003.github.io/duet-lab/tools.html?tool=ociduet&lang=ko) · [Wiki](https://github.com/fjvbn2003/ociduet/wiki) · [기여 방법](CONTRIBUTING.ko.md) · [보안 제보](SECURITY.md) · [CI](https://github.com/fjvbn2003/ociduet/actions/workflows/ci.yml)

**원본 레지스트리의 이미지 한 개를 두 번째 OCI 레지스트리에 복사하고, 모든 구성 요소를 SHA-256으로 검증합니다.**

검토한 `stable` 태그가 바뀌면 이전 승인을 거부합니다.
전송이 중단됐을 때는 새 계획을 검토한 뒤 빠진 객체만 추가합니다.
대상의 기존 태그는 그대로 둡니다. 결과물은 `저장소@sha256:…` 형식입니다.

Linux 또는 macOS에서 Python 3.9 이상과 [실행 파일 하나](bin/ociduet)로 동작합니다.
상주 프로세스나 Docker 소켓이 필요하지 않습니다.

## 검토가 끝난 뒤 태그 바꾸기

이 저장소의 `main`에서 **Code → Download ZIP**을 선택하세요. 압축을 풀고 `ociduet-main` 폴더에서 실행합니다. 이미 복제했다면 같은 브랜치의 최상위 폴더를 사용하세요.

임시 로컬 레지스트리 모의 서버 두 대와 실제 클라이언트를 사용합니다. 두 번째 검사에서는 B에 이전 버전을 미리 넣어 둡니다. 컨테이너나 실제 계정은 필요 없습니다.

```sh
python3 -B tests/demo.py --lang ko
```

예상 출력

```text
로컬 OCI 모의 서버에서 stable 태그를 검토했습니다. B에 없는 객체 6개.
태그가 바뀌어 이전 승인을 거부했습니다. B에 쓰기 요청 0건.
이전 버전이 있는 B를 가정하고 원래 해시로 객체 6개를 검증했습니다.
```

새 해시를 검토한 뒤 복사하세요. 마지막 줄은 미리 넣은 파일을 읽은 결과입니다. 실제 업로드 시험은 아래 `make integration`을 사용합니다.

[실험 결과와 다른 방식 비교](https://fjvbn2003.github.io/duet-lab/cases/ko/ociduet.html) · [두 VM 실측](tests/two-guest.json)

### 승인한 뒤 바뀐 태그

[![원본 태그가 D2로 바뀌고 B의 태그는 B0을 가리킵니다. 검토한 원본은 D1입니다.](docs/recovery.ko.svg)](https://fjvbn2003.github.io/duet-lab/flow.html?tool=ociduet&lang=ko&step=1)

로컬 예제에서는 승인한 이미지가 이미 B에 있습니다. 아래 실험에서는 전송 전에 A의 태그가 바뀝니다. D1, D2, B0은 그림에서만 쓰는 약칭입니다. 배포할 때는 B에서 승인한 전체 다이제스트로 매니페스트와 레이어를 확인하세요.

[직접 조작하기](https://fjvbn2003.github.io/duet-lab/flow.html?tool=ociduet&lang=ko&step=1) · [짧은 GIF 보기](https://fjvbn2003.github.io/duet-lab/animations/ociduet.ko.gif) · [복구 전 확인 순서](https://github.com/fjvbn2003/duet-lab/wiki/Recovery-decisions-KO)

## 양쪽 모두 다이제스트를 고정하고 있나요?

[Skopeo](https://github.com/containers/skopeo/blob/main/docs/skopeo-copy.1.md)도
원본과 대상을 모두 다이제스트로 지정하면 검토한 이미지를 복사하며 B의 기존 태그를
그대로 둘 수 있습니다. 이 절차로 충분한 팀도 있습니다. ociduet은 적용 전 태그
이동 확인과 계획 승인, B 단독 검증과 내보내기를 지원합니다.

독립된 레지스트리 두 대를 비교마다 새로 만들고 원본 태그를 검토 후 이동했습니다.
Ubuntu 24.04의 Skopeo 1.13.3과 Rocky Linux 9.8의 Skopeo 1.22.2에서 같은 결과를
확인했습니다. 두 복사 방법에 모두 `copy --all --preserve-digests`를 썼습니다.
두 플랫폼용 이미지의 전체 객체 6개와 마지막 태그를 GET으로 대조했습니다.

| 태그 이동 후 동작 | B로 복사한 이미지 | B의 기존 stable 태그 |
| --- | --- | --- |
| Skopeo 양쪽 `:stable` | 새 이미지 | 교체 |
| Skopeo 양쪽 `@sha256:…` | 원래 검토한 이미지 | 유지 |
| ociduet 기존 승인값 | 인덱스 복사 전 거절 | 유지 |
| ociduet 원래 다이제스트로 재승인 | 원래 검토한 이미지 | 유지 |

Skopeo와 Docker 또는 Podman이 있는 Linux 시험 장비에서 `make compare`를
실행합니다. 임시 로컬 포트와 합성 이미지만 사용하며 시스템 이미지 정책은 그대로
적용됩니다. 태그 없는 매니페스트의 보관 기간과 서명, 참조 아티팩트는 따로 확인하세요.
[시험 코드](tests/compare_skopeo.py) · [실측 자료](tests/skopeo.json).

## 실제 레지스트리 두 대로 체험하기

```sh
make lint test
make integration
```

첫 명령은 로컬 HTTP 서버로 동작합니다. 두 번째 명령은 고정된 Distribution
이미지로 임시 레지스트리를 두 개 띄웁니다. Podman은 `RUNTIME=podman make integration`으로
선택합니다. amd64와 arm64가 레이어 한 개를 공유하는 이미지를 만들고,
검토 중 태그 변경, 중단된 업로드에서 이어받기, 여섯 객체의 본문과 대상의 기존 태그
보존을 확인합니다. [서로 다른 VM 두 대에서 재현한 결과](tests/two-guest.json)도 있습니다.

## 검토하고 복사하기

```sh
src=https://registry-a.example.org/team/app:stable
dst=https://registry-b.example.org/recovery/app
bin/ociduet plan "$src" "$dst"
```

원본과 대상, 최상위 다이제스트, 누락된 객체, 총용량을 확인합니다.
신뢰하는 배포 기록과 다이제스트를 대조한 뒤 승인값 64자리를
`REVIEWED_PLAN`에 직접 지정합니다.

```sh
bin/ociduet apply "$src" "$dst" --approve "$REVIEWED_PLAN"
bin/ociduet verify "$src" "$dst"
bin/ociduet check "$src" "$dst" --json
```

- `plan --json`은 원본 전체와 대상에 존재하는 객체를 읽고 해시를 계산합니다.
  승인값은 두 주소, 최상위 다이제스트, 구성 요소 목록과 누락된 객체에 연결됩니다.
- `apply`는 같은 조건을 다시 검사하고 원본을 비공개 임시 디렉터리에 저장합니다.
  계획이 달라지면 업로드 전에 중단합니다. 이후 태그가 바뀌어도 이미 검증한 바이트를 전송합니다.
  블롭, 하위 이미지, 인덱스 순으로 게시한 뒤 대상에서 다시 읽습니다.
- 중간에 끊기면 일부 객체가 남을 수 있습니다. 남은 작업을 새로 검토하세요.
  승인값은 누구나 다시 계산할 수 있으므로 쓰기 권한은 별도로 통제하세요.
- `timeout`이나 `systemctl stop`이 보내는 `SIGTERM`, 그리고 `SIGHUP`을 받으면 `apply`와 `export`는
  작업용 사본을 지우고 그 신호로 종료합니다. `SIGKILL`을 받거나 전원이 꺼지면 읽을 수 있는 이미지 데이터가
  남습니다. `apply`는 `TMPDIR`, `export`는 `--out` 옆의 `.ociduet-*` 디렉터리를 사용합니다.
  같은 디렉터리로 내보내는 다음 `export`에서 하루가 지난 것이 있으면 이름을 알려 주고 지우지는 않습니다.
- 결과 주소를 배포 기록에 남깁니다. 재검증할 때는 원본의 `:stable`을 기록한
  `@sha256:…`로 바꿉니다. 이미지 클라이언트에서는 URL 스킴을 제외합니다.
  **대상에서 태그 없는 이미지를 정리하면 사본도 사라질 수 있습니다.**
  보존 정책을 적용하고 정리 주기가 지나도 남는지 시험하세요.

## 인증과 자원 한도

환경을 통해 짧게 유효한 `OCIDUET_A_TOKEN`, `OCIDUET_B_TOKEN`을 주입하거나
`OCIDUET_A_USER`와 `OCIDUET_A_PASSWORD`를 쌍으로 설정합니다. B도 같은 방식입니다.
미설정 시 익명으로 접근합니다. A와 B에 읽기 권한을 부여하고 반영할 때만 B에 쓰기를 허용하세요.
HTTPS와 필요한 경우 `--ca-file`로 지정한 PEM 인증서를 사용합니다.
루프백 IP 외부에서의 평문 HTTP는 격리 시험용 `--allow-http`가 필요하며 인증 정보가 노출될 수 있습니다.
리디렉션과 다른 서버로의 업로드를 거부합니다. 블롭을 직접 제공하고 같은 서버의 업로드 주소를 반환하는
레지스트리를 사용하세요. 인증 토큰 자동 발급 기능은 없습니다.

기본값은 고유 객체 1,024개, 고유 데이터 4 GiB, 전체 명령 300초입니다.
각각 `--max-objects`, `--max-bytes`, `--timeout`으로 지정합니다. 매니페스트는 한 개 4 MiB,
합계 64 MiB, 최상위 아래 8단계까지 지원합니다. 반복 전송량은 별도이며,
반영 시 원본 전체를 저장할 여유 공간이 필요합니다. `check`도 모든 본문을 읽습니다.
`--prometheus`는 저장소 이름 없이 고정 지표를 출력합니다. 종료 코드 0은 검증 성공,
1은 차이 또는 실행 실패, 2는 인자나 설정 오류입니다.

## A에 접속할 수 없을 때 복구하기

평소에 복사본을 검토하고 검증한 뒤 `plan --json`의 `standby_sha256`을 별도로 보관하세요.
최상위 다이제스트의 64자리 해시입니다. 저장소와 릴리스, 서명 검증 결과도 함께 기록합니다.
복구 시 신뢰하는 기록에서 이 값을 가져와 `SAVED_STANDBY_SHA256`에 지정합니다.

```sh
dst=https://registry-b.example.org/recovery/app
bin/ociduet audit "$dst" --expect-sha256 "$SAVED_STANDBY_SHA256" --json
pinned="$dst@sha256:$SAVED_STANDBY_SHA256"
bin/ociduet export "$pinned" --out release.oci.tar --json
```

두 명령 모두 B 읽기 권한만으로 고정한 이미지와 하위 구성 요소를 전부 읽어 검증합니다.
A 주소나 인증 정보는 사용하지 않습니다. 기록 이후 새 릴리스가 있었는지는 판별할 수 없습니다.
`export`는 아래에서 설명하는 증명을 빼고 전체가 OCI 미디어 형식일 때만 [OCI 이미지 레이아웃](https://github.com/opencontainers/image-spec/blob/v1.1.1/image-layout.md)을
태그 없는 tar 파일로 만듭니다. 레이어를 풀거나 실행하지 않습니다. 하드 링크를 지원하는
비공개 디렉터리에 이미지 크기의 두 배와 tar 부가 정보만큼 여유 공간을 확보하세요.
저장된 내용을 다시 검증한 후 권한 `0600`으로 공개하며 기존 경로는 덮어쓰지 않습니다.
tar 자체의 `archive_sha256`은 전송 후 비교할 수 있도록 따로 보관합니다.

아래 Linux 예제는 첫 명령의 결과를 저장한 최상위 해시와 대조한 후 새 디렉터리에
모든 플랫폼을 복원합니다. 배포 전 서명도 별도로 검증하세요.

```sh
skopeo inspect --raw oci-archive:release.oci.tar | sha256sum
skopeo copy --all --preserve-digests oci-archive:release.oci.tar oci:restored:copy
```

Skopeo와 컨테이너 런타임이 있으면 `make offline-reader`로 [복구 실험](tests/offline.py)을
재현할 수 있습니다. Ubuntu의 Skopeo 1.13.3과 Rocky Linux의 Skopeo 1.22.2에서
레지스트리를 제거하고 내보낸 파일을 읽었을 때 두 플랫폼의
설정과 원본 객체 6개가 모두 일치했습니다. Podman 4.9.3에서도 호스트용 이미지를
로컬 태그 없이 불러왔습니다. 애플리케이션은 실행하지 않았습니다.

[Ubuntu에서 실행한 시험](tests/ubuntu/two-guest.json)에서 A를 멈춘 뒤 B에 남은
매니페스트 세 개와 블롭 세 개를 읽었습니다. 합계는 11,829바이트였습니다.
내보낸 tar는 인덱스와 패딩을 포함해 20,480바이트입니다. tar를 다시 열어
여섯 객체를 하나씩 꺼낸 뒤 원본과 바이트 단위로 대조했습니다.

## 복구 범위

SHA-256 [OCI 이미지](https://github.com/opencontainers/image-spec/blob/main/manifest.md)와
일반적인 Docker 스키마 2 이미지를 [Distribution API](https://github.com/opencontainers/distribution-spec/blob/main/spec.md)로
전송합니다. BuildKit이 이미지 인덱스 안에 넣는 빌드 출처와 SBOM 증명은 내용을 해석하지 않고
그대로 복사하고 내보냅니다. 이전 이미지 형식과 BuildKit 0.32부터 기본값인 아티팩트 형식을 모두
지원합니다. 증명 내용은 검증하지 않습니다.
외부 레이어, 내장 데이터, 그 밖에 subject 또는 artifactType이 있는 매니페스트는 거부합니다.
인덱스에 이런 항목이 하나라도 있으면 이미지 전체를 거부합니다.
역방향 참조로만 붙은 증명, 서명, 접근 정책과 다른 태그는 복사하지 않습니다.
배포 서명과 실행 안전성은 별도로 확인하세요.

전환 전에는 기존 쓰기 경로를 차단하고 B에서 고정한 다이제스트를 검증한 뒤 격리 환경에서 시험합니다.
운영자가 확인한 후에만 배포 참조를 바꾸세요. 자동 승격이나 자동 트래픽 전환은 없습니다.

위 실습은 `main` 기준입니다. [오프라인 묶음 v0.1.0-rc.2](https://github.com/fjvbn2003/duet-lab/releases/tag/v0.1.0-rc.2)에는 이전 버전의 `ociduet`이 들어 있습니다. 그 묶음에서는 동봉한 안내를 따르세요.

같은 시리즈의 두 노드 도구: [pgduet](https://github.com/fjvbn2003/pgduet/blob/main/README.ko.md) (PostgreSQL) · [mariaduet](https://github.com/fjvbn2003/mariaduet/blob/main/README.ko.md) (MariaDB) · [valkeyduet](https://github.com/fjvbn2003/valkeyduet/blob/main/README.ko.md) (Valkey) · [clickduet](https://github.com/fjvbn2003/clickduet/blob/main/README.ko.md) (ClickHouse) · [etcdduet](https://github.com/fjvbn2003/etcdduet/blob/main/README.ko.md) (etcd) · [weedduet](https://github.com/fjvbn2003/weedduet/blob/main/README.ko.md) (SeaweedFS) · [sqliteduet](https://github.com/fjvbn2003/sqliteduet/blob/main/README.ko.md) (SQLite) · [couchduet](https://github.com/fjvbn2003/couchduet/blob/main/README.ko.md) (CouchDB) · [natsduet](https://github.com/fjvbn2003/natsduet/blob/main/README.ko.md) (NATS JetStream) · [s3duet](https://github.com/fjvbn2003/s3duet/blob/main/README.ko.md) (S3) · [gitduet](https://github.com/fjvbn2003/gitduet/blob/main/README.ko.md) (Git). [Duet Lab](https://github.com/fjvbn2003/duet-lab/blob/main/README.ko.md)에서 전체 도구를 비교하고 오프라인 묶음을 받을 수 있습니다.

[설치와 롤백](https://github.com/fjvbn2003/duet-lab/blob/main/docs/deployment.ko.md) · [문제 제보와 시험 결과 공유](https://github.com/fjvbn2003/ociduet/issues/new/choose) · [브랜치 정책](BRANCHING.md) · [변경 기록](CHANGELOG.md) · [보안](SECURITY.md)
