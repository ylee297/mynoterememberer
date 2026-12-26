# Note Rememberer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 누구나 GitHub에서 설치해 자기 Mac에서 똑같이 쓸 수 있는, Apple Notes 로컬 추출·인덱싱·계층 요약 + 로컬 LLM 에이전트(CLI, MCP) 오픈소스 앱을 만든다.

**Architecture:** `NoteStore.sqlite` 읽기 전용 복사본 → 앱 SQLite(원문·요약·동기화 상태) → LanceDB(청크·요약 벡터). 에이전트(Ollama)가 4개 도구(semantic_search, filter_notes, get_summary, get_note)를 호출하고, 실패 시 고정 파이프라인으로 폴백한다. launchd가 증분 동기화를 주기 실행한다.

**Tech Stack:** Python 3.12, pytest, Ollama(Python 클라이언트), LanceDB, SQLite(stdlib), launchd.

**Spec:** `docs/superpowers/specs/2026-12-25-note-rememberer-design.md`

## Global Constraints

- 노트 데이터(원문·요약·임베딩)는 사용자 로컬의 데이터 폴더에만 저장하고, 기본 위치는 레포 밖 `~/Library/Application Support/noterem`. 외부 네트워크 호출 금지(Ollama는 `localhost`만). 클라우드 LLM 옵션은 만들지 않는다.
- **배포 요건:** 다른 사람이 클론 후 설치→`noterem doctor`→`noterem init`→`noterem sync`→`noterem chat` 순서로 5분 안에 쓸 수 있어야 한다. 하드코딩된 개인 경로·계정 금지, 모든 경로·모델명은 설정 파일/환경변수로 변경 가능.
- 설치 방식은 `uv`(권장) 또는 `pipx`. conda 필수 금지. 의존성은 `uv.lock`으로 고정. Python 3.11+, macOS 전용(README에 명시).
- 라이선스 MIT(`LICENSE` 파일 포함). 참고한 외부 레포(`apranav22/PersonalAgent`)는 라이선스가 없어 코드를 복사하지 않고 아이디어만 참고한다.
- 레포에는 합성(가짜) 데모 노트만 포함하고 실제 노트 내용은 어디에도 넣지 않는다.
- GitHub에는 코드만. 테스트 픽스처에 실제 노트 내용 금지(가짜 데이터만).
- 한국어·영어 혼합 → 임베딩은 다국어 모델(`bge-m3`), 설정값은 `config.py` 한 곳.
- Apple Notes는 읽기 전용(원본 DB는 복사해서 읽는다).
- 모든 답변에는 근거 노트(제목·날짜)를 표기한다.
- 단위 테스트는 Ollama 없이 돌아야 한다(가짜 클라이언트 주입).

## Review Focus

1. 비밀번호로 잠긴 노트 — 본문을 읽을 수 없으므로 건너뛰고(제목만 기록 또는 제외) 크래시하지 않는다. (Task 4)
2. 본문이 비었거나 첨부파일만 있는 노트 — 임베딩·요약 단계에서 건너뛰고 오류 없이 지나간다. (Task 6, 8)
3. 요약 후 수정·삭제된 노트 — 해당 노트의 요약과 상위(월·분기·연) 요약이 무효화되어 다음 동기화에서 재생성된다. (Task 7, 8)
4. Ollama가 꺼져 있음 — 명확한 한국어 오류 메시지로 종료하고 부분 상태를 망가뜨리지 않는다. (Task 3)
5. 월 경계 시간대 — 한국 시간(KST) 기준 1월 1일 00:30에 쓴 노트가 UTC 때문에 전년 12월로 묶이지 않는다. (Task 8)

---

## File Structure

```
pyproject.toml, .gitignore, README.md
src/noterem/
  config.py          경로·모델명·상수 (설정 파일 + 환경변수)
  db.py              앱 SQLite (notes, summaries, sync_state)
  ollama_client.py   embed / chat, OllamaDown 예외
  extract/notestore.py  NoteStore.sqlite → RawNote
  extract/jxa.py     AppleScript/JXA 폴백
  index.py           청킹 + LanceDB 저장/검색
  sync.py            증분 파이프라인
  summarize.py       계층 요약
  tools.py           에이전트 도구 4종
  agent.py           도구 호출 루프 + 폴백
  cli.py             sync / search / chat
tests/ (모듈별 test_*.py, conftest.py의 FakeOllama)
  doctor.py          환경 점검 (macOS·권한·Ollama·모델)
  schedule.py        launchd 설치/제거 (현재 파이썬 경로로 plist 생성)
  mcp_server.py      MCP 서버 (Claude Desktop/Code 연결)
  demo.py            합성 데모 노트
scripts/bench_models.py, .github/workflows/ci.yml, LICENSE
```

---

### Task 1: 배포 가능한 프로젝트 골격과 데이터 유출 방지 가드

**Files:**
- Create: `pyproject.toml`(Python≥3.11, `[project.scripts] noterem`), `uv.lock`, `.gitignore`, `LICENSE`(MIT), `README.md`(뼈대), `.github/workflows/ci.yml`(macos-latest에서 `uv sync && pytest`), `src/noterem/__init__.py`, `src/noterem/config.py`, `tests/test_repo_guard.py`, `tests/test_config.py`

**Interfaces:**
- Produces: `config.load()->Config`(우선순위: 환경변수 `NOTEREM_*` > `~/.config/noterem/config.toml` > 기본값). `Config` 필드: `data_dir:Path`(기본 `~/Library/Application Support/noterem`), `embed_model="bge-m3"`, `chat_model:str`(기본 `"qwen3:8b"`, Task 10에서 확정), `tz:str`(기본: 시스템 시간대, 예 `"Asia/Seoul"`), `ollama_host="http://localhost:11434"`.

- [ ] **Step 1: 실패 테스트** — `test_config.py`: 환경변수가 파일 설정을 덮어씀; 기본 `data_dir`이 레포 디렉터리 밖; `test_repo_guard.py::test_repo_has_no_personal_paths` — 소스·문서에 `/Users/`로 시작하는 문자열이 없음(설계 문서 제외).
- [ ] **Step 2–4:** 구현, `.gitignore`에 `.venv/`, `data/`, `*.sqlite`, `*.lance/` 추가, `uv sync`로 lock 생성, `pytest` 통과 확인.
- [ ] **Step 5:** `git init` 후 커밋 `chore: scaffold distributable project`.

### Task 2: 앱 DB 계층

**Files:** Create `src/noterem/db.py`, `tests/test_db.py`

**Interfaces:**
- Produces: `@dataclass Note(id:str,title:str,folder:str,created:datetime,modified:datetime,body:str,content_hash:str,deleted:bool=False)`; `connect(path:Path)->sqlite3.Connection`(스키마 자동 생성); `upsert_note(conn,note)->Literal["new","changed","same"]`; `mark_deleted_except(conn, live_ids:set[str])->list[str]`(삭제 처리된 id); `get_note(conn,id)->Note|None`; `list_notes(conn,start:datetime|None,end:datetime|None,folder:str|None)->list[Note]`(삭제 제외).
- 테이블: `notes`, `summaries(id,level,period,text,source_note_ids,updated,stale)`, `sync_state(key,value)`.

- [ ] **Step 1: 실패 테스트** — `upsert_note` 첫 호출 `"new"`, 동일 해시 `"same"`, 본문 변경 `"changed"`; `mark_deleted_except`가 빠진 id만 반환; `list_notes` 기간·폴더 필터와 삭제 제외.
- [ ] **Step 2:** 실행해 실패 확인. **Step 3:** 구현(시간은 UTC ISO 문자열로 저장, 해시는 `sha256(title+body)`). **Step 4:** 통과 확인. **Step 5:** 커밋.

### Task 3: Ollama 클라이언트와 가짜 클라이언트

**Files:** Create `src/noterem/ollama_client.py`, `tests/conftest.py`, `tests/test_ollama_client.py`

**Interfaces:**
- Produces: `class OllamaDown(Exception)`; `class OllamaClient: embed(texts:list[str])->list[list[float]]`, `chat(messages:list[dict], tools:list[dict]|None=None)->dict`(Ollama 응답 message dict); `conftest.FakeOllama`(같은 메서드, 결정적 해시 기반 8차원 임베딩, `chat`은 큐에 넣은 응답을 순서대로 반환), pytest 픽스처 `fake_ollama`.

- [ ] **Step 1: 실패 테스트** — 연결 거부 시 `OllamaClient.embed(["a"])`가 `OllamaDown`을 던지고 메시지에 `"ollama serve"`가 포함됨; `FakeOllama.embed`는 같은 문자열에 같은 벡터.
- [ ] **Step 2–4:** 구현(`ollama.Client(host="http://localhost:11434")`, 연결 예외를 `OllamaDown`으로 감싼다) 후 통과 확인.
- [ ] **Step 5:** `ollama pull bge-m3`가 되어 있는지 확인하는 수동 스모크 명령을 README에 기록. 커밋.

### Task 4: NoteStore 추출기

**Files:** Create `src/noterem/extract/notestore.py`, `tests/test_notestore.py`, `tests/fixtures/make_fake_notestore.py`

**Interfaces:**
- Consumes: `db.Note`.
- Produces: `read_notes(db_path:Path)->Iterator[Note]`(원본을 임시 폴더에 복사 후 읽기 전용으로 열고, 비밀번호 잠금 노트와 휴지통 노트는 제외); `parse_note_text(zdata:bytes)->str`(gzip 해제 후 protobuf에서 `document(2) → note(3) → note_text(2)` 문자열 추출, 최소 varint 리더 직접 구현).
- 날짜는 Core Data 에폭(2001-01-01) → `+978307200`초.

- [ ] **Step 1: 실패 테스트** — 픽스처 스크립트가 만든 가짜 DB(`ZICCLOUDSYNCINGOBJECT`, `ZICNOTEDATA`)에서 `read_notes`가 제목·폴더·KST 변환 전 UTC 날짜·본문(한국어·이모지 포함)을 정확히 돌려줌; 잠긴 노트(`ZISPASSWORDPROTECTED=1`)는 결과에 없음; 손상된 `ZDATA` 한 건이 있어도 나머지는 반환(해당 건은 경고 로그).
- [ ] **Step 2–4:** 구현·통과.
- [ ] **Step 5 (수동 검증):** 실제 `~/Library/Group Containers/group.com.apple.notes/NoteStore.sqlite`로 `read_notes` 실행해 건수를 Notes 앱의 노트 수와 대조. 컬럼명이 macOS 버전과 다르면 쿼리를 고치고 픽스처도 맞춘다. Full Disk Access가 필요하면 README에 기록. 커밋.

### Task 5: JXA 폴백 추출기

**Files:** Create `src/noterem/extract/jxa.py`, `tests/test_jxa.py`

**Interfaces:** Produces `read_notes_jxa(run=subprocess.run)->Iterator[Note]` — `osascript -l JavaScript`로 JSON 출력, 파싱해 `Note` 생성(HTML 본문은 태그 제거). `extract.read_all()`은 Task 7에서 notestore 실패 시 이것으로 대체.

- [ ] **Step 1: 실패 테스트** — 가짜 `run`이 JSON 문자열을 반환하면 `read_notes_jxa`가 HTML 태그가 제거된 본문의 `Note`를 만든다.
- [ ] **Step 2–4:** 구현·통과. **Step 5:** 커밋.

### Task 6: 청킹·벡터 인덱스·의미 검색

**Files:** Create `src/noterem/index.py`, `tests/test_index.py`

**Interfaces:**
- Consumes: `OllamaClient`/`FakeOllama`, `db.Note`.
- Produces: `chunk_note(note:Note, max_chars:int=1200)->list[str]`(짧은 노트는 1청크, 빈 본문은 `[]`, 문단 단위로 분할·1200자 초과 문단은 문장 단위); `class VectorIndex(path:Path, client)`: `upsert_note_chunks(note)`, `upsert_summary(summary_id:str,text:str,level:str,period:str,note_ids:list[str])`, `delete_notes(ids:list[str])`, `search(query:str,k:int=8,kind:str|None=None,  # 내부적으로 BM25(키워드)와 벡터 결과를 RRF(k=60)로 합친다(고유명사·날짜 같은 정확 일치 보강)
  start:datetime|None=None,end:datetime|None=None,folder:str|None=None)->list[Hit]`; `Hit(kind,text,note_ids,level,period,score)`.

- [ ] **Step 1: 실패 테스트** — `chunk_note`: 빈/공백 본문 `[]`, 3000자 본문은 모든 청크 ≤1200자이고 이어붙이면 원문 내용 보존; `search`: 같은 노트를 두 번 upsert해도 중복 없음, 날짜 필터가 범위 밖 노트를 제외, `delete_notes` 후 검색에서 사라짐; 하이브리드: 의미는 약하지만 고유명사가 정확히 일치하는 노트가 벡터 단독 검색에서는 순위 밖이어도 하이브리드 상위 3위에 포함.
- [ ] **Step 2–4:** LanceDB 테이블 1개(`kind` 컬럼으로 chunk/summary 구분). 통과 확인. **Step 5:** 커밋.

### Task 7: 증분 동기화 파이프라인

**Files:** Create `src/noterem/sync.py`, `tests/test_sync.py`

**Interfaces:**
- Consumes: `read_notes`/`read_notes_jxa`, `db.*`, `VectorIndex`.
- Produces: `sync(conn, index, read=read_all)->SyncReport(new:int, changed:int, deleted:int, skipped:int)`; `read_all()`은 notestore 실패(권한·스키마) 시 JXA로 폴백하고 사용한 경로를 로그. 변경·삭제된 노트의 `summaries`를 `stale=1`로 표시(상위 기간 요약 포함: Task 8의 `period_of`를 사용).

- [ ] **Step 1: 실패 테스트** — (a) 첫 sync는 전부 new, 두 번째는 전부 same이고 `index`/`embed` 호출 0회; (b) 본문 수정 시 해당 노트만 재인덱싱되고 그 노트·소속 월 요약이 stale; (c) 노트 삭제 시 벡터에서 제거되고 `deleted=1`; (d) 읽기 중간에 `OllamaDown`이 나면 이미 처리된 노트는 DB에 남고 예외가 다시 던져져 재실행 시 이어서 처리.
- [ ] **Step 2–4:** 구현·통과. **Step 5:** 커밋.

### Task 8: 계층 요약

**Files:** Create `src/noterem/summarize.py`, `tests/test_summarize.py`

**Interfaces:**
- Produces: `period_of(dt:datetime, level:str)->str`(KST 기준 `"2024-03"`, `"2024-Q1"`, `"2024"`); `summarize_pending(conn, index, client)->SummaryReport`: stale/없는 요약만 생성 — 노트별 → 월 → 분기 → 연 순으로, 상위 요약은 하위 요약 텍스트를 입력으로 삼음; 모든 요약은 `source_note_ids`를 저장하고 `index.upsert_summary`로 벡터화; 본문이 빈 노트는 건너뜀; 진행은 요약 1건마다 커밋(중단·재개 가능); `cluster_topics(conn, index, client, k:int=12)`는 노트 요약 임베딩을 k-means로 묶어 `level="topic"` 요약 생성(수동 명령으로만 실행).
- 요약 프롬프트는 `summarize.py` 상단 상수로 두고 "원문에 없는 내용을 추가하지 말 것"을 포함한다.

- [ ] **Step 1: 실패 테스트** — `period_of(datetime(2023,12,31,15,30,tzinfo=UTC),"month")=="2024-01"`(KST 변환); 가짜 chat으로 노트 3개(2개월) 요약 시 note 3건·month 2건·quarter/year 요약이 생기고 `source_note_ids`가 하위 노트 id를 모두 포함; 빈 본문 노트는 요약 0건; 한 노트 수정 후 `summarize_pending`은 그 노트·소속 월·분기·연만 재생성(chat 호출 횟수로 단언); 중간 예외 후 재실행 시 이미 만든 요약은 다시 만들지 않음.
- [ ] **Step 2–4:** 구현·통과. **Step 5:** 커밋.

### Task 9: 에이전트 도구 4종

**Files:** Create `src/noterem/tools.py`, `tests/test_tools.py`

**Interfaces:**
- Consumes: `VectorIndex.search`, `db.get_note/list_notes`.
- Produces: `class Toolbox(conn, index)` with `semantic_search(query:str,k:int=8,start:str|None=None,end:str|None=None,kind:str|None=None)->list[dict]`, `filter_notes(start:str|None,end:str|None,folder:str|None,limit:int=50)->list[dict]`(id·title·created·folder만), `get_summary(level:str,period:str)->dict|None`, `get_note(note_id:str)->dict|None`; `Toolbox.schemas()->list[dict]`(Ollama 도구 스키마), `Toolbox.call(name:str,args:dict)->str`(JSON 문자열, 알 수 없는 도구·잘못된 인자는 오류 JSON을 반환하고 예외를 던지지 않음). 날짜 인자는 `YYYY-MM-DD` 문자열.

- [ ] **Step 1: 실패 테스트** — 각 도구가 시드 데이터에 대해 기대 필드를 반환; `call("nope",{})`와 `call("get_note",{})`가 `{"error":...}`를 반환; 결과 크기 제한(`filter_notes`가 `limit` 초과 안 함).
- [ ] **Step 2–4:** 구현·통과. **Step 5:** 커밋.

### Task 10: 에이전트 루프, 폴백, 모델 선정

**Files:** Create `src/noterem/agent.py`, `scripts/bench_models.py`, `tests/test_agent.py`

**Interfaces:**
- Consumes: `Toolbox`, `OllamaClient.chat`.
- Produces: `answer(question:str, toolbox, client, max_steps:int=6)->Answer`; `Answer(text:str, sources:list[SourceRef])`, `SourceRef(note_id,title,created)`. 루프: chat → tool_calls 실행 → 결과를 messages에 추가 → 도구 호출이 없으면 종료. 잘못된 도구 호출 JSON이 2회 연속이거나 `max_steps` 초과 시 `fallback_answer()`(상위 요약 `semantic_search(kind="summary")` + 원문 검색 결과를 한 번에 프롬프트에 넣어 답변)로 전환. 시스템 프롬프트: 한국어로 답하고, 근거 없는 내용은 모른다고 말하며, 요약 층을 먼저 보고 필요할 때만 원문을 열 것. `sources`는 도구 결과에 등장한 노트에서 자동 수집(모델 출력에 의존하지 않음).

- [ ] **Step 1: 실패 테스트** — FakeOllama에 `[tool_call(get_summary), 최종 텍스트]`를 큐잉하면 도구가 실행되고 `Answer.sources`에 해당 요약의 원본 노트가 들어감; 모델이 깨진 tool_call을 2회 반환하면 폴백 경로로 답함(`chat` 호출 로그로 단언); `max_steps` 초과 시 폴백.
- [ ] **Step 2–4:** 구현·통과.
- [ ] **Step 5 (모델 선정):** `scripts/bench_models.py`가 후보 모델(Ollama에 설치된 것 중 `qwen3:8b`, `gemma3:12b` 등)에 대해 가짜 노트 시드로 질문 5개를 돌려 "올바른 도구를 골랐는가·한국어로 답했는가"를 표로 출력. 결과로 `config.CHAT_MODEL` 기본값을 확정하고 README에 기록. 커밋.

### Task 11: CLI

**Files:** Create `src/noterem/cli.py`, `tests/test_cli.py`; Modify `pyproject.toml`(`[project.scripts] noterem = "noterem.cli:main"`)

**Interfaces:** `noterem sync`(추출→인덱싱→요약 증분), `noterem search "<질문>"`(의미 검색 결과만, Task 6 마일스톤), `noterem chat`(대화 루프, 답변 아래 `근거:` 목록 출력), `noterem topics`(Task 8 `cluster_topics`). `OllamaDown`은 한국어 메시지 후 종료코드 2.

- [ ] **Step 1: 실패 테스트** — `main(["search","x"])`가 시드 인덱스에서 결과를 출력; Ollama 다운 시 종료코드 2와 안내 메시지; `chat`에서 답변 뒤 `근거:` 줄 출력.
- [ ] **Step 2–4:** 구현·통과. **Step 5 (수동):** 실제 노트로 `noterem sync` 후 "2023년에 내가 가장 자주 고민한 주제는?"을 실행해 요약과 근거가 나오는지 확인. 커밋.

### Task 12: 자동 동기화 설치 (`noterem schedule`)

**Files:** Create `src/noterem/schedule.py`, `tests/test_schedule.py`; Modify `src/noterem/cli.py`

**Interfaces:** `render_plist(python:str, interval_sec:int, log_dir:Path)->str`(현재 실행 중인 `sys.executable`을 쓰므로 어떤 설치 방식에서도 동작); `install(interval_sec:int=3600)`, `uninstall()`, `status()->str`; CLI `noterem schedule install|uninstall|status`. 로그는 `data_dir/logs/`.

- [ ] **Step 1: 실패 테스트** — 렌더 결과가 `plutil -lint` 통과; 경로에 사용자 홈 하드코딩 없음(인자로 받은 값만 사용); `install`을 가짜 `launchctl` 실행기로 호출해 `bootstrap` 인자가 올바름.
- [ ] **Step 2–4:** 구현·통과. **Step 5 (수동):** 설치 후 노트를 하나 쓰고 1주기 뒤 `noterem search`로 잡히는지, 네트워크를 끊어도 동작하는지 확인. 커밋.

### Task 13: `noterem doctor` / `noterem init`

**Files:** Create `src/noterem/doctor.py`, `tests/test_doctor.py`; Modify `src/noterem/cli.py`

**Interfaces:** `run_checks(env)->list[Check]`, `Check(name:str, ok:bool, fix:str)`. 점검: macOS 여부, Python 버전, Notes DB 읽기 가능(Full Disk Access 안내와 시스템 설정 경로 포함), Ollama 설치·실행, 임베딩/생성 모델 설치 여부. `noterem doctor`는 항목별 ✓/✗와 해결 명령(`brew install ollama`, `ollama serve`, `ollama pull ...`)을 출력, 하나라도 실패하면 종료코드 1. `noterem init`은 설정 파일을 만들고 누락된 모델 `pull`을 사용자 확인 후 실행.

- [ ] **Step 1: 실패 테스트** — 가짜 환경(Ollama 없음·모델 없음)에서 해당 `Check.ok=False`이고 `fix`에 정확한 명령이 들어 있음; 모든 조건 충족 시 종료코드 0; 비 macOS에서는 첫 항목 실패.
- [ ] **Step 2–4:** 구현·통과. **Step 5:** 커밋.

### Task 14: MCP 서버

**Files:** Create `src/noterem/mcp_server.py`, `tests/test_mcp_server.py`; Modify `pyproject.toml`(`mcp` 의존성), `src/noterem/cli.py`

**Interfaces:** `noterem mcp`는 stdio MCP 서버를 실행하고 `Toolbox`의 4개 도구(semantic_search, filter_notes, get_summary, get_note)를 그대로 노출. 반환은 `Toolbox.call` JSON 문자열. 노트 데이터는 클라이언트(Claude Desktop 등)로 전달되므로 README에 "연결한 클라이언트가 어떤 LLM을 쓰는지에 따라 노트 내용이 그 LLM으로 전송될 수 있다"는 경고를 명시.

- [ ] **Step 1: 실패 테스트** — 서버가 4개 도구를 등록하고, 시드 데이터로 `get_summary` 호출이 기대 JSON 반환.
- [ ] **Step 2–4:** 구현·통과. **Step 5:** README에 Claude Desktop/Code 연결 설정 예시(경로는 `which noterem` 결과로 안내). 커밋.

### Task 15: 데모 모드와 배포 문서

**Files:** Create `src/noterem/demo.py`, `tests/test_demo.py`; Modify `README.md`, `src/noterem/cli.py`

**Interfaces:** `noterem demo`는 합성 노트 30건(여러 해·월, 한국어/영어)을 임시 데이터 폴더에 넣고 동기화·요약·채팅이 되게 한다. 실제 노트를 건드리지 않고 설치 직후 동작을 확인하는 용도.

- [ ] **Step 1: 실패 테스트** — 데모 실행 후 월 요약이 2개 이상이고, 실제 `data_dir`은 변경되지 않음.
- [ ] **Step 2–4:** 구현·통과.
- [ ] **Step 5:** README 완성 — 한국어·영어 병기: 무엇을 하는지, 프라이버시 보장과 한계(MCP 경고 포함), 요구사항(macOS, Ollama, 디스크 용량·초기 요약 소요 시간), 설치(`uv tool install .` 또는 `pipx`), 빠른 시작 5단계, 설정 항목, 문제 해결(Full Disk Access), 삭제 방법(`schedule uninstall` + 데이터 폴더). 깨끗한 계정/새 venv에서 README 순서대로 따라 해 보는 수동 검증. 커밋.

---

## Self-Review 결과

- **스펙 커버리지:** 추출(T4,5)·증분(T7)·청킹/벡터(T6)·계층 요약(T8)·도구/에이전트/폴백(T9,10)·자동화(T12)·로컬 전용·코드만 GitHub(T1). 완료 기준 3개는 T11 Step 5와 T12 Step 5의 수동 검증으로 확인한다.
- **타입 일관성:** `Note`, `VectorIndex.search`, `Hit`, `Toolbox`, `Answer`, `period_of` 이름이 정의 태스크와 사용 태스크에서 일치.
- **스펙 대비 변경점:** 2026-12-26 배포용으로 범위 확대 — 설정 파일, `doctor`/`init`, `schedule`, MCP, 데모, MIT 라이선스, CI, 하이브리드 검색(BM25+벡터 RRF) 추가. 스펙 문서에도 반영했다.
