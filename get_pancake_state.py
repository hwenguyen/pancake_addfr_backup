import subprocess
import os
import sys
import time

def save_state():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("❌ Chưa cài đặt Playwright. Đang tự động cài đặt...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "playwright"])
        subprocess.check_call([sys.executable, "-m", "playwright", "install", "chromium"])
        from playwright.sync_api import sync_playwright

    print("=" * 60)
    print("🚀 CÔNG CỤ LẤY LẠI PHIÊN ĐĂNG NHẬP PANCAKE (PANCAKE_STATE.JSON)")
    print("=" * 60)
    print("1. Trình duyệt Chrome sẽ được mở ra.")
    print("2. Bạn hãy đăng nhập vào Pancake (bằng Facebook / Tài khoản Pancake).")
    print("3. Sau khi vào được trang quản lý Pancake (Dashboard), quay lại đây bấm ENTER.")
    print("=" * 60)

    output_file = os.path.join(os.path.dirname(__file__), "pancake_state.json")

    with sync_playwright() as p:
        # Mở trình duyệt có giao diện
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()

        page.goto("https://pages.fm/")

        print("\n⏳ Đang đợi bạn đăng nhập trên trình duyệt...")
        input("👉 Sau khi đăng nhập thành công vào Pancake, nhấn [ENTER] tại đây để lưu: ")

        # Lưu storage state
        context.storage_state(path=output_file)
        browser.close()

    print(f"\n🎉 THÀNH CÔNG! Đã lưu file phiên đăng nhập tại: {output_file}")
    
    # Đọc và tự động copy vào Clipboard trên Windows
    try:
        with open(output_file, "r", encoding="utf-8") as f:
            content = f.read()
        
        # Dùng clip.exe có sẵn trên Windows
        process = subprocess.Popen(["clip"], stdin=subprocess.PIPE, shell=True)
        process.communicate(content.encode("utf-8"))
        print("📋 ĐÃ TỰ ĐỘNG SAO CHÉP TOÀN BỘ NỘI DUNG VÀO BỘ NHỚ TẠM (CLIPBOARD)!")
    except Exception as e:
        print(f"⚠️ Không thể tự động copy: {e}")

    print("\n👉 CÁC BƯỚC TIẾP THEO:")
    print("1. Vào GitHub repo: https://github.com/hwenguyen/pancake_addfr_backup/settings/secrets/actions")
    print("2. Tìm secret 'PANCAKE_STATE' -> Nhấn biểu tượng cây bút (Sửa).")
    print("3. Dán (Ctrl + V) nội dung vừa copy vào ô Value.")
    print("4. Nhấn 'Update secret'. Xong!")

if __name__ == "__main__":
    save_state()
