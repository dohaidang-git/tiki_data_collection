# Vận hành trên Linux

## Hai chế độ chạy

Để thử nghiệm, dùng các lệnh có --output trong [README](../README.md). Chế độ này lưu checkpoint cùng thư mục đầu ra và không cần systemd. Chế độ quản lý bên dưới dành cho một máy Linux có systemd user và ổ dữ liệu riêng.

## Chuẩn bị chế độ quản lý

Các đường dẫn mẫu của bản công khai là ~/tiki_data_collection cho mã và /mnt/tiki cho điểm gắn ổ. Nếu dùng vị trí khác, điều chỉnh đồng bộ mã, script và unit trước khi cài. Không cài đè lên các unit Tiki đang vận hành.

1. Tạo .venv và cài requirements.txt như trong README. Đặt đầu vào ở datasources/products-*.csv. Hai bên phải đọc cùng danh sách theo tên file và thứ tự dòng.
2. Xác nhận ổ được gắn và ghi được tại /mnt/tiki. Đầu ra ở /mnt/tiki/Project_2/output/{v1,v2}. Checkpoint trên máy ở output/checkpoints/{v1,v2}.
3. Chỉ với bộ dữ liệu mới và thư mục đầu ra trống, tạo thư mục output/checkpoints và tệp trống output/checkpoints/.ready. Khi khôi phục, dùng bản sao đầy đủ có sẵn, gồm cả handoff.json nếu đã chia lại việc.
4. Đặt cấu hình ở ~/.local/state/project2-tiki/settings.json theo [mẫu](../config/settings.example.json). Nếu dùng cảnh báo Discord, cấu hình webhook riêng trong ~/.config/project_2_tiki/webhook với quyền chỉ chủ sở hữu đọc. Không đưa webhook vào Git. Tệp .env.example chỉ minh họa tên biến, ứng dụng không tự nạp .env.
5. Kiểm tra unit bằng bash scripts/install.sh --check. Lệnh bash scripts/install.sh --install cài các unit và bật dashboard. Khi đã sẵn sàng gọi API, dùng systemctl --user enable --now tiki-watch.timer để bật lịch giám sát. Nút Chạy tiếp cũng khởi động timer. Cần có checkpoint của cả hai bộ cào để dashboard đọc đủ số liệu.

## Theo dõi và sao lưu

Mở [dashboard trên máy chạy dự án](http://127.0.0.1:8765). Dịch vụ dành cho máy cá nhân, không mở cổng ra mạng. Khi nhận 403, giữ trạng thái dừng và kiểm tra quyền truy cập. Chọn tạm dừng và chờ cả hai writer thoát trước khi sao lưu.

```bash
python3 scripts/health_check.py
journalctl --user -u 'tiki-extract@*' -n 30
python3 scripts/backup.py
python3 scripts/verify_data.py
```

Bản sao SQLite, trạng thái và unit được lưu theo thời điểm trong ~/.local/share/project2-backups. Sao lưu CSV, JSON và log riêng. Không chép riêng file SQLite khi còn WAL. Không dùng bản sao cũ để ghi đè dữ liệu đang chạy.

## Kiểm thử

Các test Python chạy độc lập. test_resume.py nhận đường dẫn tới thư mục bản sao và cần CSV tương ứng. test_buttons.py dùng máy chủ giả lập. verify.py cần dashboard đang hoạt động và có dữ liệu log. Hai bài giao diện cần Playwright theo tests/requirements.txt và Chromium.
