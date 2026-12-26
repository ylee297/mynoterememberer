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
macOS · [uv](https://docs.astral.sh/uv/) · [Ollama](https://ollama.com) · 디스크 약 7GB(모델) ·
첫 요약 생성은 노트 수천 개 기준 수 시간이 걸릴 수 있어요(중단 후 재개 가능).

## 빠른 시작 / Quick start
```bash
git clone <this-repo> && cd noterem
uv tool install . --python 3.13      # 또는: pipx install .
ollama serve &                        # Ollama 앱을 켜도 됩니다
noterem doctor                        # 환경 점검 + 해결 방법 안내
noterem init                          # 설정 파일 생성, 부족한 모델 pull
noterem demo                          # 가짜 노트로 먼저 체험 (실제 노트는 건드리지 않음)
noterem sync                          # 내 노트 가져오기 + 요약 (처음엔 오래 걸려요)
noterem chat                          # 질문하기
```
`noterem doctor`가 Full Disk Access를 요구하면: 시스템 설정 → 개인정보 보호 및 보안 → 전체 디스크 접근 권한에
사용 중인 터미널을 추가하고 터미널을 재시작하세요. 권한이 없으면 자동으로 Notes.app(AppleScript) 방식으로 대체되지만 더 느립니다.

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
`data_dir`, `embed_model`(기본 `bge-m3`), `chat_model`(기본 `qwen3:8b`), `tz`(기본 시스템 시간대), `ollama_host`.
월/분기/연 경계는 `tz` 기준으로 계산합니다.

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
