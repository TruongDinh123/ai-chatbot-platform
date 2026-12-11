# Thiết kế Workflow dạng Declarative Graph biên dịch sang ADK 2.0 Workflow

Để người dùng có thể tự xây dựng và điều phối **Agent**, **Sub-agent** và luồng xử lý tùy ý trên `admin-studio` mà không chạy mã động từ giao diện, chúng ta chọn mô hình **Declarative Graph** biên dịch trực tiếp sang `google.adk.workflow.Workflow` của ADK 2.0 thay vì dùng các template agent cũ đã deprecated (`SequentialAgent`, `ParallelAgent`, `LoopAgent`) hoặc mở rộng các mode cứng (`single_agent`, `routing_graph`). Mỗi **Workspace** sở hữu một **Workflow** gốc duy nhất gồm 4 loại **Workflow Node** (`agent`, `router`, `tool`, `join`), hỗ trợ rẽ nhánh điều kiện an toàn (không `eval`), vòng lặp có chặn trên (`maxIterations`), và kết hợp cả hai cơ chế **Sub-agent** (`sub_agents` để chuyển giao hội thoại và `AgentTool` để gọi như công cụ con).

## Considered Options

- **Dùng `SequentialAgent` / `ParallelAgent` / `LoopAgent`**: Bị deprecated trong ADK 2.0 và vi phạm khung kiến trúc chuẩn của dự án.
- **Chỉ bổ sung thêm vài mode cố định (`pipeline`, `fanout`)**: Nhanh ban đầu nhưng không đáp ứng được nhu cầu ghép luồng tự do trên Visual Canvas của `admin-studio`.
- **Cho phép viết code Python/JS điều phối từ Web UI**: Rủi ro bảo mật nghiêm trọng (RCE) và vi phạm nguyên tắc cấm `eval()` / `exec()`.

## Consequences

- Trình biên dịch `adk-core` phải kiểm tra đồ thị (chống cycle không có `maxIterations`, chống cycle giữa `sub_agents`/`AgentTool`, kiểm tra tham chiếu node/agent/tool/MCP hợp lệ) trước khi lưu **Draft** và trước khi **Publish**.
- `admin-studio` dùng Visual Node-Edge Canvas đồng bộ hai chiều với schema `WorkflowDef`, đi kèm các preset mẫu (`Single Agent`, `Router`, `Multi-step Pipeline`) để giữ trải nghiệm đơn giản cho người dùng nghiệp vụ.
