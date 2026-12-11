# Issue tracker: GitHub

Task, spec và ticket của dự án nằm tại GitHub Issues của `TruongDinh123/ai-chatbot-platform`:
https://github.com/TruongDinh123/ai-chatbot-platform/issues

Sử dụng `gh` CLI từ thư mục repo. Luôn chỉ định `--repo TruongDinh123/ai-chatbot-platform` ở các lệnh ghi để tránh nhầm upstream hoặc repository nguồn của bộ skill.

## Xác định đúng repo và quyền thao tác

- Trước thao tác ghi đầu tiên của một phiên, chạy `gh repo view --json nameWithOwner,url,hasIssuesEnabled` và đối chiếu với repo ở trên. Nếu khác, dừng và xác minh với người dùng.
- Chỉ ghi nội dung hoặc thay đổi trạng thái khi người dùng đã cho phép đúng hành động đó. Không đưa secrets hoặc dữ liệu nội bộ lên tracker khi chưa được phép.
- Repository nguồn `mattpocock/skills` chỉ là nguồn cung cấp skill, không phải nơi tạo ticket của dự án này.

## Các thao tác thường dùng

```powershell
gh issue list --repo TruongDinh123/ai-chatbot-platform --state open --json number,title,labels,assignees
gh issue view 123 --repo TruongDinh123/ai-chatbot-platform --json number,title,body,labels,comments,state
```

Khi đã được phép tạo hoặc cập nhật nội dung nhiều dòng, viết nội dung chính xác vào file UTF-8 rồi truyền `--body-file`; giữ nguyên newline và ký tự đặc biệt.

```powershell
gh issue create --repo TruongDinh123/ai-chatbot-platform --title "Tiêu đề" --body-file path/to/issue-body.md
gh issue edit 123 --repo TruongDinh123/ai-chatbot-platform --body-file path/to/issue-body.md
gh issue comment 123 --repo TruongDinh123/ai-chatbot-platform --body-file path/to/comment.md
gh issue edit 123 --repo TruongDinh123/ai-chatbot-platform --add-label "ready-for-agent" --remove-label "needs-triage"
```

Để đóng issue, đăng giải thích theo phạm vi đã được phép rồi gọi `gh issue close`. Nếu issue đã đóng nhưng cần bổ sung giải thích, dùng `gh issue comment` riêng trước; không dựa vào `close --comment` để bảo đảm comment được ghi.

## Quan hệ và phụ thuộc giữa ticket

- Ưu tiên GitHub sub-issues cho quan hệ cha–con và native issue dependencies cho quan hệ blocking.
- Phiên bản `gh` được kiểm tra khi setup là `2.93.0`; không giả định có các flag mới của `2.94+` như `--parent`, `--blocked-by`, `--add-sub-issue`.
- Khi cần, dùng `gh api` theo API GitHub đã kiểm chứng. `sub_issue_id` và `issue_id` trong các API liên quan là database ID, không phải số `#123` hoặc `node_id`.
- Nếu endpoint hoặc quyền không khả dụng, báo rõ giới hạn và thống nhất biểu diễn `Part of #123` / `Blocked by: #456` trong body trước khi dùng thay thế. Không âm thầm đổi biểu diễn phụ thuộc.
- Chỉ xem ticket sẵn sàng khi toàn bộ blocker đã đóng; không suy ra điều này chỉ từ nhãn `ready-for-agent`.

## Pull requests as a triage surface

**PRs as a request surface: no.**

Không đưa PR bên ngoài vào hàng đợi triage trừ khi cờ trên được người dùng đổi thành `yes`. Review PR được yêu cầu riêng vẫn thực hiện theo phạm vi của yêu cầu đó. GitHub dùng chung dải số cho issue và PR; xác minh loại đối tượng khi tham chiếu `#123` chưa rõ.

## Cách hiểu chỉ dẫn của các skill

- “Publish to the issue tracker”: tạo hoặc cập nhật GitHub issue trong repo này, sau khi có quyền cho hành động tương ứng.
- “Fetch the relevant ticket”: đọc issue, comments, labels và các quan hệ liên quan trước khi làm việc.
- “Claim a ticket”: chỉ đổi assignee khi đã được phép; giữ nguyên ownership của người đang xử lý.
- Wayfinder: map và các ticket là GitHub issues; dùng các quan hệ đã nêu. Nếu cần nhãn `wayfinder:*` chưa có, đề xuất chúng trong kế hoạch tương ứng trước khi tạo.
