# AI Chatbot Platform

Nền tảng đa **Workspace** cho phép cấu hình, điều phối nhiều **Agent**, **Sub-agent** và **Workflow** độc lập cho từng phần mềm trên cùng một lõi vận hành mà không gây ảnh hưởng chéo.

## Language

### Cấu trúc Multi-Workspace

**Workspace**:
Một không gian chatbot độc lập đại diện cho một phần mềm hoặc sản phẩm cụ thể, được cô lập hoàn toàn về cấu hình, dữ liệu hội thoại, tri thức, công cụ kết nối và hạn mức vận hành.
_Avoid_: Project, Tenant, Bot

**Workspace Config**:
Bộ cấu hình khai báo hoàn chỉnh của một **Workspace**, gồm quy tắc chung, chính sách an toàn, kỹ năng, kết nối ngoài, các **Agent** và **Workflow**.
_Avoid_: Settings, Blueprint

**Draft**:
Phiên bản **Workspace Config** đang biên tập và thử nghiệm nội bộ, tách biệt khỏi phiên bản đang phục vụ người dùng cuối.
_Avoid_: Staging, Working copy

**Published**:
Phiên bản **Workspace Config** đã được xác thực và kích hoạt để phục vụ lưu lượng người dùng cuối của **Workspace**.
_Avoid_: Live, Production config

**Workspace Role**:
Vai trò quản trị gắn với từng **Workspace** nhằm ngăn người vận hành phần mềm này tác động chéo sang cấu hình của phần mềm khác.
_Avoid_: Permission, Access level

**Secret Reference**:
Tên định danh tham chiếu đến khóa bí mật của một **Workspace** (khóa mô hình AI hoặc khóa xác thực kết nối ngoài), giúp **Workspace Config** không chứa giá trị bí mật trực tiếp.
_Avoid_: API key, Credential, Token

**Knowledge Source**:
Nguồn tri thức riêng gắn với một **Workspace** (kỹ năng nội tuyến kèm bộ nhớ đệm ngữ cảnh hoặc nguồn truy xuất tri thức ngoài), cô lập hoàn toàn giữa các **Workspace**.
_Avoid_: Vector DB, Document store

**Auth Mode**:
Chính sách xác thực lưu lượng người dùng cuối được cấu hình riêng cho từng **Workspace** (nhúng công khai kiểm soát nguồn gọi, khóa ứng dụng giữa máy chủ, hoặc danh tính ủy quyền từ phần mềm chủ quản).
_Avoid_: Security level, Login type

**Version Snapshot**:
Bản chụp bất biến của **Workspace Config** được lưu lại mỗi lần phát hành, cho phép khôi phục nhanh về một trạng thái **Published** ổn định trước đó.
_Avoid_: Backup, Release tag

**Execution Guard**:
Bộ giới hạn vận hành cấu hình riêng cho từng **Workspace** (số phiên chạy đồng thời tối đa, tần suất yêu cầu và thời gian chờ) nhằm ngăn sự cố của phần mềm này ảnh hưởng đến phần mềm khác.
_Avoid_: Throttling, Limiter

### Điều phối Agent & Workflow

**Agent**:
Một thực thể AI chuyên trách trong một **Workspace**, mang vai trò, hướng dẫn, bộ kỹ năng và tập công cụ được cấp phép riêng.
_Avoid_: Bot, Assistant

**Sub-agent**:
Một **Agent** được **Agent** khác trong cùng **Workspace** điều phối bằng cách chuyển giao quyền xử lý hội thoại hoặc gọi như một công cụ con để lấy kết quả tổng hợp.
_Avoid_: Child bot, Helper

**Workflow**:
Đồ thị điều phối gốc duy nhất của một **Workspace**, quy định thứ tự, nhánh điều kiện và cách phối hợp giữa các **Agent** và bước xử lý xác định.
_Avoid_: Pipeline, Chain, Flow

**Workflow Node**:
Một đỉnh xử lý trong đồ thị **Workflow**, thuộc một trong bốn loại: **Agent**, bộ rẽ nhánh điều kiện, công cụ được cấp phép, hoặc điểm hợp nhất nhánh song song.
_Avoid_: Step, Block, Stage
