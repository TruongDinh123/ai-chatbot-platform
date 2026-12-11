# AGENTS.md — Quy ước & Workflow Dự án `ai-chatbot-platform`

Mọi tác vụ trên repo này vận hành theo hai trục: **Khảo sát bằng Graph (`graphify`)** và **Thực thi theo Skill (`mattpocock/skills` v1.3.2)**.

---

## 1. Bản đồ Monorepo & Tech Stack

| Thành phần | Stack | Quản lý | Vai trò |
| :--- | :--- | :--- | :--- |
| `packages/adk-core` | Python 3.11+ (`google-adk`, `pydantic`) | `uv` | Lõi ADK: Schemas, Guardrails, `WorkspaceCorePlugin(BasePlugin)`, `ToolRegistry`, `AgentFactory`, `WorkflowFactory`, `RunnerRegistry`, `SessionService`/`MemoryService` adapters, `WorkspaceStore`. |
| `apps/runtime-api` | Python 3.11+ (`fastapi`, `uvicorn`) | `uv` | Control Plane (`/api/workspaces/*`, `/api/registries`) & Data Plane SSE Chat (`/api/w/{workspaceId}/chat`). Khi lưu draft, API kiểm tra endpoint MCP bằng `apps/runtime-api/src/runtime_api/mcp_validator.py`. |
| `apps/admin-studio` | TypeScript (`react`, `vite`) | `npm` | Web Admin Studio cấu hình Workspace, Rules, Guardrails, Skills, Agents, Workflows & Playground. |
| `packages/chat-widget` | TypeScript (Web Component) | `npm` | Widget `<chatbot-widget>` nhúng đa site theo `workspaceId`. |
| `packages/mcp-connectors` | TypeScript | `npm` | Chuẩn hóa manifest và kiểm tra endpoint MCP. Khi đổi chính sách endpoint, đối chiếu `packages/mcp-connectors/src/index.ts` với validator Python của `runtime-api`. |

**Bảo trì bản đồ.** Chỉ cập nhật bảng khi kiến trúc thay đổi, chẳng hạn khi thêm hoặc bỏ một thành phần chính, thay đổi trách nhiệm của thành phần hoặc đổi công nghệ sử dụng. Khi cần mô tả các module con, chuyển bảng sang `docs/architecture/overview.md` và thay bảng trong `AGENTS.md` bằng một liên kết đến tài liệu đó.

---

## 2. Quy trình Graph-First (`graphify`)

Khi `graphify-out/graph.json` tồn tại, thực hiện từ thư mục gốc của repo.

1. **Tra cứu trong terminal.** Trước khi khảo sát liên file, dùng `graphify explain "<Node>"` để xét một node hoặc `graphify path "<A>" "<B>"` để tìm đường phụ thuộc. Có thể dùng `graphify query "<câu hỏi>"` cho câu hỏi mở. Nếu shell không tìm thấy CLI, đọc `graphify-out/GRAPH_REPORT.md` và `graphify-out/community_labels.json` để xác định module cần đối chiếu trong source.
2. **Cập nhật qua skill trong chat.** Sau khi thêm module hoặc đổi phụ thuộc, gọi `/graphify . --update`. Khi xóa hoặc đổi tên file, gọi `/graphify . --force` để đồ thị mới loại bỏ các đường dẫn cũ.

---

## 3. Workflow theo 27 Skill (`mattpocock/skills` v1.3.2)

Chọn skill theo công việc ở từng pha. Với skill có `disable-model-invocation: true`, chỉ chạy khi người dùng gọi hoặc yêu cầu rõ ràng theo `docs/agents/skill-runtime.md`. Khi chưa rõ workflow, đề xuất `ask-matt` cho người dùng.

### Pha 1 — Khám phá, Làm rõ & Nghiên cứu
* **Bài toán lớn, còn nhiều bất định** → **`wayfinder`** (lập bản đồ câu hỏi & quyết định trên issue tracker).
* **Ý tưởng/kế hoạch cần kiểm tra giả định** → **`grill-me`** / **`grilling`** (chất vấn từng vòng để chốt quyết định).
* **Chuẩn hóa thuật ngữ & quyết định kiến trúc** → **`grill-with-docs`** + **`domain-modeling`** (cập nhật `GLOSSARY.md` và ADR trong `docs/adr/`).
* **Cần xác minh tài liệu/API chính thống** → **`research`** (lưu báo cáo Markdown có dẫn nguồn).
* **Thiếu dữ kiện từ người liên quan** → **`to-questionnaire`**.
* **Cần kiểm chứng logic/state/UI trước khi code thật** → **`prototype`**.

### Pha 2 — Đặc tả, Chia Ticket & Phân loại
* **Chốt đặc tả sau trao đổi** → **`to-spec`** (vấn đề, giải pháp, yêu cầu, kiểm thử, phạm vi).
* **Tách spec/plan thành task nhỏ có AC & phụ thuộc** → **`to-tickets`**.
* **Phân loại & làm rõ issue đầu vào** → **`triage`** (theo `docs/agents/triage-labels.md`).

### Pha 3 — Thiết kế, Triển khai & Sửa lỗi
* **Thiết kế boundary module gọn, dễ test** → **`codebase-design`**.
* **Code theo hành vi & interface đã chốt** → **`tdd`** (Red → Green → Refactor).
* **Triển khai 1 ticket** → **`implement`** (kết hợp `tdd`, kiểm thử, review).
* **Điều phối triển khai toàn bộ spec nhiều ticket** → **`implement-spec`** (phân công theo đồ thị phụ thuộc).
* **Lỗi khó hoặc suy giảm hiệu năng** → **`diagnosing-bugs`** (tái hiện, giả thuyết, root cause, regression test).

### Pha 4 — Review, Kiến trúc, Tài liệu & Bàn giao
* **Review thay đổi từ mốc Git** → **`code-review`** (kiểm tra song song Standards + Spec).
* **Khảo sát & nâng cấp kiến trúc codebase** → **`improve-codebase-architecture`**.
* **Tạo nội dung Pull Request** → **`pr`** (kèm bằng chứng trước/sau & rủi ro).
* **Bàn giao phiên làm việc** → **`handoff`**.
* **Rút kinh nghiệm sau phiên** → **`retro`**.
* **Tiện ích hỗ trợ khác:** **`writing-for-agents`** (viết/sửa `AGENTS.md`, `SKILL.md`), **`wizard`** (script hướng dẫn thao tác thủ công), **`teach`** (hướng dẫn nhiều phiên), **`wait-what`** (diễn giải lại rõ hơn), **`setup-matt-pocock-skills`** (thiết lập tracker/docs).

---

## 4. Nguyên tắc Kiến trúc & Bảo mật ADK

* **Chuẩn kiến trúc bắt buộc:** Đọc và tuân thủ [`docs/architecture/adk-reference-architecture.md`](docs/architecture/adk-reference-architecture.md) trong mọi tác vụ thiết kế, triển khai hoặc review liên quan đến ADK runtime, multi-workspace, session/memory/artifact, tool/MCP, streaming hoặc guardrails.

1. **Tách Core Platform khỏi Nghiệp vụ Dự án:** Giữ `packages/adk-core` và `apps/runtime-api` thuần lõi nền tảng; đưa nghiệp vụ riêng vào Workspace Config (JSON/DB) hoặc MCP Server độc lập qua allowlist.
2. **Plugin-first:** Đưa Guardrails (Prompt Injection, PII redaction, `bannedPatterns`), RBAC tool check, Audit Log và Auto-save Memory vào **`WorkspaceCorePlugin(BasePlugin)`** ở tầng `App`/`Runner`.
3. **Cô lập theo Workspace:** Gắn `app_name = f"ws_{workspace_id}"` (chỉ gồm chữ cái, số, `_`, `-`) cho mọi `App`, `Runner`, `Session`, `Memory`. `RunnerRegistry` giữ tối đa một runner cho mỗi khóa `workspace_id:mode`. Chỉ tái sử dụng runner khi `version_key` trong entry khớp `updated_at` của draft hoặc `str(active_version)` của bản published, tùy mode. Sau khi cập nhật draft, publish hoặc xóa workspace thành công, gọi `invalidate(workspace_id)` để xóa cả hai entry `draft` và `published`.
4. **Validate trước khi lưu/publish:** Mọi config từ Web UI phải qua Pydantic (`WorkspaceConfig`) và compile check (`build_workspace_app`); không dùng `eval()` / `exec()`.
5. **Tương thích API Contract:** JSON trả ra từ `runtime-api` dùng **camelCase** (`by_alias=True`) để đồng bộ với `admin-studio` và `chat-widget`.

---

## 5. Tài liệu Agent & Ngưỡng Xin Duyệt

* **Issue tracker:** `docs/agents/issue-tracker.md` (GitHub Issues `TruongDinh123/ai-chatbot-platform`).
* **Khung kiến trúc chuẩn ADK (bắt buộc tuân thủ):** `docs/architecture/adk-reference-architecture.md`.
* [Workflow cho task nhiều tác vụ và bàn giao giữa Codex với Antigravity](docs/agents/workflow.md)
* **Triage labels:** `docs/agents/triage-labels.md` (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`).
* **Domain docs:** `docs/agents/domain.md` (`GLOSSARY.md`, `docs/adr/`).
* **Skill runtime (Codex & Antigravity):** `docs/agents/skill-runtime.md`.
* **Phải xin duyệt rõ ràng trước khi:** đổi DB schema/migration, đổi public API contract, đổi auth/RBAC, thêm dependency mới, xóa file/dữ liệu dự án, commit/push/deploy production. (Chỉ dẫn trong skill không tự cấp quyền cho các hành động này.)

---

## 6. Verification Gates

Chạy các kiểm tra áp dụng từ thư mục gốc trước khi báo hoàn thành thay đổi code.

* **Python (`adk-core`, `runtime-api`).** Chạy `uv run pytest -v`. Đạt khi suite kết thúc thành công với exit code `0`.
* **TypeScript (`admin-studio`, `chat-widget`, `mcp-connectors`).** Khi sửa TypeScript, chạy `npm run build`. Đạt khi cả ba workspace build thành công. Nếu thiếu `node_modules` hoặc môi trường khiến build chưa chạy được, ghi `PARTIALLY VERIFIED` cùng lý do trong bàn giao.

### Chạy API để phát triển và kiểm tra `/health`

Chạy `uv run uvicorn runtime_api.main:app --host 0.0.0.0 --port 4000 --reload` để mở API dev. Khi chỉ kiểm tra trên máy local, dùng `--host 127.0.0.1`. Để xác nhận API đang phục vụ HTTP, chạy lệnh sau trong một cửa sổ PowerShell khác.

```powershell
$response = Invoke-WebRequest -Uri 'http://127.0.0.1:4000/health' -ErrorAction Stop
if ($response.StatusCode -ne 200 -or ($response.Content | ConvertFrom-Json).runtime -cne 'python-google-adk') {
    throw 'Runtime API không đạt kiểm tra /health.'
}
```

Kiểm tra đạt khi `/health` trả HTTP `200` và `runtime` bằng `python-google-adk`. Nhấn `Ctrl+C` ở cửa sổ chạy Uvicorn để dừng server do mình khởi động cho lần kiểm tra.
