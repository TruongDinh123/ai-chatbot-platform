# Domain docs

## Bố cục single-context

Dùng `GLOSSARY.md` ở repo root cho thuật ngữ chung và `docs/adr/` cho quyết định kiến trúc. Các thành phần `adk-core`, `runtime-api`, `admin-studio`, `chat-widget`, `mcp-connectors` hiện thuộc cùng platform; không tự suy ra nhiều bounded context từ số lượng package.

## Trước khi khảo sát code

1. Đọc `AGENTS.md` để nắm kiến trúc, boundaries và verification gates của dự án.
2. Nếu `GLOSSARY.md` tồn tại, đọc các thuật ngữ liên quan.
3. Nếu `docs/adr/` tồn tại, đọc các ADR liên quan đến vùng đang làm việc.

Nếu glossary hoặc ADR chưa tồn tại, tiếp tục công việc; không tạo file rỗng hoặc tự bịa quyết định. Chỉ tạo khi thuật ngữ hay quyết định đã được xác minh và việc lưu lại phù hợp với phạm vi được phép. Skill `domain-modeling` hỗ trợ bước này.

## Tính nhất quán

- Dùng từ vựng trong glossary khi đặt tên trong spec, issue, test hoặc đề xuất refactor.
- Khi tài liệu và code hiện tại mâu thuẫn, nêu bằng chứng và xác minh hành vi mong muốn; không lấy tài liệu cũ làm căn cứ ghi đè quyết định mới.
- Nếu đề xuất mâu thuẫn với ADR, chỉ rõ ADR và lý do cần xem xét lại; không âm thầm thay thế quyết định.
- Chỉ chuyển sang multi-context và tạo `GLOSSARY-MAP.md` khi có bằng chứng về bounded contexts riêng và được duyệt thay đổi bố cục.
