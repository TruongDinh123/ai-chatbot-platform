# Cô lập Multi-Workspace theo mô hình Logical Multi-Tenant nâng cao

Để nhiều phần mềm độc lập (ví dụ Phần mềm A và Phần mềm B) dùng chung một nền tảng Google ADK mà không ảnh hưởng chéo, chúng ta chọn mô hình **Logical Multi-Tenant nâng cao** thay vì tách container hoặc cơ sở dữ liệu vật lý cho từng phần mềm. Mỗi **Workspace** được cô lập chặt ở tầng định danh và trạng thái (`app_name = ws_{workspace_id}`, `RunnerRegistry`, `SessionService`, `MemoryService`, `ArtifactService`, `Knowledge Source`), tách quyền quản trị theo `workspace_memberships` (`platform_admin`, `workspace_editor`, `workspace_viewer`), tách xác thực Data Plane theo **Auth Mode**, và cho phép gán **Secret Reference** riêng (`llmSecretRef`, `authSecretRef`) cùng hạn mức/CORS riêng để ngăn sự cố quota hoặc cấu hình của một phần mềm lan sang phần mềm khác.

## Considered Options

- **Physical isolation (tách container/DB riêng cho mỗi phần mềm)**: Cô lập tài nguyên phần cứng tối đa nhưng làm tăng mạnh chi phí vận hành, triển khai và bảo trì khi số lượng phần mềm tăng.
- **Logical isolation tối giản (dùng chung 1 API key và không phân quyền workspace)**: Đơn giản nhưng Phần mềm A có thể làm cạn quota LLM (`429`) của Phần mềm B hoặc quản trị viên sửa nhầm cấu hình chéo.

## Consequences

- `Gemini` model được khởi tạo theo từng workspace qua `client_kwargs` khi có `llmSecretRef`, tránh ghi đè biến môi trường tiến trình dùng chung.
- `WorkspaceCorePlugin` phải kiểm tra allowlist tool/MCP theo từng **Agent** thay vì gộp chung cả **Workspace**.
- Lớp lưu trữ production dùng PostgreSQL (`PostgresWorkspaceStore`, `DatabaseSessionService`) và `SecretProvider` (Secret Manager/KMS), trong khi vẫn giữ JSON/InMemory cho môi trường dev/test.
