# Tiki · Báo cáo 600.000 ID

Mở [index.html](index.html) ngoại tuyến hoặc đọc [report.pdf](report.pdf). Chuyển VI/EN, lọc biểu đồ theo phân vùng và chọn tích lũy, theo ngày hay tốc độ phiên cuối. Dùng phím mũi tên khi chọn biểu đồ. Nút PDF mở hộp thoại in. Bản in gồm cả biểu đồ tích lũy và tốc độ hai phân vùng.

## Nguồn và cách tính

- Ba CSV đầu vào, hai bảng result trong SQLite mở mode=ro, bao gồm WAL. Kiểm tra tập ID, trùng lặp, thứ tự seq và từng nội dung JSON. Không cộng checkpoint cũ trên ổ rời.
- Mỗi ID có đúng một kết quả cuối. 334.956 sản phẩm, 265.043 HTTP 404, 1 HTTP 500. Tỷ lệ lưu là số sản phẩm chia 600.000. HTTP 404 không chứng minh nguyên nhân sản phẩm vắng mặt.
- Khoảng 230 giờ 56 phút từ mtime nhỏ nhất đến lớn nhất của 336 file. Đây là khoảng xuất quan sát được. Việc ghi lại file có thể làm thay đổi biểu đồ. Không có timestamp từng ID để tính chính xác thời gian toàn đợt.
- Journal 23–27/12/2026, UTC+7. Uptime là độ dài hợp các khoảng Started đến Stopped hoặc Consumed. Khoảng dịch vụ chạy gồm cả thời gian chờ. Tốc độ phiên cuối lấy 46.652 ID chia thời gian từ mốc hàng đợi sớm nhất tới mốc xuất cuối. Tốc độ cửa sổ 10 phút nội suy từ các mốc tiến độ. Không suy ra độ trễ từng request.
- http-errors.jsonl ghi sự kiện từng lần thử, có thể lặp hoặc thiếu lịch sử. Mục HTTP 200 trong log lỗi là phản hồi có vấn đề khi xử lý. Không dùng tổng log lỗi làm số ID thất bại.
- Dung lượng dùng đơn vị thập phân. Dự báo JSON giữ nguyên độ lớn trung bình sản phẩm. WAL và SHM là kích thước tại thời điểm kiểm tra.

## Dựng bản báo cáo

Chạy `python reports/build.py` để đóng gói template cùng metrics.json và runs.json. Không cần dịch vụ chạy. In A4 ngang, bật đồ họa nền. Dùng `python reports/verify.py` với Playwright Chromium để thử các bộ lọc và xuất PDF tiếng Việt.

metrics.py và timing.py là công cụ đối soát đợt 600K này. Chỉ chạy lại trên bản sao cùng kỳ còn đủ journal, dữ liệu CSV, handoff và ổ xuất. Biến PROJECT_ROOT và EXPORT_ROOT chọn nguồn. Hai script ghi đè số liệu tổng hợp, không sửa checkpoint. Khi chuyển kỳ cần rà lại mốc tháng, nhận xét và các KPI cố định trong template.

## Front-end web

[Dashboard báo cáo](http://127.0.0.1:8765/report) và [mô phỏng 404](http://127.0.0.1:8765/report#parallel) dùng template.html, report.css, report.js và snapshot.js cùng nguồn. Dữ liệu tĩnh độc lập với ổ ngoài. Xem [thiết kế song song](../docs/parallel-404.md). recovery.json là thống kê theo source và phân vùng lấy từ SQLite cho đợt 600K. build.py đóng gói cả ba nguồn metrics, runs và recovery. Chạy lại build.py và verify.py khi thay giao diện. Mô phỏng chỉ có trên màn hình, PDF gồm sáu trang. Mục 04 A mô tả đợt 600K, mục 04 B trình bày thiết kế mở rộng. Xem riêng [benchmark Distributed](../docs/distributed.md).
