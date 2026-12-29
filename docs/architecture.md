# Hexagonal Architecture · Mở rộng pipeline thu thập

Mục tiêu là tái sử dụng quy tắc xử lý kết quả khi thêm nguồn, thay bộ lưu trữ hoặc đổi giao diện điều khiển. [Báo cáo hiệu năng](../reports/README.md) mô tả tập 600.000 ID.

| Vị trí trong tiki_pipeline | Trách nhiệm |
|---|---|
| domain/policy.py | Chuẩn hóa sản phẩm, quy tắc retry, kích thước lô |
| application/collect.py | Điều phối nhận kết quả, lưu tiến độ, commit và xuất lô |
| application/control.py | Điều phối tạm dừng và mở lại công việc có giới hạn |
| ports/ | Hợp đồng ProductSource, Checkpoint, Export, Notices, Progress và Control |
| adapters/inbound/ | Dashboard HTTP, lệnh systemd, watchdog và điều phối hai dịch vụ |
| adapters/outbound/ | HTTP Tiki, SQLite, CSV, JSON, Discord, cài đặt và telemetry |
| bootstrap/ | Lắp các adapter, kiểm tra tham số, khóa bộ ghi và chọn lịch chạy split, dual hoặc combined |

Các lệnh trong process/ và dashboard/server.py duy trì đường dẫn cho CLI, kiểm thử và systemd. Giao diện tĩnh nằm trong dashboard/. Khi đóng gói cần mang theo tiki_pipeline/. Dashboard dùng Python chuẩn, crawler dùng .venv.

## Ranh giới mở rộng

1. Adapter nguồn chuyển kết quả về bộ bốn ID, payload JSON hoặc None, lỗi hoặc None, nguồn. Đăng ký tại bootstrap và truyền ProductSource vào application.collect.run. Có thể kiểm tra độc lập theo tests/test_hexagon.py.
2. Tách đường dẫn và khóa theo sàn vì khóa chính SQLite hiện là ID số. Cấu hình bộ kiểm tra dữ liệu theo đặc thù từng sàn. Không dùng chung dải ID khi chưa có namespace.
3. Thay lưu trữ cần triển khai cả Checkpoint và Export, đồng thời thay phần dựng hàng đợi tại bootstrap. Truy vấn phân vùng, bộ lập lịch và truy vấn thống kê của dashboard vẫn dùng SQLite. Mỗi phân vùng có một bộ ghi. Nhiều máy cần điều phối quyền sở hữu, khóa phân tán và kiểm thử khôi phục.
4. Duy trì commit trước khi xuất, không ghi đè kết quả thành công. Không thay đổi vị trí CSV, checkpoint, WAL, SHM, handoff.json hay cờ hoàn thành. Khi sao lưu dùng SQLite backup và lưu kèm phân công cùng kỳ.

## Kiểm tra

Chạy từng tests/test_*.py với .venv/bin/python -B. test_buttons.py dùng Playwright và localhost giả lập. test_resume.py nhận thư mục snapshot chứa checkpoints/ và sao chép dữ liệu vào thư mục tạm, cần kiểm tra dung lượng trước. Không trỏ đầu ra kiểm thử vào dữ liệu thật.

## Luồng dữ liệu

- dashboard/server.py nạp adapter web. Adapter dùng tiki_settings và tiki_live trong adapters/outbound. API điều khiển gọi process/tiki_control.py qua .venv.
- tiki-watch.timer chạy mỗi phút. tiki-watch.service kiểm tra ổ đĩa, cờ paused và dấu hoàn tất. tiki-extract@v1.service và tiki-extract@v2.service dùng chung tiki_pipeline/.
- adapters/outbound/checkpoint.py chia vị trí lẻ cho V1 và chẵn cho V2. Khi có output/checkpoints/handoff.json, V1 nhận thêm các ID chẵn trong danh sách chuyển giao, V2 loại đúng các ID này. Hai bên bỏ qua ID đã chốt ở cả hai checkpoint. Giữ nguyên thứ tự CSV, danh sách chuyển giao và sao lưu chúng cùng checkpoint. Không thay đổi danh sách khi đang chạy. Không cộng checkpoint gốc hoặc JSON cũ vào hai nguồn.
- domain/policy.py chuẩn hóa sáu trường. SQLite commit sau 100 kết quả, khi đủ file hoặc lúc dừng có kiểm soát. Mỗi phần JSON chứa 1.000 sản phẩm thành công, phần lẻ được xuất khi hết hàng đợi. Thư mục products/ của từng nguồn có tên file trùng nhau nên luôn giữ tiền tố v1 hoặc v2.
- Trên SSD, output/checkpoints/{v1,v2}/checkpoint.sqlite3 cùng WAL là nguồn tiến độ. Thư mục gốc còn có .ready và checkpoint gộp lịch sử. Ổ /mnt/tiki/Project_2/output/{v1,v2}/ chứa products/, errors.csv và http-errors.jsonl. Các SQLite cũ trên ổ ngoài không đại diện tiến độ hiện tại.
- Trạng thái vận hành ở ~/.local/state/project2-tiki/. Nhật ký tạm 100 lượt trong XDG_RUNTIME_DIR/project2-tiki. /live đọc nhật ký và trạng thái file mỗi giây. /api đọc SQLite, systemd và log theo chu kỳ dashboard.
