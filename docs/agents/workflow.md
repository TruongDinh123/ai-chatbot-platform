# Workflow cho task nhiều tác vụ

## Thông tin được lưu ở đâu?

| Nơi lưu | Nội dung |
| --- | --- |
| Issue cha trên GitHub | Mục tiêu, phạm vi, tiêu chí nghiệm thu toàn tính năng và các issue con thuộc đặc tả. |
| Issue con trên GitHub | Một kết quả có thể nghiệm thu độc lập, tiêu chí chấp nhận, ticket đang chặn nó, assignee, nhãn và trạng thái mở/đóng. Khi hoàn tất, ghi kết quả kiểm chứng vào comment. |
| `.agent/tasks/<task-id>/PLAN.md` | Kế hoạch triển khai đã duyệt, phạm vi được phép, các mốc và cách kiểm chứng. Dẫn số issue để tra đặc tả trên GitHub. Dùng cùng một mã task cho cả hai công cụ. |
| `.agent/tasks/<task-id>/PROGRESS.md` | Tiến độ tại từng mốc và trước khi đổi phiên. Ghi ticket đang xử lý, phần đã làm hoặc còn dở, lệnh kiểm tra và kết quả, quyết định còn chờ và bước tiếp theo. |

GitHub Issues của `TruongDinh123/ai-chatbot-platform` là nơi tra trạng thái ticket chung cho Codex và Antigravity. Hai file trong checkout giúp agent khôi phục công việc cục bộ, kể cả những thay đổi chưa commit. Chỉ ghi lên GitHub trong phạm vi người dùng đã cho phép. [Quy ước issue tracker](issue-tracker.md)

## Từ yêu cầu đến nghiệm thu

1. **Chốt đặc tả.** Khảo sát code liên quan và dùng Graphify theo hướng dẫn dự án. Thống nhất hành vi mong muốn, phạm vi và cách người dùng kiểm tra kết quả. Có thể dùng `to-spec` để soạn đặc tả cho issue cha.
2. **Chia ticket.** Với `to-tickets`, đề xuất các phần có thể chạy thử hoặc kiểm chứng riêng. Người dùng duyệt cách chia và các quan hệ phụ thuộc. Khi được phép tạo issue, tạo ticket chặn trước, liên kết các ticket với issue cha bằng sub-issues và ghi quan hệ chặn bằng issue dependencies.
3. **Chọn việc để triển khai.** Ghi kế hoạch đã duyệt vào `PLAN.md`. Trước khi bắt đầu một ticket, đọc issue, comment và assignee, kiểm tra tất cả blocker đã đóng. Nhãn `ready-for-agent` cho biết đặc tả đã đủ rõ. Dùng `implement` cho một ticket hoặc `implement-spec` khi được yêu cầu điều phối cả spec. Chỉ phân công song song khi kế hoạch đã duyệt cho phép và phạm vi sửa của từng agent đã rõ. [Quy ước gọi skill](skill-runtime.md)
4. **Kiểm chứng và đóng việc.** Đối chiếu từng ticket với tiêu chí chấp nhận, chạy các kiểm tra áp dụng và ghi kết quả vào `PROGRESS.md`. Khi được phép, đăng kết quả rồi đóng ticket trên GitHub. Trước khi đóng issue cha, kiểm tra hành vi tích hợp theo tiêu chí của toàn tính năng. [Các kiểm tra của dự án](../../AGENTS.md)

Ví dụ, với tính năng *tìm và lọc workspace*, ticket A cho phép tìm theo tên, ticket B cho phép lọc theo trạng thái, ticket C kết hợp cả hai. A và B có thể bắt đầu độc lập. C chờ A và B đóng. Khi nghiệm thu C, nhập từ khóa và chọn trạng thái cùng lúc để kiểm tra danh sách chỉ còn các workspace thỏa cả hai điều kiện.

## Bàn giao giữa Codex và Antigravity

**Agent bàn giao** cập nhật `PROGRESS.md` trước khi dừng. Ghi rõ checkout/worktree và branch đang dùng, số issue cha và ticket hiện tại, file còn sửa dở, kiểm tra đã chạy hoặc còn thiếu, blocker và hành động kế tiếp. Trong lời bàn giao, đưa số issue cha, đường dẫn thư mục task và checkout để người nhận mở đúng bản làm việc.

**Agent tiếp nhận** mở checkout đó, đọc `AGENTS.md`, `PLAN.md` và mục mới nhất trong `PROGRESS.md`. Đọc lại issue cha, ticket hiện tại và blocker trên GitHub. Đối chiếu với `git status`, diff và các file mới được nhắc đến trước khi sửa tiếp. Nếu dùng máy hoặc checkout khác, xác nhận có đủ file task và thay đổi đang dở. Khi thiếu, yêu cầu bàn giao phần còn thiếu qua cách người dùng cho phép.

Ví dụ dưới đây dùng số issue minh họa cho một phiên bàn giao từ Codex sang Antigravity. Khi đổi theo chiều ngược lại, cả hai dùng cùng quy trình.

> Tiếp tục issue cha #100 trong checkout `E:\ai-chatbot-platform`. Đọc `.agent/tasks/workspace-search/PROGRESS.md`. Ticket #101 đã đóng. Ticket #102 đã có thay đổi cục bộ nhưng chưa chạy build. Bước tiếp theo là kiểm tra diff của #102 và chạy `npm run build`. Ticket #103 còn chờ #102.
