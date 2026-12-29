# Thu thập dữ liệu sản phẩm Tiki

[English](README.md) · [Kiến trúc](docs/architecture.md) · [Vận hành](docs/operations.md)

Dự án dùng hai tiến trình Python để thu thập, chuẩn hóa và xuất sản phẩm ra JSON. V1 và V2 có nhóm luồng, giới hạn tốc độ và checkpoint SQLite riêng.

## Kết quả thu thập

[Báo cáo PDF](reports/report.pdf) · [Dashboard ngoại tuyến](reports/) · [Thử nghiệm 404](docs/recovery-404.md)

| Trạng thái cuối | Số ID |
| --- | ---: |
| Lưu sản phẩm thành công | 334.956 |
| HTTP 404 | 265.043 |
| HTTP 500 | 1 |
| Đã xử lý | 600.000 |

Đã đối chiếu 336 file JSON với SQLite. Mở **reports/index.html** trên máy để xem biểu đồ và kiến trúc. Khoảng 230 giờ 56 phút dựa trên mốc sửa file. Chưa có đủ log để xác định chính xác thời gian toàn đợt. Phiên cuối xử lý 46.652 ID, trung bình 1,81 ID/giây.

## Hiệu năng trên cùng mẫu 100 ID

Đợt 600K dùng hai tiến trình Python trên một máy. Phiên cuối dùng tối đa ba luồng mỗi API và hạn mức chung 1 lượt/giây cho từng API. Phần [Docker và Redis](docs/distributed.md) là thí nghiệm riêng, không gửi yêu cầu thật.

| Chế độ mô phỏng | Thời gian | ID/giây |
| --- | ---: | ---: |
| Tuần tự | 53,863 s | 1,857 |
| Đa luồng | 53,197 s | 1,880 |
| Đa tiến trình | 53,314 s | 1,876 |
| Ba worker Docker và Redis | 53,230 s | 1,879 |

Docker cần thêm 3,221 giây khởi động. Với 54 tác vụ trên hàng đợi dài hơn, giới hạn tốc độ buộc lượt đầu và cuối cách nhau ít nhất 53 giây. Mỗi cấu hình chỉ đo một lần. Xem thêm [thí nghiệm độ trễ](docs/node-lab.md).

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

## Kiểm tra bản cài đặt

Sau khi cài Docker Compose và thư viện Python, chạy các lệnh sau từ thư mục dự án.

```bash
python -m pip install -r tests/requirements.txt
python -m playwright install chromium
bash scripts/check_offline.sh
```

Bộ kiểm thử dùng dữ liệu tạm và dịch vụ mô phỏng. [Mẫu GitHub Actions](docs/examples/offline-checks.yml) chưa kích hoạt. Dashboard vận hành cần CSV cục bộ. Mẫu ID phục hồi, dữ liệu gốc và thông tin xác thực không được đưa lên GitHub.
