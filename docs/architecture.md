# Luồng dữ liệu

- dashboard/server.py phục vụ index.html và hai tài nguyên trong static/. Dashboard dùng trực tiếp process/tiki_settings.py và process/tiki_live.py. API điều khiển gọi process/tiki_control.py qua .venv.
- tiki-watch.timer chạy mỗi phút. tiki-watch.service kiểm tra ổ đĩa, cờ paused và dấu hoàn tất. tiki-extract@v1.service và tiki-extract@v2.service dùng cùng mã trong process/.
- extract_split.py chia vị trí lẻ cho V1 và chẵn cho V2. Khi có output/checkpoints/handoff.json, V1 nhận thêm các ID chẵn trong danh sách chuyển giao, V2 loại đúng các ID này. Hai bên bỏ qua ID đã chốt ở cả hai checkpoint. Giữ nguyên thứ tự CSV, danh sách chuyển giao và sao lưu chúng cùng checkpoint. Không thay đổi danh sách khi đang chạy. Không cộng checkpoint gốc hoặc JSON cũ vào hai nguồn.
- extract_data_from_id.py chuẩn hóa sáu trường. SQLite commit sau 100 kết quả, khi đủ file hoặc lúc dừng có kiểm soát. Mỗi phần JSON chứa 1.000 sản phẩm thành công, phần lẻ được xuất khi hết hàng đợi. Thư mục products/ của từng nguồn có tên file trùng nhau nên luôn giữ tiền tố v1 hoặc v2.
- Trên SSD, output/checkpoints/{v1,v2}/checkpoint.sqlite3 cùng WAL là nguồn tiến độ. Thư mục gốc còn có .ready và checkpoint gộp lịch sử. Ổ /mnt/tiki/Project_2/output/{v1,v2}/ chứa products/, errors.csv và http-errors.jsonl. Các SQLite cũ trên ổ ngoài không đại diện tiến độ hiện tại.
- Trạng thái vận hành ở ~/.local/state/project2-tiki/. Nhật ký tạm 100 lượt trong XDG_RUNTIME_DIR/project2-tiki. /live đọc nhật ký và trạng thái file mỗi giây. /api đọc SQLite, systemd và log theo chu kỳ dashboard.
