# Lesson Learned & Project Memory

## Conventions
- **Runtime**: Python 3.10+ running Playwright (Chromium) on GitHub Actions (`.github/workflows/main.yml`).
- **Workflow Trigger**: Runs via `workflow_dispatch`, triggered automatically from Google Apps Script (`checkNewLeads`) or manually.
- **Data Source**: Google Spreadsheet tracking leads. Cột C = SĐT, Cột F = Nhu cầu, Cột G = Nguồn, Cột H = Trạng thái kết bạn.
- **Secrets Management**: `credentials.json` (Google Service Account) và `pancake_state.json` (Playwright storage state) không được commit vào git; được inject từ GitHub Secrets (`GOOGLE_CREDENTIALS`, `PANCAKE_STATE`).

## Architectural Decisions
- **Session Preservation**: Phiên đăng nhập Pancake lưu dưới dạng Playwright `storage_state` JSON. Khi hết hạn phiên (`AUTH_EXPIRED`), bot phải ngắt ngay lập tức (`return`) để tránh ghi đè lỗi sai và tiết kiệm phút chạy GitHub Actions.
- **Excluded Lead Sources (Skip Sources)**: Không gửi kết bạn tự động cho các lead thuộc nguồn dùng thử, miễn phí hoặc nhóm không có nhu cầu tư vấn trực tiếp:
  - `ezexcel-dung-thu` (và các nhánh con: `| zalo/zalo/zalo`, `| chatgpt.com`, v.v.)
  - `ezhoadon-dung-thu`
  - `hoi-vien`
  - Nguồn Học Excel: Tất cả các nguồn chứa `"học excel"`, `"hoc excel"`, `"hoc-excel"` (ví dụ: `Học Excel - tải file miễn phí`).

## Bugs & Gotchas
- **Session Expiry Loop**: Trước đây khi hết hạn phiên đăng nhập Pancake, bot trả về `False` dẫn đến retry 2 lần và đánh dấu cột Trạng thái thành "Lỗi Timeout" cho hàng loạt số. Đã fix bằng cách trả về `"AUTH_EXPIRED"` và dừng toàn bộ tiến trình ngay.
- **Case-insensitive Source Filtering**: Tên nguồn trên Google Sheet có thể viết hoa/thường hoặc kèm hậu tố khác nhau, do đó cần dùng `source.lower()` và `in source_lower` để lọc triệt để.
