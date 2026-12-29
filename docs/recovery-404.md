# Recovery 404 · thử nghiệm giới hạn 100 ID

Mở [Recovery 404](http://127.0.0.1:8765/recovery) từ Tiki Monitor. Màn hình có **Lưu cấu hình**, **3 chế độ cục bộ**, **Chạy Docker + Redis**, **Benchmark 4 chế độ**, **Dừng** và **Chạy mẫu thật**. Chỉ nút cuối gọi Tiki, có xác nhận riêng. Hạn mức cố định 1 lần bắt đầu mỗi giây cho từng API, tối đa 2 lượt mỗi giây cho cả hai. Mỗi API dùng chung khóa và đồng hồ monotonic cho tất cả worker. Tăng worker không tăng hạn mức. Chọn 1–4 worker cho từng API và 1–100 ID.

## Đo ngoại tuyến ngày 29/12/2026

Một lượt mỗi chế độ trên cùng mẫu 100 ID, cùng phân công và thời gian chờ. Một worker luân phiên hai hàng đợi khi chạy tuần tự. Với threads/processes mỗi API có hai worker. Không có request Tiki trong benchmark. Thời gian gồm khởi tạo, chờ cấp lượt, mô phỏng, ghi tiến độ và đóng pool.

| Chế độ | ID | Giây | ID/s | P95 ms | CPU giây | RSS MiB | Khoảng nhỏ nhất cùng API |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sequential | 100 | 53,863 | 1,857 | 471,7 | 0,070 | 33,9 | 1,00006 s |
| Multithreading | 100 | 53,197 | 1,880 | 471,7 | 0,114 | 34,1 | 1,00004 s |
| Multiprocessing | 100 | 53,314 | 1,876 | 471,7 | 0,518 | 115,1 | 1,00005 s |

Cả ba lượt đủ cùng 100 ID duy nhất. V1 nhận 54, V2 nhận 46. Với trần đã chọn, riêng 54 lượt của V1 cần ít nhất 53 giây giữa lượt đầu và cuối. Multithreading tiết kiệm 0,666 giây so với tuần tự. Chênh lệch nhỏ, một lần đo chưa đủ để kết luận về hiệu năng trên mạng thật. RSS cộng bộ nhớ của tiến trình cha và con tại các mốc nhận kết quả, có thể đếm lại trang chia sẻ. P95 đo thời gian mô phỏng sau cấp lượt.

## Phương pháp và dữ liệu

- adapters/outbound/recovery_sample.py mở hai SQLite mode=ro, kiểm tra ID không trùng. Seed 404 lấy 54 ID có nguồn V2, 44 có nguồn V1 và 2 thiếu nguồn. Mỗi ID đã biết nguồn được giao API còn lại, nhóm thiếu nguồn giao V2.
- Từ http-errors.jsonl lấy 116.379 mốc độ trễ HTTP 404 của V1 và 140.017 của V2. Chia thành 54 và 46 khoảng phân vị tương ứng, lấy trung điểm mỗi khoảng rồi trộn cố định. Đây là tái hiện phân bố độ trễ, không phải đo phản hồi mới theo ID. Không mô phỏng parse sản phẩm, retry, lỗi liên kết hoặc tỷ lệ khôi phục.
- application/recovery.py điều phối công việc hữu hạn qua callable nhận task và callable ghi kết quả. bootstrap/recovery.py là đầu vào tiến trình con và giữ khóa một tác vụ. adapters/inbound/recovery_web.py kiểm tra cấu hình và trạng thái. adapters/outbound/recovery_live.py dùng client Tiki, một writer SQLite riêng và thông báo khi gặp 403.
- output/recovery404/ nằm ngoài Git. sample.json cố định cho mọi chế độ. benchmark.json lưu lượt so sánh gần nhất. Các tệp sequential.json, threads.json, processes.json là dữ liệu theo ID. Không trộn chúng với log cào thật. Nếu cần tạo lại trên máy mới, tạo thư mục output/recovery404 và chạy từ gốc dự án `.venv/bin/python -B -m tiki_pipeline.adapters.outbound.recovery_sample "$PWD" /mnt/tiki/Project_2/output "$PWD/output/recovery404/sample.json"`. Công cụ từ chối ghi đè mẫu đã tồn tại.
- Chạy thật chỉ mở khi hai dịch vụ chính inactive và có cờ paused. Kết quả ở pilot.sqlite3, không ghi vào checkpoint chính. Chỉ nhận 200 nếu crawler xác thực đúng ID và xử lý payload thành công. Dừng cấp việc khi gặp 401/403/429 hoặc trang kiểm tra HTML. Yêu cầu đang gửi có thể hoàn tất. Khi tiếp tục, bỏ qua ID đã ghi trong result kể cả nhóm cần kiểm tra, không tự lặp lại lỗi. Nếu tiến trình chết trước commit, request có thể lặp. Không tự khởi chạy, không có lệnh chạy toàn bộ.
- tests/test_recovery.py kiểm tra giới hạn, ba chế độ, dừng, thông báo mô phỏng và resume. tests/test_recovery_web.py kiểm tra trình duyệt với máy chủ tạm. Dùng Python trong .venv và Playwright.

[Xem cấu trúc cụm Redis và kết quả so sánh 4 chế độ](distributed.md).
