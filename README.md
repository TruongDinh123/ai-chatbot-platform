# AI Chatbot Platform (Google ADK 2.0 Monorepo)

Nền tảng xây dựng và vận hành nhiều chatbot AI đa dự án (multi-workspace) dựa trên **Google Agent Development Kit (`@google/adk`)**, tách biệt hoàn toàn **Lõi ADK (`adk-core`)** khỏi cấu hình nghiệp vụ từng dự án và cung cấp **Web Admin Studio** riêng để cấu hình trực quan mà không cần `adk web`.

## Kiến trúc Monorepo (Control Plane + Data Plane)

```text
ai-chatbot-platform/
├── packages/
│   ├── adk-core/          # Lõi tái sử dụng: Schemas (Zod), Guardrails, Allowlisted Registries,
│   │                      # AgentFactory, WorkflowFactory (ADK 2.0 Graph), WorkspaceStore, RuntimeManager
│   ├── mcp-connectors/    # Chuẩn hóa & kiểm tra an toàn MCP endpoint (HTTPS, anti-SSRF, authSecretRef)
│   └── chat-widget/       # Web Component <chatbot-widget> & client SSE nhúng đa website
└── apps/
    ├── runtime-api/       # Backend Express: Control Plane CRUD/Publish + Data Plane /api/w/:id/chat (SSE)
    └── admin-studio/      # Web UI (React + Vite) cấu hình Workspace, Rules, Guardrails, Skills, Agents, Workflows
```

## Cài đặt & Vận hành

1. Sao chép file môi trường mẫu và điền `GEMINI_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Cài đặt toàn bộ workspace:
   ```bash
   npm install
   ```
3. Build toàn bộ monorepo & chạy unit tests:
   ```bash
   npm run build
   npm test
   ```
4. Chạy Backend Runtime API (cổng `4000`) & Web Admin Studio (cổng `5175`):
   ```bash
   npm run dev:api
   npm run dev:studio
   ```

## Nguyên tắc Bảo mật Bắt buộc

- **Allowlisted Registry:** Tools và Callbacks (`afterAgentCallback`, v.v.) chỉ chọn từ Registry kiểm duyệt sẵn; tuyệt đối không chạy `eval()` / `new Function()` từ cấu hình Web UI.
- **Cô lập Workspace:** Mỗi workspace có `appName = "ws:<workspaceId>"`, `Session` và `State` độc lập.
- **Validate bằng Zod + Compile Check trước Publish:** Mọi thay đổi được lưu ở `draft`; chỉ khi `POST /api/workspaces/:id/publish` biên dịch `buildRootRunnable` thành công mới tăng `activeVersion` và vô hiệu hóa cache runtime cũ.
- **Guardrails nhiều lớp:** Chặn Prompt Injection đầu vào, che PII nhạy cảm và hỗ trợ danh sách `bannedPatterns` riêng cho từng workspace.
