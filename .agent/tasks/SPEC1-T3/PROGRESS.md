# Tiến độ Ticket #3

- Baseline: 5 test pass; `adk_core` nạp từ worktree `ticket/3`.
- Red compiler: `llmSecretRef` bị bỏ qua, agent vẫn nhận tên model thay vì instance Gemini.
- Red runtime: chưa nhận `secret_provider`; Green: ADK chạy hai Workspace, tách session theo `app_name`, cache invalidation chỉ tác động Workspace đích.
- Red HTTP: chưa nhận dependency, chat trả 503 thay vì lỗi thiếu Secret Reference, lỗi SDK phát lộ secret tổng hợp; Green: JSON/SSE xử lý thiếu Secret Reference và không trả giá trị bí mật.
- Toàn bộ pytest: 10 passed; `git diff --check` không báo lỗi. Không gọi Gemini live.
- `npm.cmd run build` bị chặn: worktree không có `node_modules`, `tsc` không khả dụng. Trạng thái PARTIALLY VERIFIED.
