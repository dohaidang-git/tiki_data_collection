# Thu thập dữ liệu sản phẩm Tiki

[English](README.md) · [Kiến trúc](docs/architecture.md) · [Vận hành](docs/operations.md)

Dự án dùng hai tiến trình Python để thu thập, chuẩn hóa và xuất sản phẩm ra JSON. V1 và V2 có nhóm luồng, giới hạn tốc độ và checkpoint SQLite riêng.

## Chạy thử không cần API

Trên Linux, chạy từ thư mục gốc của dự án. Môi trường gốc sử dụng Python 3.14.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python tests/test_workers.py
python tests/test_handoff.py
```

Bài kiểm tra đầu dùng bốn ID giả lập và thư mục tạm. Hai nguồn xử lý hai ID mỗi bên. Lần chạy tiếp theo cần 0 request. Bài thứ hai kiểm tra việc chuyển giao ID giữa hai nguồn sau khi đã lưu thêm kết quả.

## Bài toán chia lại công việc

Trong một lần chạy trên 600.000 ID, hệ thống đã ghi nhận sản phẩm hoặc lỗi kết thúc cho 540.769 ID. Khi V1 hết việc, hệ thống chuyển 29.615 ID chưa xử lý cho V1 và để V2 xử lý 29.616 ID còn lại. Đây là số liệu tại thời điểm chia việc. Danh sách bàn giao giữ cố định để hai nguồn không tự nhận lại việc của nhau sau khi khởi động lại.

- V1 nhận vị trí lẻ và các ID bàn giao. V2 nhận vị trí chẵn còn lại. Giữ nguyên thứ tự CSV.
- Mỗi tiến trình dùng ThreadPoolExecutor. --workers giới hạn số tác vụ đồng thời. --rate điều phối lượt gửi chung cho cả nhóm.
- Phản hồi phải có ID khớp. Chương trình loại HTML trong mô tả và chuẩn hóa danh sách ảnh. Xem [JSON mẫu](README.md#example-output).
- SQLite lưu sau 100 kết quả, khi đầy phần hoặc lúc dừng có kiểm soát. Mỗi file JSON có tối đa 1.000 sản phẩm. Phần lẻ được xuất khi xử lý hết hàng đợi.
- Cả hai nguồn bỏ qua ID thành công hoặc đã chốt lỗi 404, 500. Request chưa được ghi bền vững có thể lặp khi tiến trình gặp sự cố.

## Dữ liệu thật và giám sát

CSV cần cột id dạng số nguyên. Chỉ chạy trên nguồn được phép truy cập và theo hạn mức của nguồn. Xem [lệnh chạy riêng](README.md#using-your-own-data) và [cách vận hành bằng systemd](docs/operations.md). Bộ cài quản lý dùng đường dẫn mẫu riêng. Không chạy nhiều writer trên cùng bộ dữ liệu.

Dashboard hiển thị từng lượt gọi, tiến độ phiên, số sản phẩm chờ xuất và trạng thái từng job. Số tổng chỉ thay đổi sau khi commit. Bộ dữ liệu thật, checkpoint, nhật ký HTTP và webhook không có trong kho mã.
