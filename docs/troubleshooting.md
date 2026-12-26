# Xử lý sự cố

| Hiện tượng | Kiểm tra |
|---|---|
| Hai job inactive, timer active | Xem lý do tạm dừng trên dashboard và ~/.local/state/project2-tiki/paused. Tệp trống biểu thị tạm dừng thủ công. |
| HTTP 403 | Giữ tạm dừng, kiểm tra cảnh báo Discord và quyền truy cập. |
| Timeout hoặc HTML | Xem lần thử lại và thời gian chờ trong journal. HTTP 200 vẫn có thể chứa HTML. |
| Số JSON ít hơn số thành công | Kiểm tra phần đang gom và số dư trong checkpoint. Khi tạm dừng có thể còn dưới 1.000 sản phẩm mỗi nguồn. |
| Mất ổ hoặc thiếu checkpoint | Dừng job, kiểm tra mount, .ready và đường dẫn. Không tạo DB rỗng hoặc chép đè bằng checkpoint lịch sử. |
| Giao diện cũ sau khi cập nhật | Tải lại trang để lấy JS, CSS và token phiên mới. Xem journalctl --user -u tiki-dashboard.service. |
