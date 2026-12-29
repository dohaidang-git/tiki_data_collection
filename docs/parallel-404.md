# Phương án chạy song song để kiểm tra lại 404

Phương án thiết kế ban đầu. Xem [phạm vi đã triển khai](recovery-404.md) và [lab Docker](distributed.md). [Mô phỏng trên web](http://127.0.0.1:8765/report#parallel) chỉ tính trên số liệu tổng hợp. Không có lệnh chạy tự động.

## Phân công theo nguồn trả lỗi

Đọc hai checkpoint cục bộ với mode=ro, gồm WAL. Chỉ lấy result.error = 'HTTP 404' và payload IS NULL. Loại ID có sản phẩm ở bất kỳ checkpoint hoặc đợt phục hồi nào. Loại ID 500. Kiểm tra source theo danh sách endpoint hợp lệ, không suy ra endpoint chỉ từ thư mục.

| Phân vùng | V1 trả lỗi | V2 trả lỗi | Thiếu nguồn |
|---|---:|---:|---:|
| v1 | 117.434 | 0 | 940 |
| v2 | 5 | 142.152 | 4.512 |
| Tổng | 117.439 | 142.152 | 5.452 |

V1 nhận 142.152 ID từng lỗi từ V2. V2 nhận 117.439 ID từng lỗi từ V1 cùng 5.452 ID thiếu nguồn để cân tải. Đánh dấu nhóm thiếu nguồn riêng khi tính hiệu quả kiểm tra chéo. Mỗi ID chỉ có một chủ sở hữu trong đợt. Giữ kế hoạch bất biến qua lần khởi động lại.

## Mô hình thực thi

    Checkpoint V1 + V2 (chỉ đọc)
                  ↓
      Coordinator / SQLite riêng
        ↙                     ↘
    Queue V1                Queue V2
    Process V1              Process V2
        ↘                     ↙
          Result queue giới hạn
                  ↓
         Một writer + audit log

- Tiến trình cha xây dựng kế hoạch và là bộ ghi duy nhất. Hai tiến trình con dùng multiprocessing spawn, mỗi tiến trình một client độc lập và một request đang chờ. Chạy đồng thời giữa hai API. Nếu cần thử song song trên cùng một API, cấu hình hai worker cùng lấy việc của API đó và chia sẻ một bộ giới hạn tốc độ, không nhân rate theo số worker.
- Đặt ca sử dụng trong application, hợp đồng RecoveryStore và ProductSource trong ports, adapter SQLite và Tiki trong adapters/outbound. Bootstrap riêng, không thay quy tắc terminal 404 của luồng chính. Chỉ chạy một coordinator nhờ khóa độc quyền.
- Lưu output/recovery/<run_id>/queue.sqlite3 trên ổ cục bộ. Khóa chính (run_id, id), lưu nguồn cũ, đích, trạng thái, số lần thử, thời hạn nhận việc và token từng lần giao. Claim trong transaction, chỉ nhận kết quả trùng token. Ghi kết quả và trạng thái cùng transaction. Giới hạn hàng đợi, không nạp toàn bộ payload vào RAM.
- Trạng thái pending → running → recovered / confirmed_404 / review. Lỗi tạm thời có thể vào retry_wait. Sau crash chỉ lấy lại việc hết hạn. Một request có thể lặp nếu tiến trình chết trước lúc commit, nhưng không lưu trùng sản phẩm.
- HTTP 200 cần JSON đúng ID và hợp lệ. 404 lần hai kết thúc đợt. 403 dừng cấp việc cả hai, ghi trạng thái rồi thông báo Discord một lần, chỉ tiếp tục thủ công. 429 tuân thủ Retry-After và tạm dừng nếu chưa có hạn mức xác nhận. Timeout và 5xx thử lại tối đa hai lần với thời gian chờ tăng dần. Không tự chuyển endpoint khi gặp lỗi.
- Lưu sản phẩm phục hồi riêng. Kiểm tra tính duy nhất, đối chiếu tổng số, sao lưu trước khi đề xuất hợp nhất. Không ghi đè dữ liệu 600K hoặc sửa báo cáo gốc. Khi xuất sang ổ ngoài phải kiểm tra mount.

## Chạy thử và tiêu chí quyết định

1. Mô phỏng cùng tập ID phản hồi cố định và độ trễ giống nhau ở chế độ tuần tự, hai process và hai thread. Lặp ba lần, so trung vị, speedup = T tuần tự / T song song. Đo ID/s, p95, CPU, RAM, thử dừng giữa chừng và resume. Tác vụ đợi HTTP có thể không hưởng lợi từ process so với thread.
2. Khi được duyệt, chạy mẫu 1.000 ID cố định gồm 536 sang V1, 443 có nguồn và 21 thiếu nguồn sang V2. Khởi điểm tối đa 1 req/s mỗi API nếu hạn mức cho phép. Không gọi lại cùng ID trên production chỉ để benchmark.
3. Yêu cầu đủ 1.000 kết quả cuối hoặc báo rõ hàng chờ, không trùng, không mất ID sau resume, không thay đổi checkpoint gốc. Báo tỷ lệ khôi phục theo nguồn, lỗi, thời gian và chi phí truy vấn trước khi quyết định chạy hết.
4. Thời gian lý tưởng ở 1 req/s mỗi API với hàng đợi cố định là max(142152,122891) giây = 39 giờ 29 phút 12 giây. Tuần tự ở 1 req/s là 73 giờ 37 phút 23 giây. Đây là so sánh hai ngân sách tổng khác nhau. Không coi chênh lệch lý thuyết là kết quả benchmark. Với cùng trần 1 req/s toàn hệ thống, chạy đồng thời không tự tăng trần đó.
