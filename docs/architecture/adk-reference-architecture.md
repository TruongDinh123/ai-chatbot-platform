# Khung Kiến trúc Chuẩn Google ADK & Multi-Workspace (`ai-chatbot-platform`)

> **Tài liệu nguồn chuẩn (Architectural Source of Truth).** Mọi thay đổi thiết kế, mã nguồn, cấu hình và code review trên `ai-chatbot-platform` **bắt buộc tuân thủ** khung kiến trúc trong tài liệu này.

---

## 1. Hiệu lực & Phạm vi tuân thủ

* **Phạm vi áp dụng:** Toàn bộ monorepo `ai-chatbot-platform` — gồm `packages/adk-core` (Python 3.11+, `google-adk`, `pydantic`), `apps/runtime-api` (Python 3.11+, `fastapi`, `uvicorn`), `apps/admin-studio` (TypeScript, `react`, `vite`), `packages/chat-widget` (TypeScript Web Component) và `packages/mcp-connectors` (TypeScript).
* **Nguyên tắc ràng buộc:**
  * Không sử dụng `adk web` làm sản phẩm production; mọi giao diện quản trị và nhúng chat đi qua `admin-studio`, `chat-widget` và `runtime-api` nhúng `Runner` của `google-adk`.
  * Không đưa nghiệp vụ riêng của từng dự án vào `packages/adk-core` hoặc `apps/runtime-api`; nghiệp vụ riêng nằm trong Workspace Config (JSON/DB) hoặc MCP Server độc lập qua allowlist.
  * Mọi ngoại lệ hoặc thay đổi kiến trúc lớn phải được đề xuất, phê duyệt và ghi nhận qua Architecture Decision Record (ADR) trong `docs/adr/` theo `docs/agents/domain.md`.

---

## 2. Sơ đồ Khung Kiến trúc Chuẩn Production

Kiến trúc theo mô hình **phi trạng thái (stateless)** ở tầng runtime, **tách biệt trạng thái (decoupled state)**, **phòng thủ nhiều lớp (defense-in-depth)** và sẵn sàng mở rộng ngang:

```mermaid
flowchart TB
    subgraph ClientLayer ["1. Kênh Tương tác (Frontend & Channels)"]
        UI["apps/admin-studio (React/Vite) & packages/chat-widget (Web Component)<br/>(Static Hosting / Cloud Run + Auth)"]
    end

    subgraph SecurityEdge ["2. Cổng Bảo mật & Kiểm duyệt (Ingress Governance)"]
        GW["Agent Gateway / Load Balancer + Cloud Armor + Auth/RBAC"]
        MA["Model Armor / ModelArmorPlugin<br/>(Chống Prompt Injection, Lọc PII, Content Safety)"]
    end

    subgraph RuntimeLayer ["3. Stateless ADK Runtime (Python google-adk + FastAPI)"]
        Runner["Runner + RunnerRegistry (ws_{workspace_id})<br/>runner.run_async() + RunConfig(StreamingMode.SSE) | run_live()"]
        subgraph Orchestration ["Điều phối Agent (ADK 2.0)"]
            Graph["Graph-based Workflow (START, @node, EventActions(route=...))"]
            RootAgent["Root / Coordinator LlmAgent (sub_agents / transfer_to_agent / AgentTool)"]
        end
        Plugins["WorkspaceCorePlugin(BasePlugin)<br/>before/after_model • before_tool • after_run"]
    end

    subgraph StateMemory ["4. Trạng thái, Bộ nhớ & Tri thức (Decoupled Persistence)"]
        SessionDB[("SessionService<br/>(DatabaseSessionService / VertexAiSessionService)")]
        MemoryBank[("Long-term Memory<br/>(VertexAiMemoryBankService)")]
        Artifacts[("ArtifactService<br/>(GcsArtifactService / Blob Store)")]
        Knowledge["ContextCacheConfig (App) / RAG Engine"]
    end

    subgraph ToolingLayer ["5. Công cụ & Tích hợp Hệ thống (Egress Governance)"]
        FuncTools["Allowlisted FunctionTool (ToolRegistry) & LongRunningFunctionTool (HITL)"]
        Skills["SkillToolset (Inline Skills & References)"]
        MCP["McpToolset ↔ MCP Servers (HTTPS + anti-SSRF + authSecretRef)"]
        ExtAPI["Hệ thống Nghiệp vụ / REST APIs / CSDL"]
    end

    subgraph OpsLayer ["6. Giám sát & Đánh giá (Observability & Eval)"]
        Obs["Structured Logging & OpenTelemetry<br/>(Cloud Logging, Cloud Trace, Monitoring)"]
        Eval["ADK Eval Pipeline<br/>(adk eval / adk conformance)"]
    end

    UI <--> GW
    GW <--> MA
    MA <--> Runner
    Runner <--> Plugins
    Plugins <--> Orchestration
    Graph --> RootAgent

    Runner <--> SessionDB
    Runner <--> MemoryBank
    Runner <--> Artifacts
    RootAgent <--> Knowledge

    Plugins <--> FuncTools
    Plugins <--> Skills
    Plugins <--> MCP
    FuncTools <--> ExtAPI
    MCP <--> ExtAPI

    Plugins -.->|"Structured Logs & Traces"| Obs
    Orchestration -.->|"Trajectory & Response Metrics"| Eval
```

---

## 3. 8 Trụ cột Best Practice của Google ADK (Python `google-adk`)

### 3.1. Kiến trúc Stateless & Tách biệt Trạng thái
* Đóng gói `runtime-api` (`FastAPI` + `google-adk`) chạy phi trạng thái để tự động scale ngang trên Cloud Run, Agent Runtime hoặc GKE.
* `InMemorySessionService` và `InMemoryMemoryService` **chỉ dùng cho local/test**. Production bắt buộc tách state ra dịch vụ bền vững: `DatabaseSessionService` (PostgreSQL/SQL async qua `google-adk[db]`), `VertexAiSessionService`, và `VertexAiMemoryBankService`.

### 3.2. Điều phối Agent: Kết hợp AI & Logic Xác định (ADK 2.0)
* **Single / Coordinator `LlmAgent`:** Dùng khi cần suy luận tự nhiên, tự chọn tool hoặc ủy quyền qua `sub_agents` (`transfer_to_agent`) hoặc `AgentTool`.
* **Graph-based `Workflow` (`google.adk.workflow`):** Dùng `Workflow`, `START`, `@node`, `EventActions(route=...)` cho luồng nhiều bước xác định (phân loại → kiểm tra logic/quyền bằng code thuần → gọi agent đích).
* **Không dùng template workflow cũ:** Không phát triển mới trên `SequentialAgent`, `ParallelAgent`, `LoopAgent` (đã deprecated theo tài liệu ADK chính thức). Lưu ý hiện hành: `Workflow` không gắn trực tiếp làm `sub_agent` bên trong `LlmAgent`.

### 3.3. Quản trị Session, State, Memory & Artifacts
* **Session & State:** Đọc/ghi qua `context.state` (hoặc `tool_context.state`), ADK tự ghi nhận qua `EventActions.state_delta` và lưu qua `SessionService`. Bắt buộc dùng tiền tố chuẩn khi lưu bền vững: `app:` (toàn app), `user:` (theo người dùng, ví dụ `user:workspace_id`, `user:roles`), `temp:` (tạm trong lượt gọi).
* **Long-term Memory:** Dùng `VertexAiMemoryBankService` cho production; nạp ký ức bằng `preload_memory` hoặc `load_memory`; tự động lưu session vào memory tại `after_run_callback` trong `WorkspaceCorePlugin`.
* **Artifacts:** File, ảnh, PDF không nhét vào `state`; quản lý qua `ArtifactService` (`save_artifact` / `load_artifact`).

### 3.4. Thiết kế Tool, Skills & Chuẩn hóa qua MCP
* **`FunctionTool`:** Khai báo qua allowlist `ToolRegistry` với docstring rõ ràng và type hints chặt chẽ; không thực thi mã tùy ý từ Web UI.
* **`SkillToolset`:** Nạp động các gói kỹ năng (`frontmatter`, `instructions`, `resources.references`) qua `google.adk.tools.skill_toolset.SkillToolset`.
* **Human-in-the-Loop (HITL):** Dùng `LongRunningFunctionTool` cho thao tác nhạy cảm cần tạm dừng chờ xác nhận.
* **MCP (`McpToolset`):** Kết nối hệ thống nghiệp vụ ngoài qua MCP Server với `McpToolset`; mọi endpoint phải qua kiểm tra HTTPS + anti-SSRF (`mcp_validator.py` đồng bộ với `packages/mcp-connectors`) và tham chiếu credential qua `authSecretRef`.

### 3.5. Bảo mật & Guardrails nhiều lớp (Defense-in-Depth)
* **Tầng hạ tầng & Gateway:** Đặt Agent Gateway trước ingress/egress, kết hợp `ModelArmorPlugin` (hoặc Model Armor tại gateway) và xác thực danh tính người dùng/admin thực tế phía server (JWT/SSO/IAP) — không tin header tự khai báo từ client ở production.
* **Tầng ứng dụng (`BasePlugin`):** Gom toàn bộ cross-cutting concerns vào **`WorkspaceCorePlugin(BasePlugin)`** đăng ký 1 lần trên `App` / `Runner`:
  * `before_model_callback`: Chặn prompt injection, kiểm tra `banned_patterns`; nếu vi phạm, trả về `LlmResponse` thay thế để chặn gọi LLM.
  * `after_model_callback`: Che PII (`email`, SĐT, CCCD) trước khi trả về client.
  * `before_tool_callback`: Thực thi allowlist / RBAC tool check và ghi structured log.
  * `after_run_callback`: Ghi audit log và lưu session vào `memory_service`.
* **Nguyên tắc viết Callback/Plugin:** Đơn nhiệm, không chạy blocking I/O nặng, luôn bọc `try/except` để không làm sập luồng chính, và idempotent. Tuyệt đối không dùng `eval()` / `exec()`.

### 3.6. Async Event Loop & Streaming
* Luôn dùng `runner.run_async()` trên event loop bất đồng bộ (`FastAPI` / `asyncio`); tránh mọi I/O đồng bộ chặn event loop trong tool và plugin.
* **Chat văn bản (Web/API):** Cấu hình `RunConfig(streaming_mode=StreamingMode.SSE)` khi chạy `run_async()` để stream token/event (bao gồm cả text và tool call events khi cần hiển thị trạng thái) qua SSE.
* **Thoại/Video trực tiếp:** Dùng `runner.run_live()` (WebSocket) với kiểm soát qua tool callback tự động.

### 3.7. Đánh giá (Evaluation) & Giám sát (Observability)
* **Structured Logging & Tracing:** Ghi log JSON có cấu trúc (`workspace_id`, `invocation_id`, `session_id`, `tool`, `timestamp`) qua `WorkspaceCorePlugin`, tích hợp OpenTelemetry / Google Cloud Observability.
* **Đánh giá liên tục:** Quản lý bộ evalset và chạy `adk eval` (đo Tool Trajectory & Response Match) cùng `adk conformance` trong quy trình CI/CD để phát hiện regression.

### 3.8. Tối ưu Chi phí & Độ tin cậy
* **Context Caching:** Cấu hình `ContextCacheConfig(min_tokens=2048, ttl_seconds=...)` ở tầng `App` cho system prompt và tri thức tĩnh lặp lại nhiều lượt (lưu ý `ContextCacheConfig` là tính năng experimental của ADK).
* **Phân tầng Model:** Mặc định chọn model Flash (`gemini-flash-latest`, `gemini-2.5-flash`) qua `ALLOWED_MODELS`, chỉ nâng lên model Pro cho node suy luận phức tạp; quản trị quota tránh `429 Resource Exhausted`.

---

## 4. Kiến trúc Multi-Workspace (Core Platform vs Workspace Pack)

```text
[apps/admin-studio (React/Vite)] ──CRUD/Publish──▶ [apps/runtime-api (Control Plane + Store/DB)]
        │                                                       │
        │ (Playground / Chat Widget SSE)                        │ Compile & Validate (Pydantic + App)
        ▼                                                       ▼
[POST /api/w/:workspaceId/chat] ◀── [packages/adk-core (RunnerRegistry + WorkspaceCorePlugin)]
                                                                │
                  ┌──────────────────────┬──────────────────────┴──────────────────────┐
                  ▼                      ▼                                             ▼
        Workspace: ws_A          Workspace: ws_B                              Workspace: ws_C
    • Rules/Guardrails/Skills  • Rules/Guardrails/Skills                  • Rules/Guardrails/Skills
    • Context Cache / RAG      • Context Cache / RAG                      • Context Cache / RAG
    • MCP Toolsets (Allowlist) • MCP Toolsets (Allowlist)                 • MCP Toolsets (Allowlist)
```

### 4.1. Mô hình dữ liệu đích cho Multi-Workspace
Mọi thực thể cấu hình đều gắn `workspace_id` và tách phiên bản `draft` / `published` (`active_version`):

```text
workspaces          (id, slug, name, status, cors_origins, auth_mode)
workspace_configs   (workspace_id, version, status, model_config_json, guardrail_rules_json)
workspace_agents    (id, workspace_id, version, name, model, description, instruction, tool_ids, skill_ids)
workspace_workflows (id, workspace_id, version, name, graph_edges_json)
workspace_skills    (id, workspace_id, name, description, instructions, references_json)
workspace_mcp       (id, workspace_id, name, endpoint_url, auth_secret_ref, allowed_tools)
workspace_docs      (id, workspace_id, source_uri, rag_index_id, context_cache_name)
```

* **Lưu trữ Session/Events:** Khi triển khai custom SQL `SessionService` hoặc mở rộng schema DB cho ADK 2.0, lưu `events` dưới dạng serialized JSON / `JSONB` để tương thích các trường mở rộng (`output`, `route`, `nodeInfo`, `isolationScope`) mà không gãy schema khi nâng cấp ADK.

### 4.2. 4 Quy tắc Bảo mật Multi-Workspace bắt buộc
1. **Cô lập tuyệt đối theo `workspace_id`:** Gắn `app_name = f"ws_{workspace_id}"` (chỉ gồm chữ cái, số, `_`, `-`) cho mọi `App`, `Runner`, `Session`, `Memory`. Lấy `workspace_id` và danh tính người dùng từ route/token xác thực phía server, không tin giá trị tự khai báo trong prompt.
2. **Không thực thi mã động từ Web UI:** Config qua Pydantic (`WorkspaceConfig`) + compile check (`build_workspace_app`) trước khi lưu draft hoặc publish; nghiệp vụ ngoài đóng gói thành MCP Server qua allowlist.
3. **Bảo vệ Credential:** Secret của từng workspace (API key, DB password, SSO token) lưu trong Secret Manager / KMS; DB chỉ giữ `authSecretRef` và không trả secret về Web UI.
4. **Versioning & Cache Invalidation:** Chỉ chỉnh sửa trên `draft`; khi `publish` mới tăng `active_version`. `RunnerRegistry` giữ tối đa 1 runner cho mỗi khóa `workspace_id:mode` khớp `version_key` (`updated_at` hoặc `str(active_version)`), và bắt buộc gọi `invalidate(workspace_id)` ngay khi cập nhật draft, publish hoặc xóa workspace.

---

## 5. Đối chiếu 11 Core Concepts của Google ADK & Lộ trình Chuẩn hóa

Bảng dưới ghi nhận trạng thái hiện tại của `packages/adk-core` so với chuẩn Google ADK và các hạng mục cần hoàn thiện tiếp để lên production:

| Core Concept | Trạng thái hiện tại | Hiện trạng trong `packages/adk-core` | Hạng mục cần bổ sung để chuẩn Production |
| :--- | :--- | :--- | :--- |
| **1. Agent** | Đạt cơ bản | `LlmAgent` + ADK 2.0 `Workflow` (`routing_graph`) | Hỗ trợ `sub_agents` (`transfer_to_agent`) và `AgentTool` |
| **2. Tool** | Đạt cơ bản | Allowlist `FunctionTool`, inline `SkillToolset`, memory tools | Nối `mcpServers` → `McpToolset`; bổ sung `LongRunningFunctionTool` (HITL) |
| **3. Callbacks / Plugins** | Đúng chuẩn | `WorkspaceCorePlugin(BasePlugin)` gắn trên `App` | Gỡ field dư `after_agent_callbacks` hoặc đồng bộ hóa; tránh chạy trùng guardrail 2 lớp |
| **4. Session & State** | Đúng chuẩn | `InMemorySessionService` / `DatabaseSessionService`, `ws_{workspace_id}`, prefix `user:` | Khai báo extra `google-adk[db]` (`sqlalchemy`) và hỗ trợ `VertexAiSessionService` |
| **5. Memory** | Đúng chuẩn | `InMemoryMemoryService` / `VertexAiMemoryBankService` + auto-save | Kiểm thử tích hợp thực tế với Vertex AI Memory Bank |
| **6. Artifact** | Chưa có | Chưa cấu hình `ArtifactService` trên `Runner` | Tích hợp `InMemoryArtifactService` (dev) / `GcsArtifactService` (prod) |
| **7. Code Execution** | Chưa có | Chưa cấu hình `code_executor` | Bổ sung `BuiltInCodeExecutor` / sandbox nếu bật tính toán code |
| **8. Planning** | Chưa có | Chưa cấu hình `planner` trên `LlmAgent` | Tùy chọn `BuiltInPlanner` / `PlanReActPlanner` theo cấu hình agent |
| **9. Models** | Đạt cơ bản | Gemini models qua `ALLOWED_MODELS` | Mở rộng `BaseLlm` nếu cần hỗ trợ model ngoài Gemini |
| **10. Event** | Đạt cơ bản | Đọc text từ `run_async()` và `EventActions(route=...)` | Emit thêm `tool_call` / `tool_result` events cho UI |
| **11. Runner** | Đúng chuẩn | `Runner(app=app, ...)` + `RunnerRegistry` LRU cache | Truyền `RunConfig(streaming_mode=StreamingMode.SSE)` + cân nhắc `run_live()` |

### Ưu tiên chuẩn hóa tiếp theo
1. Truyền `RunConfig(streaming_mode=StreamingMode.SSE)` vào `runner.run_async()` và phát event gọi tool về SSE.
2. Nối `mcpServers` thành `McpToolset` trong `agent_factory.py` kèm giải mã `authSecretRef` an toàn.
3. Bổ sung `sub_agents` / `AgentTool`, `ArtifactService` vào `Runner`, và khai báo `google-adk[db]` khi bật `DatabaseSessionService`.
4. Chuyển `WorkspaceStore` sang DB (`PostgresWorkspaceStore`), bổ sung Auth/RBAC middleware cho Control Plane & Data Plane, và đồng bộ format lỗi + `enableContextCache` giữa `runtime-api` với `admin-studio`.
5. Thiết lập `evals/` (`adk eval` / `adk conformance`) và cài `node_modules` để chạy `npm run build` trong CI.

---

## 6. Tài liệu tham chiếu chính thức (Google Developer Knowledge)

* [Single-agent AI system architecture with ADK on Cloud Run](https://docs.cloud.google.com/architecture/single-agent-ai-system-adk-cloud-run)
* [Graph-based agent workflows](https://adk.dev/graphs/)
* [Multi-agent workflow patterns (Deprecation notice & Coordinator patterns)](https://adk.dev/workflows/patterns/)
* [Plugins in ADK (`BasePlugin`)](https://adk.dev/plugins/)
* [Skills for ADK agents (`SkillToolset`)](https://adk.dev/skills/)
* [Design Patterns and Best Practices for Callbacks](https://adk.dev/callbacks/design-patterns-and-best-practices/)
* [Session management (`DatabaseSessionService`, `VertexAiSessionService`)](https://adk.dev/sessions/session/)
* [Memory in ADK (`PRELOAD_MEMORY`, `LOAD_MEMORY`, `VertexAiMemoryBankService`)](https://adk.dev/sessions/memory/)
* [State management & `EventActions.state_delta`](https://adk.dev/sessions/state/)
* [Context caching with Gemini (`ContextCacheConfig`)](https://adk.dev/context/caching/)
* [Model Armor plugin for ADK](https://adk.dev/integrations/model-armor/)
* [Function Tools & `LongRunningFunctionTool`](https://adk.dev/tools-custom/function-tools/)
* [ADK Runtime Async Event Loop (`run_async`)](https://adk.dev/runtime/event-loop/)
* [ADK Web Interface (Development only)](https://adk.dev/runtime/web-interface/)
* [Bidi-streaming (`run_live`) vs SSE (`run_async`)](https://adk.dev/live/configuration/)
* [Evaluating ADK Agents (`adk web`, `adk eval`, `adk conformance`)](https://adk.dev/evaluate/)
