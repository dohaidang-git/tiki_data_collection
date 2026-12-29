# Đo ảnh hưởng của độ trễ tới số worker

[Trang so sánh](http://127.0.0.1:8765/recovery#latency-test) hiển thị kết quả thí nghiệm ngoại tuyến riêng. Thí nghiệm không sử dụng VPN, không đo máy chủ VPN, không kết nối Tiki và không cấp quyền truy cập Docker cho container.

## Thiết kế

- Ba container Docker chạy độc lập, mỗi container nhận một vCPU, 96 MiB RAM, filesystem chỉ đọc và không có mạng. Cả ba cùng thử một tập 100 mẫu, chỉ gồm nhãn hàng chờ và độ trễ. Không chuyển ID sản phẩm vào container.
- Mỗi container thử lần lượt 1, 2 và 3 luồng chung cho hai hàng chờ giả lập. Tốc độ bắt đầu trên mỗi hàng chờ tối đa một lượt mỗi giây. 54 tác vụ ở hàng thứ nhất, 46 ở hàng thứ hai. Tổng cộng chín lượt đo độc lập, mỗi lượt 100 tác vụ. Khác với benchmark cụm Redis chia 100 tác vụ giữa ba worker.
- Mỗi tác vụ chờ bằng time.sleep theo độ trễ lịch sử cộng một hằng số tùy node. Mức cộng thêm 0 ms vẫn có độ trễ gốc. Thời gian đo gồm tạo và đóng thread pool, không tính khởi động Docker. P95 là phân vị 95 của thời gian tác vụ sau khi nhận lượt, không phải ping.
- Xét riêng từng node, lấy số worker ít nhất đạt thời gian trong khoảng 2% so với cấu hình nhanh nhất. Đây là lựa chọn để so sánh, không tự áp dụng cho các bộ cào. Mỗi cấu hình đo một lần, không đủ để kết luận về độ ổn định. Không có phép đo tốc độ tải, DNS, TLS, jitter hay mất gói qua mạng thật.

## Tệp và kiểm tra

deploy/recovery/node_benchmark.py dùng image project2-recovery-worker:local và mẫu hiện có output/recovery404/sample.json. Chạy từ thư mục Project_2 bằng .venv/bin/python -B deploy/recovery/node_benchmark.py. Kết quả ghi riêng tại output/recovery404/node-benchmark.json sau khi kiểm tra đủ 100 tác vụ và khoảng cách giữa các lượt. Docker tự thu dọn container. Không thay thông số Redis, checkpoint, cờ hệ thống hay báo cáo 600K.

Adapter tiki_pipeline/adapters/inbound/recovery_web.py chỉ đọc snapshot. Các tệp dashboard/recovery.html và dashboard/static/{js/recovery.js,css/recovery.css} hiển thị bảng. tests/test_node_lab.py kiểm tra cờ cách ly mạng, quy tắc chọn worker và lưu kết quả độc lập.

## Kết quả tại 2026-12-29T19:03:55+07:00

| Độ trễ thêm | 1 worker | 2 worker | 3 worker | Gợi ý |
|---|---:|---:|---:|---:|
| +0 ms | 53.855 s | 53.204 s | 53.205 s | 1 |
| +150 ms | 55.371 s | 53.354 s | 53.352 s | 2 |
| +500 ms | 73.583 s | 53.706 s | 53.702 s | 2 |
