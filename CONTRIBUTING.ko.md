# ociduet 기여 안내

[English](CONTRIBUTING.md) · [브랜치와 릴리스](BRANCHING.md) · [비공개 제보](SECURITY.md)

A의 `stable` 태그가 검토 직후 다른 이미지를 가리킵니다.
B에는 이미 레이어 하나가 도착했습니다. 다시 승인할 때 남은 객체는 몇 개일까요?

## 첫 쓰기 전에 멈추는 두 경우

Linux나 macOS에서 Python 3.9 이상으로 [모의 레지스트리 시험](tests/test_registry.py)을 실행합니다.
외부 레지스트리 계정은 필요 없습니다.

```sh
python3 -B -m unittest discover -s tests -p test_registry.py -k test_source_tag_movement -k test_expired_plan
```

한 시험은 A의 태그를 바꾸고, 다른 시험은 B에 객체 하나를 먼저 넣습니다.
두 경우 모두 이전 승인을 다시 쓰면 거절돼야 합니다. B가 받은 쓰기 요청 목록이
비어 있는지 확인하세요.

## 레이어 하나를 먼저 올리면

로컬 Docker가 [지정된 이미지](tests/runtime.py)로 레지스트리 두 개를 띄웁니다.
임시 루프백 포트에서만 HTTP를 사용합니다. 로컬 Podman을 쓰면 `docker` 대신
`podman`을 지정하세요.

```sh
RUNTIME=docker make integration
```

[통합 시험](tests/integration.py)에서 태그가 바뀐 뒤 다시 계획을 세웁니다.
복사할 객체가 6개입니다. 레이어 하나를 먼저 올리고 계획을 갱신하면 5개가 남습니다.
마지막 JSON에서 `reused_previously_uploaded_layer`와 `unchanged_target_tag`가 모두
`true`인지 확인하세요. B에 원래 있던 `stable` 태그는 그대로여야 합니다.

[두 VM에서 확인한 11,829바이트와 20,480바이트](https://fjvbn2003.github.io/duet-lab/cases/ko/ociduet.html#ubuntu)는
각각 이미지 객체의 합계와 내보낸 tar 파일 크기입니다. 각 객체의 내용은 다이제스트로 대조합니다.

## 시작하기

1. [이슈 목록](https://github.com/fjvbn2003/ociduet/issues)에서 같은 작업을 확인하세요.
   사용한 버전, 명령, 예상 결과와 실제 결과를 합성 데이터로 적어 주세요.
2. 포크의 최신 `main`에서 작은 작업 브랜치를 만드세요.
3. 아래 오프라인 검사를 실행하세요. 버그가 있다면 먼저 시험으로 재현한 뒤 고치세요.
4. 시험 데이터로 변경 동작을 확인하고 원본의 `main`으로 PR을 보내세요.
   데이터에 미치는 영향, 테스트 결과, 이전 버전 호환성과 되돌리는 절차를 적어 주세요.
   초안 PR로 일찍 피드백을 받아도 좋습니다.

## 오프라인 검사

```sh
make lint test
```

`tests/test_demo.py`에서 빈 홈 디렉터리로 실습을 실행하고 [한국어](README.ko.md)와 [영어](README.md) 안내의 출력과 대조합니다. 동작이 달라졌다면 `python3 -B tests/demo.py`와 `python3 -B tests/demo.py --lang ko`를 각각 실행하고 결과와 이유를 두 문서에 함께 반영하세요. 실제 주소나 인증 정보는 예제에 넣지 마세요.

## 안전 기준

서비스 노드는 두 개로 유지합니다. 별도 관찰자는 테스트 결과만 수집합니다.
상태 이상을 감지해도 자동으로 쓰기 노드를 승격하거나 교체하거나 지우지 않습니다.
복구 변경에는 거부되는 경우, 성공하는 경우, 중단 후 재시도를 포함하세요.
판단할 수 없을 때에는 양쪽 원본을 보존하세요. 공개 자료에서 식별자, 인증 정보,
내부 주소와 로컬 경로를 제거하세요. 취약점은 [비공개 절차](SECURITY.md)로 알려 주세요.
