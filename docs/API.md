# API 계약 v1

기본 경로 `/api/v1`. 시각은 UTC.

## 인증
`Authorization: Bearer <키>`
- 관리 키 `GDL_ADMIN_KEY`: 생성·설정·사건
- 읽기 키 `GDL_READ_KEY`: 조회만
- 키가 설정되지 않았으면 해당 API는 거부한다. 키를 브라우저 번들(`NEXT_PUBLIC_*`)에 넣지 않는다.

## 관리
| 메서드 | 경로 | 설명 |
|---|---|---|
| POST | /worlds | world 생성(설정·시드) |
| PATCH | /worlds/{id}/config | 설정 변경 |
| POST | /worlds/{id}/days | 다음 하루 생성. 본문 `{"expected_day_index": n}` |
| POST | /worlds/{id}/incidents | 사건 등록 |
| GET | /worlds/{id}/incidents | 사건 조회(관리 키만) |

`expected_day_index`가 이미 생성된 날이면 기존 결과를 돌려주고, 앞선 번호면 409.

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

### observations 응답
`schema_version="portfolio-observations-1"`, `source="synthetic"`, `epoch_start_utc`, `until_tick`, `users[{user_id, segment}]`, `events[]`.
- 허용 필드만 내보낸다(추가 필드가 있으면 소비자가 거부한다).
- `session_ended`는 이 묶음에서 제외한다.
- `from_day`가 0이 아니면 `epoch_start_utc`를 그 날로 옮기고 `virtual_tick`을 다시 계산한다.
- 범위가 크면 400으로 거부하고 상한을 문서화한다.

seed, config, incident는 읽기 응답에 넣지 않는다.
