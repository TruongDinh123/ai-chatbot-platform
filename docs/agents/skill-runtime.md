# Matt Pocock Skills — Codex và Antigravity

## Nguồn chung

- Hướng dẫn dự án: `AGENTS.md`.
- Tracker và nhãn: `docs/agents/issue-tracker.md`, `docs/agents/triage-labels.md`.
- Thuật ngữ và ADR: `docs/agents/domain.md`.
- Bộ skill được thiết lập: `mattpocock/skills`, phiên bản `1.3.2`, 27 skill theo manifest plugin chính thức. Không thêm nhóm `in-progress` hoặc `misc` ngoài manifest.

## Codex

Dùng plugin `mattpocock-skills` đã cài. Chọn skill từ danh sách plugin, ví dụ `mattpocock-skills:ask-matt`, `mattpocock-skills:tdd`, `mattpocock-skills:code-review` hoặc `mattpocock-skills:setup-matt-pocock-skills`.

Mở Codex tại repo root để đọc `AGENTS.md`. Trên máy mới cần cài plugin riêng; các file cấu hình của repo không tự cài plugin Codex. Không sửa trực tiếp plugin cache.

## Antigravity

27 skill cùng phiên bản được đặt tại `.agent/skills/<name>/SKILL.md`, kèm đầy đủ tài nguyên tương đối mà skill sử dụng. Antigravity hỗ trợ đường dẫn `.agent/skills/` để tương thích; lựa chọn này giữ riêng nguồn skill của Antigravity với plugin Codex hiện có.

Mở workspace tại repo root. Kiểm tra các skill trong Customizations của Antigravity; có thể gọi `/ask-matt`, `/grill-with-docs`, `/tdd`, `/code-review` hoặc nêu tên skill trong yêu cầu. `AGENTS.md` được Antigravity đọc trực tiếp.

## Giới hạn thực thi

- Mỗi công cụ dùng cơ chế gọi skill và tool thực sự có trong phiên. Nếu skill nhắc đến một tool riêng của host khác, dùng khả năng tương đương đã được hỗ trợ hoặc đọc file skill liên quan; không bịa rằng tool đã chạy.
- Tôn trọng `disable-model-invocation: true`: các workflow này cần người dùng gọi hoặc yêu cầu rõ ràng. Khi host không diễn giải trường này, agent vẫn phải tuân thủ giới hạn trong hướng dẫn dự án.
- Delegation chỉ được thực hiện khi nằm trong kế hoạch đã được duyệt và runtime có khả năng tương ứng. Nếu thiếu khả năng bắt buộc, báo giới hạn và xin quyết định về phương án thay thế.
- Giữ các ngưỡng approval của dự án. Chỉ dẫn “publish”, “create issue”, “commit” hoặc “push” trong một skill không phải là quyền thực hiện vô điều kiện.
- Dùng PowerShell cho thao tác trên Windows; script Bash đi kèm skill chỉ chạy khi có môi trường tương thích và phù hợp với nhiệm vụ được phép. Không tự cài dependency để làm cho script chạy.

## Nguồn gốc và cập nhật

`.agent/skills/MATTPOCOCK-SOURCE.json` ghi phiên bản, nguồn và SHA-256 của các file sao chép. `.agent/skills/LICENSE.mattpocock` chứa giấy phép MIT gốc.

Bản sao Antigravity được ghim phiên bản. Khi cập nhật, đối chiếu manifest của phiên bản mới, review thay đổi và đồng bộ có chủ đích; không tự cập nhật hoặc ghi đè skill đã chỉnh sửa. Kiểm tra lại version và hash sau cập nhật.

Tham khảo cơ chế discovery tại https://antigravity.google/docs/skills/, https://antigravity.google/docs/rules/ và https://developers.openai.com/codex/skills/.
