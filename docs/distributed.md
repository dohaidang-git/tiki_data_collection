# Distributed Processing · thử nghiệm Recovery 404

[Dashboard](http://127.0.0.1:8765/recovery) có ba lựa chọn đo. **Benchmark 4 chế độ** chạy lần lượt tuần tự, đa luồng, đa tiến trình, Docker + Redis. **3 chế độ cục bộ** giữ phép đo cũ. **Chạy Docker + Redis** chỉ đo cụm và dùng số ID trong cấu hình. Bảng so sánh ẩn dòng Docker khi hai mẫu khác kích thước. Chế độ Docker chỉ chạy mô phỏng, tối đa 100 ID.

## Môi trường

Docker Compose chạy ba container worker Python 3.13 và một container Redis 7 riêng trên cùng máy Linux. Không mở cổng. Mạng internal chỉ phục vụ lab. Worker chạy bằng user không đặc quyền, không mount dữ liệu gốc hay Docker socket. Chỉ tài khoản chạy dashboard cần quyền Docker. Không cấp thêm quyền cho dịch vụ công khai.

Từ thư mục Project_2, chuẩn bị image trên máy mới hoặc khi sửa lab.py.

```bash
docker compose -f deploy/recovery/compose.yaml pull broker
docker compose -f deploy/recovery/compose.yaml build worker
```

Chuẩn bị sample.json theo [hướng dẫn Recovery](recovery-404.md). Dashboard khởi chạy một project Compose có tên riêng mỗi lần đo và tự gọi down khi hoàn tất hoặc bấm Dừng. Nếu máy bị tắt cưỡng bức, kiểm tra docker compose ls trước khi xử lý cụm còn sót. Không dùng down cho project khác.

## Luồng xử lý

1. bootstrap/recovery.py giữ khóa tác vụ và chọn cùng tiền tố của mẫu cố định cho mọi executor.
2. adapters/outbound/distributed.py khởi tạo cụm. Điều phối viên chạy trong một tiến trình bổ sung bên trong container worker số 1. Redis nhận công việc từ hai hàng chờ V1/V2. Mỗi API chỉ được cấp ID tiếp theo sau khi worker xác nhận đã bắt đầu ID trước ít nhất một giây.
3. Worker lấy việc bằng BLPOP, chờ theo độ trễ mô phỏng rồi gửi kết quả về Redis. Coordinator kiểm tra danh sách ID, API, mã worker và khoảng cách giữa các lượt trước khi công bố distributed.json bằng thay file nguyên tử.
4. Ba worker cùng lấy việc nên số ID mỗi worker có thể lệch. Nếu worker mất sau lúc nhận việc, hết thời gian chờ sẽ hủy lượt đo. Redis tạm thời không có lưu bền hay cấp lại việc. Chạy lại benchmark nếu cần. Dữ liệu thật không đi qua lab.

## Kết quả mẫu ngày 29/12/2026

Cùng 100 ID, 54 lượt V1 và 46 lượt V2. Ba mốc cục bộ lấy từ benchmark gốc. Đo một lượt Docker với cùng ID và độ trễ được gán. Cột thời gian Docker tính từ khi ba worker sẵn sàng tới khi nhận đủ kết quả. Thời gian cục bộ gồm cả khởi tạo pool.

| Chế độ | Giây | ID/s | P95 ms | CPU giây | RSS MiB |
|---|---:|---:|---:|---:|---:|
| Sequential | 53,863 | 1,857 | 471,7 | 0,070 | 33,9 |
| Multithreading | 53,197 | 1,880 | 471,7 | 0,114 | 34,1 |
| Multiprocessing | 53,314 | 1,876 | 471,7 | 0,518 | 115,1 |
| Distributed | 53,230 | 1,879 | 471,9 | 0,617 | 116,2 |

Cụm cần 3,221 giây để sẵn sàng khi image có sẵn. Tổng tới kết quả cuối 56,451 giây, chưa tính thu dọn. Ba worker nhận 43, 10 và 47 ID. Khoảng cách nhỏ nhất giữa hai lượt cùng API là 1,00054 giây. Với 54 lượt V1 và giới hạn 1 lần/giây, thời gian giữa lần đầu và lần cuối tối thiểu là 53 giây. Chênh lệch 33 ms với đa luồng chưa đủ để kết luận ưu thế hiệu suất.

CPU và RSS Docker lấy mẫu trong ba worker, điều phối viên trong cụm và Redis, loại trừ daemon Docker và trình gọi trên host. Bộ nhớ dùng chung có thể được tính nhiều lần. P95 đo thời gian mô phỏng trong worker, không gồm chờ hàng đợi. Các con số không đo tốc độ hay tỷ lệ khôi phục từ Tiki.

## Kiểm thử

Chạy tests/test_distributed.py, tests/test_recovery.py và tests/test_recovery_web.py bằng Python trong .venv. Bài kiểm thử ngoại tuyến xác nhận từ chối kết quả thiếu, trùng, sai API, sai worker, quá tốc độ và cấu hình vượt 100 ID.
