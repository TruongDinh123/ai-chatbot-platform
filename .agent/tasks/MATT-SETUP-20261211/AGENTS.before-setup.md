# AGENTS.md — Quy ước làm việc & Kiến trúc Dự án `ai-chatbot-platform`

Tài liệu này định nghĩa ranh giới kiến trúc, quy chuẩn bảo mật Google ADK, quy trình phối hợp và cổng kiểm chứng bắt buộc cho mọi Agent và cộng tác viên làm việc trên repo `ai-chatbot-platform`.

---

## 1. Bản đồ Monorepo & Tech Stack đã chốt

| Thành phần | Ngôn ngữ / Stack | Trình quản lý | Vai trò |
| :--- | :--- | :--- | :--- |
| `packages/adk-core` | **Python 3.11+** (`google-adk`, `pydantic`) | `uv` workspace | Lõi ADK tái sử dụng: Schemas, Guardrails, `WorkspaceCorePlugin(BasePlugin)`, `ToolRegistry`, `AgentFactory`, `WorkflowFactory`, `RunnerRegistry`, `SessionService`/`MemoryService` adapters, `WorkspaceStore`. |
| `apps/runtime-api` | **Python 3.11+** (`fastapi`, `uvicorn`) | `uv` workspace | Control Plane CRUD/Publish (`/api/workspaces/*`, `/api/registries`) & Data Plane SSE Chat (`/api/w/{workspaceId}/chat`). |
| `apps/admin-studio` | **TypeScript** (`react`, `vite`) | `npm` workspace | Web Admin Studio cấu hình Workspace, Rules, Guardrails, Skills, Agents, Workflows & Chat Playground. |
| `packages/chat-widget` | **TypeScript** (Web Component) | `npm` workspace | Widget `<chatbot-widget>` nhúng đa site theo `workspaceId`. |
| `packages/mcp-connectors` | **TypeScript** | `npm` workspace | Chuẩn hóa & kiểm tra an toàn MCP endpoint. |

---

## 2. Nguyên tắc Kiến trúc & Bảo mật ADK (Bắt buộc)

1. **Tách Core Platform khỏi Nghiệp vụ Dự án:**
   * Tuyệt đối **không** đưa logic nghiệp vụ riêng của từng dự án (iLIS, ERP, CRM...) vào `packages/adk-core` hoặc `apps/runtime-api`.
   * Nghiệp vụ riêng được cấu hình qua **Workspace Config (JSON/DB)** hoặc đóng gói thành **MCP Server độc lập** đăng ký qua allowlist.
2. **Plugin-first cho Cross-Cutting Concerns:**
   * Guardrails (Prompt Injection, PII redaction, `bannedPatterns`), RBAC tool check, Structured Audit Logging và Auto-save Memory đi qua **`WorkspaceCorePlugin(BasePlugin)`** gắn 1 lần ở tầng `App` / `Runner`, không gắn lặp lại trên từng agent.
3. **Cô lập tuyệt đối theo Workspace:**
   * Mọi `App`, `Runner`, `Session` và `Memory` phải gắn `app_name = f"ws_{workspace_id}"` (theo chuẩn ký tự của ADK: chỉ gồm chữ cái, số, `_`, `-`).
   * `RunnerRegistry` cache theo `(workspace_id, mode)` + `version` (`active_version` cho `published`, `updated_at` cho `draft`) và **phải `invalidate(workspace_id)`** ngay khi cập nhật draft, publish hoặc xóa workspace.
4. **Không thực thi mã động từ Web UI:**
   * Config từ Web Admin Studio phải được validate bằng Pydantic (`WorkspaceConfig`) và biên dịch thử (`build_workspace_app`) trước khi lưu/publish. Tuyệt đối không dùng `eval()` / `exec()`.
5. **Tương thích API Contract:**
   * JSON trả ra từ `runtime-api` dùng **camelCase** (`by_alias=True`) để giữ tương thích 100% với `admin-studio` và `chat-widget`.

---

## 3. Quy trình Phối hợp & Ngưỡng Xin Duyệt

* **Khảo sát bằng `graphify`:** Nếu thư mục `graphify-out/` tồn tại trong repo, ưu tiên truy vấn đồ thị (`graphify query` / `graphify path` / `graphify explain`) trước khi tìm kiếm thô bằng `grep` cho các câu hỏi kiến trúc liên file. Sau thay đổi cấu trúc lớn, cập nhật lại đồ thị bằng `--update` hoặc `--force`.
* **Phải xin duyệt rõ ràng trước khi:**
  * Thay đổi database schema / migration hoặc public API contract giữa `runtime-api` và `admin-studio` / `chat-widget`.
  * Thêm dependency mới, xóa file/dữ liệu dự án, thay đổi cơ chế auth/RBAC hoặc deploy production.
* **Lập plan ngắn trước khi code:** Với task chạm nhiều module, nêu rõ file ảnh hưởng, rủi ro và cách kiểm chứng trước khi sửa.

---

## 4. Lệnh Chạy & Kiểm chứng Bắt buộc (Verification Gates)

Trước khi báo hoàn thành bất kỳ thay đổi code nào, chạy và xác nhận kết quả thực tế:

* **Backend Python (`adk-core` & `runtime-api`):**
  ```powershell
  uv run pytest -v
  ```
* **Chạy API dev local (cổng `4000`):**
  ```powershell
  uv run uvicorn runtime_api.main:app --host 0.0.0.0 --port 4000 --reload
  ```
* **Frontend & Packages TypeScript (khi có `node_modules`):**
  ```powershell
  npm run build
  ```
