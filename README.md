# noterem

**내 Apple Notes를 전부 내 Mac 안에서 읽고, 요약하고, 물어볼 수 있게 해주는 로컬 기억 에이전트.**
**A local-only memory agent for your Apple Notes — everything stays on your Mac.**

몇 년에 걸쳐 쓴 일기·메모를 월/분기/연 단위로 요약해 두고, "2023년에 내가 가장 자주 고민한 주제는?" 같은
질문에 요약과 근거 노트를 함께 답합니다. / It builds month/quarter/year summaries of years of notes and answers
questions like "what did I keep worrying about in 2023?" with the source notes listed.

## 프라이버시 / Privacy
- 임베딩·요약·답변 모두 로컬 [Ollama](https://ollama.com) 모델로 처리합니다. 클라우드 LLM 옵션은 없습니다.
  All embedding, summarizing and answering run on local Ollama models. There is no cloud option.
- 노트 데이터(원문·요약·벡터)는 기본적으로 `~/Library/Application Support/noterem`에만 저장되며, 이 저장소에는 코드만 있습니다.
- ⚠️ `noterem mcp`로 Claude Desktop 등 **외부 AI 앱에 연결하면**, 그 앱이 도구 결과(노트 내용)를 해당 AI로 보낼 수 있습니다.
  If you connect the MCP server to a cloud AI client, tool results (your note text) go to that provider.
- 비밀번호로 잠긴 노트와 휴지통 노트는 읽지 않습니다. / Locked and trashed notes are skipped.

## 요구사항 / Requirements

| | Minimum | Recommended | Notes |
|---|---|---|---|
| **OS** | macOS (Apple Notes required) | macOS 26 (tested) | Linux/Windows are not supported |
| **Chip** | Apple Silicon (M1+) | M-series Pro/Max | Models run on the GPU via Metal. Intel Macs are untested and would be very slow |
| **RAM** | 16 GB with the default model | 24 GB+ | `qwen3:8b` at a 16K context uses about 7.4 GB, `bge-m3` about 0.7 GB. On 8 GB machines use a smaller model, e.g. `NOTEREM_CHAT_MODEL=qwen3:4b` |
| **Disk** | ~8 GB free | 15 GB+ | Models: `qwen3:8b` 5.2 GB + `bge-m3` 1.2 GB. Data: roughly 0.3 MB per note (≈150 MB for 469 notes) |
| **Software** | [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com) | | Python 3.11+ is installed by uv for you (3.13 recommended) |
| **Permission** | Full Disk Access for your terminal app | | Without it noterem falls back to AppleScript, which is slower and opens Notes.app |
| **Notes** | Notes stored locally or synced via iCloud | | iCloud notes must be downloaded to this Mac (open Notes.app once) |

**How long does the first `sync` take?** Reading and indexing 469 notes took a few minutes. Writing summaries is the slow
part: with `qwen3:8b` on an Apple M5 with 24 GB it took roughly 20 seconds per note (about 2.5+ hours for 469 notes,
plus the month/quarter/year summaries). Later syncs only process new or changed notes. You can interrupt (Ctrl+C) and
re-run at any time; finished work is kept. Tip: `caffeinate -i uv run noterem sync` keeps the Mac awake.

## 빠른 시작 / Quick start
```bash
git clone https://github.com/ylee297/mynoterememberer && cd mynoterememberer
uv tool install . --python 3.13      # 또는: pipx install .  (자세한 설명은 아래 "실행 방법")
ollama serve &                        # Ollama 앱을 켜도 됩니다
noterem doctor                        # 환경 점검 + 해결 방법 안내
noterem init                          # 설정 파일 생성, 부족한 모델 pull
noterem demo                          # 가짜 노트로 먼저 체험 (실제 노트는 건드리지 않음)
noterem sync                          # 내 노트 가져오기 + 요약 (처음엔 오래 걸려요)
noterem chat                          # 질문하기
```
`noterem doctor`가 Full Disk Access를 요구하면: 시스템 설정 → 개인정보 보호 및 보안 → 전체 디스크 접근 권한에
사용 중인 터미널을 추가하고 터미널을 재시작하세요. 권한이 없으면 자동으로 Notes.app(AppleScript) 방식으로 대체되지만 더 느립니다.

## 실행 방법 / How to run

noterem is a command-line tool plus a background Ollama server. You need two things running: **Ollama** (the models)
and **noterem** (your commands).

### 1. One-time setup
```bash
# 1) Install the prerequisites
brew install uv            # or: curl -LsSf https://astral.sh/uv/install.sh | sh
brew install ollama        # or download the Ollama app from https://ollama.com

# 2) Get the code and install dependencies
git clone https://github.com/ylee297/mynoterememberer && cd mynoterememberer
uv sync --python 3.13      # creates .venv; installs Python 3.13 if you don't have 3.11+

# 3) Start Ollama (leave it running in its own terminal tab, or just open the Ollama app)
ollama serve

# 4) Check the environment, create the config, download the models (~6.5 GB)
uv run noterem doctor
uv run noterem init
```
Grant **Full Disk Access** to the app you run commands in (Terminal, iTerm or VS Code):
System Settings → Privacy & Security → Full Disk Access → **+** → select the app → quit it with ⌘Q and reopen.

### 2. First run
```bash
uv run noterem demo     # optional: try it on 30 fake notes first (your real notes are not touched)
uv run noterem sync     # import your notes and build the summaries (slow the first time)
uv run noterem chat     # ask questions
```

### 3. Every day
```bash
uv run noterem sync     # picks up only new/edited/deleted notes (usually seconds to minutes)
uv run noterem chat
```
Or let it run by itself every hour: `uv run noterem schedule install` (check with `status`, remove with `uninstall`).
Ollama must be running for any command that uses a model.

### 4. Run it as a plain `noterem` command (optional)
`uv tool install . --python 3.13` puts `noterem` on your PATH, so you can drop the `uv run` prefix from anywhere.
After pulling new code, run `uv tool install . --python 3.13 --reinstall`.

### 5. Use it from Claude Desktop / Claude Code (optional, read the privacy warning above)
```bash
claude mcp add noterem -- "$(which noterem)" mcp
```

## 동작 원리 / How it works

```
 Apple Notes
     │  ① 추출 Extract  (NoteStore.sqlite 읽기 전용 복사본 → 실패 시 Notes.app/JXA)
     ▼
 notes (SQLite) ── 원문·날짜·폴더·해시. 해시가 바뀐 노트만 다음 단계로
     │  ② 청킹 + 임베딩 Chunk & Embed  (bge-m3)
     ▼
 벡터 DB (LanceDB) ◄───────────────────────────────┐
     │                                              │ ④ 요약도 벡터로 저장
     │  ③ 계층 요약 Summarize  (qwen3:8b 등 생성 모델) │
     │     노트별 → 월 → 분기 → 연 (+ 주제별)          │
     └──────────────────────────────────────────────┘
                         │
                         ▼
 ⑤ 질문 Ask  `noterem chat`
     에이전트(생성 모델)가 도구를 골라 호출
       · get_summary      기간 요약 (연/분기/월)
       · semantic_search  의미 + 키워드(BM25) 하이브리드 검색
       · filter_notes     기간·폴더로 목록 조회
       · get_note         원문 열람
     → 요약을 먼저 보고, 필요할 때만 원문 확인 → 답변 + 근거 노트 표시
     (도구 호출이 불안정하면 "요약 검색 + 원문 검색 → 답변" 고정 경로로 자동 전환)
```

**단계별 설명**

1. **추출**: `NoteStore.sqlite`를 임시 폴더에 복사해 읽기 전용으로 열어요(원본은 건드리지 않아요). 본문은 gzip된 protobuf라
   직접 풀어요. 잠긴 노트·휴지통 노트는 건너뛰고, 권한이 없으면 Notes.app(AppleScript)으로 대체해요.
2. **저장과 증분 처리**: 노트마다 `sha256(제목+본문)`을 저장해서, 바뀐 노트만 다시 처리해요. 삭제된 노트는 벡터에서도 지워요.
   읽기 결과가 0건인데 기존 노트가 있으면 전체 삭제를 막기 위해 중단해요.
3. **임베딩**: 긴 노트는 문단 단위(최대 1200자)로 나눠 숫자 벡터로 바꿔요. 날짜·폴더 정보를 함께 저장해요.
4. **계층 요약**: 노트별 요약 → 월 → 분기 → 연 순서로 만들고, 상위 요약은 하위 요약을 재료로 써요.
   모든 요약에 근거 노트 id가 붙어요. 노트가 바뀌면 그 노트와 소속 기간의 요약만 다시 만들어요(`stale` 표시).
   요약마다 바로 저장하므로 중간에 끊어도 이어서 해요. 기간 경계는 설정한 시간대(`tz`) 기준이에요.
5. **질문**: 몇 년치를 묻는 질문에는 원문 조각 몇 개로는 부족해서, 미리 만든 요약을 먼저 보게 해요.
   답변에는 항상 근거 노트(제목·날짜)가 붙어요.

**두 가지 모델의 역할**

| 모델 | 기본값 | 하는 일 |
|---|---|---|
| 임베딩 | `bge-m3` | 글을 의미 벡터로 변환 → 검색 |
| 생성 | `qwen3:8b` | 요약 작성, 질문 답변, 도구 선택 |

**데이터 위치**: `~/Library/Application Support/noterem/` 의 `noterem.db`(원문·요약·동기화 상태)와 `vectors/`(벡터 DB).
이 저장소에는 코드만 있어요.

**시간이 오래 걸리는 곳**: 첫 `sync`의 노트별 요약이에요(생성 모델이 노트마다 한 번씩 실행). 이후에는 바뀐 노트만 처리해서 금방 끝나요.

## 프로젝트 구조 / Project structure

```
noterem/
├── pyproject.toml, uv.lock       dependencies pinned with uv; defines the `noterem` command
├── README.md, LICENSE (MIT)
├── .github/workflows/ci.yml      runs the tests on macOS
├── scripts/bench_models.py       compare local chat models on tool selection
├── src/noterem/
│   ├── cli.py, __main__.py       the `noterem` commands (sync, chat, search, doctor, ...)
│   ├── config.py                 settings: env vars > ~/.config/noterem/config.toml > defaults
│   ├── summarize.py              hierarchical summaries: note → month → quarter → year (+ topics)
│   ├── ingest/                   getting notes in
│   │   ├── notestore.py          reads Apple Notes' NoteStore.sqlite (fast, needs Full Disk Access)
│   │   ├── jxa.py                fallback: reads through Notes.app with AppleScript (slow)
│   │   └── sync.py               incremental pipeline: read → store → index, mark stale summaries
│   ├── store/                    storing and searching
│   │   ├── db.py                 app SQLite: notes, summaries, sync state
│   │   ├── index.py              chunking, LanceDB vector store, hybrid search (vector + BM25)
│   │   └── ollama_client.py      talks to the local Ollama server
│   ├── agent/                    answering questions
│   │   ├── tools.py              the 4 agent tools: semantic_search, filter_notes, get_summary, get_note
│   │   └── agent.py              tool-calling loop, current-date prompt, fixed-pipeline fallback
│   ├── interfaces/
│   │   └── mcp_server.py         MCP server exposing the same 4 tools
│   └── ops/                      setup and operations
│       ├── doctor.py             environment checks with copy-paste fixes
│       ├── schedule.py           launchd job for automatic sync
│       └── demo.py               30 synthetic notes for `noterem demo`
└── tests/                        pytest suite; runs without Ollama (uses a fake client)
```

Your data lives **outside** the repository, in `~/Library/Application Support/noterem/`:

| Path | What it is |
|---|---|
| `noterem.db` | SQLite: note text, summaries, which notes are already indexed |
| `vectors/` | LanceDB vector index of note chunks and summaries |
| `logs/` | output of the scheduled sync |

Deleting that folder resets everything; the next `sync` rebuilds it from Notes.

## 사용법 / Usage

### 처음 한 번
```bash
ollama serve                 # (Ollama 앱을 켜도 돼요) 별도 터미널 탭에 켜 두기
noterem doctor               # 전부 ✓ 인지 확인
noterem sync                 # 노트 가져오기 + 요약. 첫 실행은 오래 걸려요 (노트당 수 초~수십 초)
```
- `sync`가 출력하는 `동기화(notestore)`는 빠른 방식, `(jxa)`는 권한이 없어 Notes.app으로 읽은 느린 방식이에요.
- 중간에 Ctrl+C로 끊어도 괜찮아요. 다시 `noterem sync`를 실행하면 이어서 해요.
- 노트북 절전이 걱정되면 `caffeinate -i noterem sync` 로 실행하세요.

### 평소에
```bash
noterem sync                 # 새로 쓰거나 수정한 노트만 반영 (보통 금방 끝나요)
noterem chat                 # 질문하기. 끝내려면 빈 줄 또는 exit
noterem search "쿠키"        # 요약 없이 관련 노트 조각만 빠르게 찾기
```
자동으로 하고 싶다면 `noterem schedule install` (1시간마다 동기화). `noterem schedule status`로 확인, `uninstall`로 해제해요.

### 이런 질문을 해보세요
- "2023년에 내가 가장 자주 고민한 주제는 뭐였지?"
- "2022년부터 지금까지 운동에 대한 내 생각이 어떻게 바뀌었는지 정리해줘"
- "작년 3월에 무슨 일이 있었는지 요약해줘"
- "이직에 대해 쓴 메모를 찾아서 핵심만 알려줘"
- "What did I write about my side project in 2024?"

답변 아래에 `근거:` 로 참고한 노트의 제목과 날짜가 나와요. 중요한 내용은 그 노트를 Notes 앱에서 직접 확인하세요.
요약은 AI가 만든 것이라 틀릴 수 있어요.

### 더 잘 쓰는 팁
- **기간을 말해주세요**: "2023년", "작년 여름"처럼 기간이 있으면 연·분기·월 요약을 바로 찾아서 더 정확해요.
- **키워드와 의미 둘 다 돼요**: 사람 이름이나 고유명사는 정확히 일치하는 노트를, 비슷한 표현은 의미로 찾아줘요.
- **주제별 요약**: `noterem topics` 를 한 번 실행하면 비슷한 노트끼리 묶은 주제 요약이 추가돼요(선택).
- **답이 어색하면**: 더 큰 생성 모델로 바꿔보세요. `NOTEREM_CHAT_MODEL=모델이름 noterem chat`
  또는 `~/.config/noterem/config.toml`의 `chat_model`. (임베딩 모델을 바꾸면 `sync` 데이터를 다시 만들어야 해요.)
- **너무 느리면**: 더 작은 생성 모델로 바꾸거나(`qwen3:4b` 등) Mac을 충전기에 연결해 두세요.
- **체험만 해보고 싶으면**: `noterem demo` (가짜 노트 30건, 실제 노트와 무관)

### 문제 해결
| 증상 | 해결 |
|---|---|
| `Ollama에 연결할 수 없어요` | `ollama serve` 실행 또는 Ollama 앱 켜기 |
| `doctor`에서 Notes 권한 ✗ | System Settings → Privacy & Security → Full Disk Access에 터미널(또는 VS Code) 추가 후 앱을 ⌘Q로 완전히 종료했다가 재시작 |
| `노트를 하나도 읽지 못했어요` | 권한 확인, Notes 앱을 한 번 열었다 닫기 후 재시도 (기존 데이터는 지워지지 않아요) |
| 모델 없음 | `ollama pull bge-m3` / `ollama pull qwen3:8b` (또는 `noterem init`) |
| 검색 결과가 비어 있음 | 먼저 `noterem sync` 를 실행했는지 확인 |

## 명령어 / Commands
| 명령 | 설명 |
|---|---|
| `noterem sync` | 새/수정/삭제된 노트만 반영하고 필요한 요약만 다시 만듭니다 |
| `noterem search "쿠키"` | 의미 + 키워드 하이브리드 검색 |
| `noterem chat` | 요약 중심으로 답하는 에이전트와 대화 (근거 노트 표시) |
| `noterem topics` | 주제별 요약 생성 (선택) |
| `noterem schedule install` | 1시간마다 자동 동기화 (launchd). `uninstall`, `status` |
| `noterem mcp` | MCP 서버 (stdio) |
| `noterem doctor` / `init` / `demo` | 점검 / 초기 설정 / 체험 |

## 설정 / Configuration
`~/.config/noterem/config.toml` 또는 환경변수 `NOTEREM_<KEY>` (환경변수가 우선):
`data_dir`, `embed_model`(기본 `bge-m3`), `chat_model`(기본 `qwen3:8b`), `tz`(기본 시스템 시간대), `ollama_host`,
`num_ctx`(기본 `16384`, 모델이 한 번에 보는 컨텍스트 길이. 메모리가 부족하면 줄이세요).
월/분기/연 경계와 "작년·이번 달" 같은 상대 날짜는 `tz` 기준으로 계산합니다.

Example `~/.config/noterem/config.toml` for an 8 GB Mac:
```toml
chat_model = "qwen3:4b"
num_ctx = 8192
```

## MCP 연결 / MCP
```bash
claude mcp add noterem -- "$(which noterem)" mcp                   # Claude Code
```
Claude Desktop은 `claude_desktop_config.json`의 `mcpServers`에 `{"command": "<which noterem 결과>", "args": ["mcp"]}`를 추가하세요.
위의 프라이버시 경고를 꼭 읽어주세요.

## 삭제 / Uninstall
`noterem schedule uninstall` → `uv tool uninstall noterem` → 데이터 폴더(`~/Library/Application Support/noterem`) 삭제.

## 개발 / Development
`uv sync --python 3.13 && uv run pytest` — 테스트는 Ollama 없이 돌아갑니다. 모델 비교: `uv run python scripts/bench_models.py <model>...`
라이선스: MIT
