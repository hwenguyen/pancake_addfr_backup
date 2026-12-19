import json
import os
import time
import gspread
import requests
from oauth2client.service_account import ServiceAccountCredentials

SCOPE = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
SHEET_URL = "https://docs.google.com/spreadsheets/d/1BTZJgFpH662ehdWVV2WafL4Cyzegu23Ueiz4fXKvfK8/edit?gid=0#gid=0"
PANCAKE_API_BASE = "https://pancake.vn/api/v1"
STATE_FILE = "pancake_state.json"

TARGET_DASHBOARD = "Eztech Consultant"
TARGET_TAG_NAME = "Web"

MESSAGE_TEMPLATES = {
    "contact-page": "Chào bạn, mình là Eztech Consultant. Mình thấy bạn để lại thông tin qua website, không biết EzTech có thể hỗ trợ gì cho bạn!",
    "report:quan-tri-pl": "Chào bạn, cảm ơn bạn đã quan tâm đến báo cáo Quản trị PL. Kết bạn với mình để nhận tư vấn file chi tiết nhé!",
    "report:cong-no-phai-thu-tr": "Chào bạn, cảm ơn bạn đã quan tâm đến báo cáo Công nợ phải thu. Kết bạn với mình để nhận tư vấn file chi tiết nhé!",
    "course:data-finance": "Chào bạn, cảm ơn bạn đã quan tâm đến khóa học Data Finance của EzTech. Mình xin phép kết bạn để gửi bạn thông tin chi tiết nhé!",
    "course:data-business": "Chào bạn, cảm ơn bạn đã quan tâm đến khóa học Data in Business của EzTech. Mình xin phép kết bạn để gửi bạn thông tin chi tiết nhé!",
    "data-talk-20": "Chào bạn, cảm ơn bạn đã đăng ký tham gia sự kiện Data Talk 20. Kết bạn với mình để nhận thông tin sự kiện nhé!",
    "service:dao-tao": "Chào bạn, cảm ơn bạn đã quan tâm đến dịch vụ đào tạo của Eztech. Mình xin phép kết bạn để gửi bạn thông tin chi tiết nhé!",
    "qua-tang-file-aio": "Chào bạn, mình là Eztech Consultant. Mình xin phép kết bạn để gửi bạn thông tin về bộ file AIO miễn phí bên mình nhé!",
    "qua-tang-prompt-ai": "Chào bạn, mình là Eztech Consultant. Mình xin phép kết bạn để gửi bạn thông tin về bộ file prompt AI miễn phí bên mình nhé!",
    "Landing khóa AI nâng cao cho Kế toán": "Chào bạn, mình là Eztech Consultant. Mình xin phép kết bạn để gửi bạn thông tin về khoá học AI dành riêng cho kế toán bên mình nhé!",
    "Landing khóa AI cơ bản cho Kế toán": "Chào bạn, mình là Eztech Consultant. Mình xin phép kết bạn để gửi bạn thông tin về khoá học AI dành riêng cho kế toán bên mình nhé!",
}
DEFAULT_MESSAGE = "Chào bạn, mình là Minh - DA consultant bên EzTech Academy, mình kết bạn để tư vấn thêm cho bạn về các khóa đào tạo mà bạn đang quan tâm, bạn accept mình nhé"

SKIP_SOURCES = [
    "ezexcel-dung-thu",
    "ezexcel-dung-thu | zalo/zalo/zalo",
    "ezhoadon-dung-thu",
    "ezexcel-dung-thu | chatgpt.com",
    "hoi-vien",
    "Học Excel - tải file miễn phí",
    "Học Excel",
    "hoc-excel",
    "học excel",
]


class PancakeAuthError(Exception):
    pass


class PancakeServerError(Exception):
    pass


def normalize_phone(raw_phone: str) -> tuple[str, str]:
    """Trả về (local_phone, intl_phone). Tự bù số 0 đầu cho SĐT VN 9 chữ số bị Sheet cắt."""
    digits = "".join(filter(str.isdigit, str(raw_phone or "")))
    if not digits:
        return "", ""
    if digits.startswith("84") and len(digits) >= 10:
        return "0" + digits[2:], "+" + digits
    if digits.startswith("0") and len(digits) >= 9:
        return digits, "+84" + digits[1:]
    if len(digits) == 9:
        return "0" + digits, "+84" + digits
    return digits, "+" + digits


def should_skip_source(source: str) -> bool:
    source_lower = source.lower()
    return (
        any(source == s or source.startswith(s) for s in SKIP_SOURCES)
        or any(source_lower.startswith(s.lower()) for s in SKIP_SOURCES)
        or "học excel" in source_lower
        or "hoc excel" in source_lower
        or "hoc-excel" in source_lower
    )


def _flatten_multipart(prefix: str, obj) -> list[tuple[str, tuple[None, str]]]:
    """Encode nested dict sang multipart form fields giống FormData của frontend Pancake."""
    fields = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            fields.extend(_flatten_multipart(f"{prefix}[{k}]", v))
    elif isinstance(obj, bool):
        fields.append((prefix, (None, "true" if obj else "false")))
    elif obj is not None:
        fields.append((prefix, (None, str(obj))))
    return fields


def load_jwt_from_state(state_file: str = STATE_FILE) -> str:
    if not os.path.exists(state_file):
        raise FileNotFoundError(
            f"Không tìm thấy file {state_file}. Vui lòng thêm secret PANCAKE_STATE trên GitHub Actions."
        )
    with open(state_file, "r", encoding="utf-8") as f:
        state = json.load(f)

    cookies = state.get("cookies", [])
    # Ưu tiên cookie jwt từ pancake.vn / pages.fm
    for preferred in ("pancake.vn", "pages.fm"):
        for c in cookies:
            if c.get("name") == "jwt" and c.get("value") and preferred in c.get("domain", ""):
                return c["value"]
    for c in cookies:
        if c.get("name") == "jwt" and c.get("value"):
            return c["value"]
    raise PancakeAuthError("Không tìm thấy cookie 'jwt' trong pancake_state.json.")


class PancakeClient:
    def __init__(self, jwt: str, dashboard_name: str = TARGET_DASHBOARD, tag_name: str = TARGET_TAG_NAME):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
        self.session.params = {"access_token": jwt}
        self.dashboard_name = dashboard_name
        self.tag_name = tag_name
        self.page_id = None
        self.web_tag = None

    def _request(self, method: str, path: str, **kwargs) -> dict:
        url = f"{PANCAKE_API_BASE}{path}"
        kwargs.setdefault("timeout", 20)
        for attempt in range(2):
            resp = self.session.request(method, url, **kwargs)
            if resp.status_code in (502, 503, 504):
                raise PancakeServerError(f"HTTP {resp.status_code} từ Pancake")
            if resp.status_code == 429 and attempt == 0:
                print("⚠️ Pancake giới hạn tốc độ (429), chờ 3s rồi thử lại...")
                time.sleep(3)
                continue
            if resp.status_code in (401, 403):
                raise PancakeAuthError(f"HTTP {resp.status_code} - phiên đăng nhập hết hạn")
            resp.raise_for_status()

            try:
                data = resp.json()
            except ValueError as e:
                if "502 Bad Gateway" in resp.text or "504 Gateway" in resp.text:
                    raise PancakeServerError("Server Pancake trả về lỗi 502/504") from e
                raise RuntimeError(f"Phản hồi không phải JSON từ {path}: {resp.text[:200]}") from e

            if isinstance(data, dict) and data.get("success") is False:
                err_code = data.get("error_code")
                msg = str(data.get("message", ""))
                if err_code == 102 or "invalid access_token" in msg.lower():
                    raise PancakeAuthError(f"Token Pancake hết hạn ({msg})")
            return data
        raise RuntimeError(f"Vượt quá số lần thử lại với {path}")

    def init(self):
        print(f"🔍 Đang kết nối Pancake API & tìm trang '{self.dashboard_name}'...")
        pages_resp = self._request("GET", "/pages", params={"version": "v1", "include_inactivated": "true"})
        activated = pages_resp.get("categorized", {}).get("activated", [])
        page_obj = next((p for p in activated if p.get("name") == self.dashboard_name), None)
        if not page_obj:
            raise RuntimeError(f"Không tìm thấy trang '{self.dashboard_name}' trong danh sách trang kích hoạt.")
        self.page_id = page_obj["id"]
        print(f"✅ Đã kết nối trang '{self.dashboard_name}' (page_id={self.page_id})")

        settings_resp = self._request(
            "GET",
            f"/pages/{self.page_id}/settings",
            params={"separate_pos": "true", "separate_qr": "true"},
        )
        tags = settings_resp.get("settings", {}).get("tags") or []
        self.web_tag = next((t for t in tags if t.get("text") == self.tag_name), None)
        if self.web_tag:
            print(f"✅ Đã tìm thấy thẻ '{self.tag_name}' (tag_id={self.web_tag['id']})")
        else:
            print(f"⚠️ Cảnh báo: Không tìm thấy thẻ '{self.tag_name}' trong cài đặt trang.")

    def search_user(self, intl_phone: str) -> dict | None:
        resp = self._request(
            "GET",
            f"/personal_zalo/{self.page_id}/search_zalo_users",
            params={"phone_number": intl_phone},
        )
        if resp.get("success") is False:
            raise RuntimeError(f"Lỗi tìm SĐT từ Pancake/Zalo: {resp}")
        users = resp.get("users") or []
        return users[0] if users else None

    def send_friend_request(self, user: dict, greeting: str) -> dict:
        fields = [
            ("user_id", (None, str(user["uid"]))),
            ("greeting", (None, greeting)),
        ] + _flatten_multipart("friend", user)
        return self._request("POST", f"/personal_zalo/{self.page_id}/send_request_friend", files=fields)

    def ensure_conversation(self, uid: str) -> dict:
        page_num = self.page_id.removeprefix("pzl_")
        conv_id = f"pzl_u_{page_num}_{uid}"
        for attempt in range(2):
            resp = self._request(
                "GET",
                f"/pages/{self.page_id}/conversations/{conv_id}",
                params={"personal_zalo_check_conv_existed": "true"},
            )
            if resp.get("success"):
                return resp
            if attempt == 0:
                time.sleep(1.5)
        return resp

    def add_note(self, customer_id: str, conv_id: str, note_content: str) -> dict:
        fields = [
            ("message", (None, note_content)),
            ("conversation_id", (None, conv_id)),
            ("images", (None, "[]")),
            ("links", (None, "[]")),
        ]
        return self._request("POST", f"/pages/{self.page_id}/customers/{customer_id}/notes", files=fields)

    def send_message(self, conv_id: str, message: str) -> dict:
        fields = [
            ("action", (None, "reply_inbox")),
            ("message", (None, message)),
            ("send_by_platform", (None, "web")),
        ]
        return self._request("POST", f"/pages/{self.page_id}/conversations/{conv_id}/messages", files=fields)

    def add_tag(self, conv_id: str, existing_tags: list) -> dict | None:
        if not self.web_tag:
            return None
        existing_ids = {t["id"] if isinstance(t, dict) else t for t in (existing_tags or [])}
        if self.web_tag["id"] in existing_ids:
            return {"already_tagged": True, "success": True}
        fields = [
            ("tag_id", (None, str(self.web_tag["id"]))),
            ("value", (None, "1")),
            ("psid", (None, "undefined")),
        ] + _flatten_multipart("tag", self.web_tag)
        return self._request("POST", f"/pages/{self.page_id}/conversations/{conv_id}/toggle_tag", files=fields)


def process_via_pancake(client: PancakeClient, local_phone: str, intl_phone: str, source: str, nhu_cau: str):
    message = MESSAGE_TEMPLATES.get(source, DEFAULT_MESSAGE)
    print(f"🚀 Bắt đầu xử lý API Pancake với SĐT: {local_phone} ({intl_phone}) | Nguồn: {source}")

    try:
        # 1. Tìm SĐT trên Zalo cá nhân
        user = client.search_user(intl_phone)
        if not user:
            print(f"❌ Không tìm thấy SĐT {local_phone} ({intl_phone}) trên Zalo.")
            return "NOT_FOUND"

        uid = str(user["uid"])
        display_name = user.get("display_name") or user.get("zalo_name") or uid
        print(f"🔎 Tìm thấy Zalo: '{display_name}' (uid={uid})")

        # 2. Gửi lời mời kết bạn
        fr_resp = client.send_friend_request(user, message)
        fr_data = fr_resp.get("data") or {}
        if fr_resp.get("success") and fr_data.get("success") is True:
            print(f"✅ Đã gửi kết bạn thành công tới {local_phone} bằng kịch bản: '{message}'")
        elif fr_data.get("reason") == "is_friend":
            print(f"ℹ️ SĐT {local_phone} đã là bạn bè từ trước, tiếp tục ghi chú / nhắn tin / gắn thẻ...")
        else:
            print(f"ℹ️ Phản hồi gửi kết bạn cho {local_phone}: {fr_resp}")

        # 3. Lấy / khởi tạo hội thoại & customer_id
        conv = client.ensure_conversation(uid)
        if not conv.get("success"):
            print(f"⚠️ Cảnh báo: Không mở được hội thoại cho {local_phone}: {conv}")
            return True

        conv_id = conv["id"]
        customers = conv.get("customers") or []
        customer_id = customers[0]["id"] if customers else None

        # 4. Thêm ghi chú khách hàng
        note_content = f"Nguồn: {source} | Nhu cầu: {nhu_cau}"
        if customer_id:
            try:
                note_resp = client.add_note(customer_id, conv_id, note_content)
                if note_resp.get("success"):
                    print(f"✅ Đã gửi ghi chú thành công: '{note_content}'")
                else:
                    print(f"⚠️ Cảnh báo: Ghi chú trả về thất bại: {note_resp}")
            except Exception as e:
                print(f"⚠️ Cảnh báo: Lỗi khi điền ghi chú: {e}")
        else:
            print("⚠️ Cảnh báo: Hội thoại chưa có customer_id nên bỏ qua ghi chú.")

        # 5. Gửi tin nhắn chào hỏi
        try:
            msg_resp = client.send_message(conv_id, message)
            if msg_resp.get("success"):
                print(f"✅ Đã gửi tin nhắn chào hỏi thành công: '{message}'")
            else:
                print(f"⚠️ Cảnh báo: Gửi tin nhắn trả về thất bại: {msg_resp}")
        except Exception as e:
            print(f"⚠️ Cảnh báo: Lỗi khi nhắn tin: {e}")

        # 6. Gắn thẻ 'Web'
        try:
            tag_resp = client.add_tag(conv_id, conv.get("tags") or [])
            if tag_resp is None:
                print(f"⚠️ Cảnh báo: Bỏ qua gắn thẻ vì chưa cấu hình thẻ '{TARGET_TAG_NAME}'.")
            elif tag_resp.get("already_tagged"):
                print(f"ℹ️ Hội thoại đã có sẵn thẻ '{TARGET_TAG_NAME}'.")
            elif tag_resp.get("success"):
                print(f"✅ Đã gắn thẻ '{TARGET_TAG_NAME}' thành công.")
            else:
                print(f"⚠️ Cảnh báo: Gắn thẻ trả về thất bại: {tag_resp}")
        except Exception as e:
            print(f"⚠️ Cảnh báo: Lỗi khi gắn thẻ: {e}")

        return True

    except PancakeAuthError as e:
        print(f"❌ Lỗi xác thực Pancake: {e}")
        return "AUTH_EXPIRED"
    except PancakeServerError as e:
        print(f"❌ Lỗi server Pancake: {e}")
        return "SERVER_ERROR"
    except Exception as e:
        print(f"❌ Xảy ra lỗi khi xử lý SĐT {local_phone}: {e}")
        return False


def main():
    print("⏳ Đang kiểm tra Google Sheet lấy dữ liệu mới...")
    creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", SCOPE)
    client_gs = gspread.authorize(creds)
    sheet = client_gs.open_by_url(SHEET_URL).sheet1

    all_values = sheet.get_all_values()
    has_new_numbers = False
    pancake_client = None

    for i in range(1, len(all_values)):
        row = all_values[i]
        while len(row) < 8:
            row.append("")

        local_phone, intl_phone = normalize_phone(row[2])
        source = row[6].strip()
        status = row[7].strip()
        nhu_cau = row[5].strip() if len(row) > 5 else ""

        if local_phone and (not status or status == "Lỗi Timeout"):
            if should_skip_source(source):
                continue

            if pancake_client is None:
                try:
                    jwt = load_jwt_from_state()
                    pancake_client = PancakeClient(jwt)
                    pancake_client.init()
                except (FileNotFoundError, PancakeAuthError) as e:
                    print(f"🛑 DỪNG TIẾN TRÌNH: {e}")
                    return
                except PancakeServerError as e:
                    print(f"🛑 Server Pancake đang gặp sự cố ({e}). Dừng đợt chạy này!")
                    return

            has_new_numbers = True
            print(f"🔥 Phát hiện SĐT mới: {local_phone} ở dòng {i + 1} (Nguồn: {source})")

            max_retries = 2
            success = False
            for attempt in range(1, max_retries + 1):
                success = process_via_pancake(pancake_client, local_phone, intl_phone, source, nhu_cau)

                if success == "AUTH_EXPIRED":
                    print("🛑 DỪNG TIẾN TRÌNH: Phiên đăng nhập Pancake đã hết hạn! Vui lòng chạy get_pancake_state.py và cập nhật GitHub Secret PANCAKE_STATE.")
                    return

                if success == "SERVER_ERROR":
                    print("🛑 Server Pancake đang gặp sự cố (502/504). Dừng đợt chạy này để bảo vệ số phút!")
                    return

                if success is True or success == "NOT_FOUND":
                    break

                if attempt < max_retries:
                    print(f"⚠️ Pancake bị lỗi tạm thời với SĐT {local_phone} (Lần thử {attempt}/{max_retries}). Thử lại sau 5s...")
                    time.sleep(5)

            try:
                if success is True:
                    sheet.update_cell(i + 1, 8, "Đã gửi KB")
                elif success == "NOT_FOUND":
                    sheet.update_cell(i + 1, 8, "Không tìm thấy")
                else:
                    sheet.update_cell(i + 1, 8, "Lỗi Timeout")
            except Exception as e:
                print(f"⚠️ Lỗi khi cập nhật Google Sheet: {e}")

            print("⏳ Chờ 5s trước khi chạy số tiếp theo...")
            time.sleep(5)

    if not has_new_numbers:
        print("✅ Trạng thái: Tất cả các số điện thoại trong Sheet đã được xử lý.")


if __name__ == "__main__":
    main()
