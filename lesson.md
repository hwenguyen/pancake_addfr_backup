# Lesson Learned & Project Memory

## Conventions
- **Runtime**: Python 3.10+ calling Pancake internal HTTP API (`requests`) on GitHub Actions (`.github/workflows/main.yml`); Playwright chỉ còn dùng ở `get_pancake_state.py` chạy local để lấy `pancake_state.json`.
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
- [bot/pancake-internal-api] Chuyển toàn bộ luồng bot từ click UI Playwright sang gọi trực tiếp REST API nội bộ `https://pancake.vn/api/v1` với query `?access_token=<jwt>` trích từ cookie `jwt` trong `pancake_state.json` (không đổi định dạng Secret `PANCAKE_STATE`). Các endpoint chính: `GET /pages`, `GET /pages/{page_id}/settings`, `GET /personal_zalo/{page_id}/search_zalo_users?phone_number=+84...`, `POST /personal_zalo/{page_id}/send_request_friend`, `GET /pages/{page_id}/conversations/pzl_u_{page_num}_{uid}?personal_zalo_check_conv_existed=true`, `POST /pages/{page_id}/customers/{customer_id}/notes`, `POST /pages/{page_id}/conversations/{conv_id}/messages`, `POST /pages/{page_id}/conversations/{conv_id}/toggle_tag`.
- [bot/ui-selector-trap] Trước đây dùng `page.locator('.item-actions button, button').filter(has_text="Nhắn tin").first` cùng `click(force=True)` nên CSS union khớp nhầm nút `Nhắn tin` sớm hơn trong DOM, không mở được hội thoại và làm timeout hàng loạt ở Ghi chú/Nhắn tin/Gắn thẻ. Tránh tuyệt đối union selector rộng kèm `.first` và `force=True`.
- [bot/api-gotchas] API nội bộ Pancake trả HTTP 200 với `{"success": false, "error_code": 102}` khi `jwt` hết hạn (không phải lúc nào cũng 401), trả HTTP 429 khi gọi dồn dập (chỉ init `/pages` + `/settings` 1 lần mỗi lượt chạy), và cần bù số `0` đầu cho SĐT VN 9 chữ số bị Google Sheet cắt (ví dụ `364235144` → `0364235144` / `+84364235144`).
