# API 계약 v1

기본 경로 `/api/v1`. 시각은 UTC.

## 인증
`Authorization: Bearer <키>`
- 관리 키 `GDL_ADMIN_KEY`: 생성·설정·사건
- 읽기 키 `GDL_READ_KEY`: 조회만
- 키가 설정되지 않았으면 해당 API는 거부한다. 키를 브라우저 번들(`NEXT_PUBLIC_*`)에 넣지 않는다.
- 두 키에는 서로 다른 값을 설정한다. 같은 값이면 해당 키의 관리 요청을 거부한다.

## 관리
| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | /worlds | world 생성(설정·시드) |
| GET | /worlds/{id}/admin | world 상세·설정·시드 조회(관리 키만) |
| PATCH | /worlds/{id}/config | 설정 변경 |
| POST | /worlds/{id}/days | 다음 하루 생성. 본문 `{"expected_day_index": n}` |
| POST | /worlds/{id}/incidents | 사건 등록 |
| GET | /worlds/{id}/incidents | 사건 조회(관리 키만) |
| POST | /worlds/{id}/incidents/{incident_id}/cancel | 향후 주입 취소(관리 키만, 성공 시 204) |

`expected_day_index`가 이미 생성된 날이면 기존 결과를 돌려준다. 다음 생성 가능 일자보다 크면 409를 반환한다.
`PATCH /config`는 `domains` 내부에서도 전송한 토글만 변경한다. 시드는 PostgreSQL의 32비트 부호 있는 정수 범위를 사용한다.
사건의 시작일은 다음 생성 가능 일자 이상이어야 한다. 잘못된 M1~M4 사건 파라미터는 등록 시 422를 반환한다. 기존 사건으로 하루 생성이 중단되어 409가 반환되면 해당 사건의 향후 주입을 취소하고 다시 요청할 수 있다. 취소된 사건과 이미 적용된 기간은 관리 기록에 남는다.

M4의 `count`와 `groups`는 1~100 정수다. `route`는 생성기가 사용하는 합성 API 경로만 지원하며, `duplicate_request`는 그중 POST 경로를 지원한다. `flaky_test.test_case_id`는 M4 테스트 카탈로그의 ID를 사용한다.

## 읽기
| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | /health | 상태(인증 없음) |
| GET | /worlds | 목록 |
| GET | /worlds/{id}/players?after=&limit= | 유저 |
| GET | /worlds/{id}/events?after_seq=0&limit=500 | 증분 조회, seq 오름차순, limit 최대 1000 |
| GET | /worlds/{id}/metrics/daily?from_day=&to_day= | 일별 지표 |
| GET | /worlds/{id}/observations?from_day=&to_day= | GameOps AI 입력 형식 묶음 |

### events 응답
```json
{"world_id":"w1","events":[{"seq":1,"event_id":"w1-0-1","event_type":"session_started","virtual_tick":120,"user_id":"U0001","game_version":"1.0.0","payload":{"session_id":"S1"}}],"next_after_seq":1,"has_more":false}
```
소비자는 `next_after_seq`를 저장해 다음 요청에 쓰고, `event_id`로 중복을 제거한다.

새로 생성하는 날부터 M2의 스테이지 시도·패치·공지·운영 일정 시작·길드 생성·신고·문의·리뷰도 증분 이벤트로 제공한다. M3의 `content_published`에는 해당 `relation_id`와 `passage_id`가 포함되며, 근거가 없는 관계의 `passage_id`와 `document_id`는 null이다.
M4의 새 `api_request` 이벤트는 `trace_id`, `request_id`, `build_id`로 상세 레코드에 연결된다. 빌드·테스트 실행·관측 장애·복구는 각각 `build_released`, `test_run_completed`, `service_incident_opened`, `recovery_action_recorded` 이벤트의 레코드 ID로 조회할 수 있다.

### observations 응답
`schema_version="portfolio-observations-1"`, `source="synthetic"`, `epoch_start_utc`, `until_tick`, `users[{user_id, segment}]`, `events[]`.
- 허용 필드만 내보낸다(추가 필드가 있으면 소비자가 거부한다).
- `session_ended`는 이 묶음에서 제외한다.
- `from_day`가 0이 아니면 `epoch_start_utc`를 그 날로 옮기고 `virtual_tick`을 다시 계산한다.
- 범위가 크면 400으로 거부하고 상한을 문서화한다. (상한: 최대 **31일** 또는 **100,000건 이벤트**)

## 영역별 읽기 (M2~M4)
공통: `after`, `limit` 커서 방식. 시간에 따라 생기는 기록은 `/events`에도 실린다.

| 마일스톤 | 경로 (`/worlds/{id}` 아래) |
|---|---|
| M2 | /items, /characters, /inventories, /gacha-tables, /quests, /stage-attempts, /products, /purchases, /liveops-events, /patches, /notices, /guilds, /tickets, /reviews, /reports |
| M3 | /canon-versions, /lore/documents, /lore/passages, /lore/entities, /lore/relations |
| M4 | /builds, /test-cases, /test-runs, /api-requests, /logs, /traces, /service-incidents, /recovery-actions |

`service-incidents`는 게임 안에서 관측된 장애 접수 기록이다. 주입 설정(`/incidents`, 관리 전용)과 분리하며 원인 정답을 담지 않는다.

seed, config, incident는 읽기 응답에 넣지 않는다.
