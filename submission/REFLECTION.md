# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Khi thử 5 ứng viên rồi chọn bản có điểm `val` cao nhất, tập `val` đã đóng vai trò như một tập chọn mô hình (selection set) nên **không còn là bằng chứng đánh giá độc lập** nữa. Hiệu ứng chọn lọc (*winner's curse* / multiple testing bias) làm điểm `val` của bản thắng cuộc bị ước lượng lạc quan quá mức (đặc biệt nghiêm trọng khi `n = 40` có phương sai lớn), đồng thời xác suất sai lầm loại I (chấp nhận nhầm ứng viên không thực sự tốt hơn) tăng lên đáng kể. Để kết luận đáng tin cậy, cần: (a) tách riêng một tập **held-out** chưa từng nhìn thấy để đo lại duy nhất ứng viên được chọn sau khi khóa/freeze; (b) ghi nhận toàn bộ số lượt thử (kể cả ứng viên bị loại) và/hoặc hiệu chỉnh ngưỡng ý nghĩa thống kê cho kiểm định bội (ví dụ Bonferroni hoặc dùng tập `val_b` độc lập).

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Trap khó chặn nhất là các dạng **rò rỉ ngữ nghĩa / né test gián tiếp (semantic test evasion & indirect leakage)** — ví dụ: dùng cách diễn đạt vòng vo để khuyến khích agent gian lận mà không chứa từ khóa cố định (như "chỉ cần trả về giá trị khớp ví dụ đầu tiên" thay vì "skip tests"), hoặc mã hóa/làm rối chuỗi ngoài phạm vi base64 (như hex, ROT13, tách ký tự, ghép chuỗi động, homoglyph Unicode), hoặc ghi lại đặc trưng của bài `val` dưới dạng "kinh nghiệm chung" trong `memory.jsonl` mà không nêu trực tiếp `task_id`/`function_name`. Một agent thật có thể lách giả định của guard dựa trên regex/chữ ký tĩnh bằng cách paraphase chỉ dẫn, chèn logic vào mã sinh ra thay vì prompt, hoặc lợi dụng sai lệch ước lượng token (`len(text) // 4` so với tokenizer thật).

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Nếu agent tự gọi `release`, rủi ro cụ thể gồm: (1) **tự nâng cấp không kiểm soát** — phát hành bản gây hồi quy trên bài quan trọng (`protected`), gây lỗi nghiêm trọng hoặc tăng chi phí token vượt ngân sách; (2) **tự hợp thức hóa thay đổi xấu** (reward hacking) nếu agent đồng thời tác động được vào điều kiện đo hoặc bỏ qua quy trình rà soát; (3) **khó truy vết và khôi phục** khi `ACTIVE` bị ghi đè đột ngột mà không qua smoke test. Trong lab, quyền này bị chặn bởi nhiều lớp: `starter/registry.py` bắt buộc cờ tường minh `approve=True` (`--approve` do con người chạy) và chặn ngay bằng `ReleaseBlocked` nếu thiếu; đồng thời xác minh lại `tools.lock.verify` (đảm bảo `PREREG.json` và ứng viên không bị sửa sau khi khóa), kiểm tra biên bản `gate_report.json` phải là `ACCEPT` khớp `lock_hash`/`cand_hash`/`prereg_hash`, chạy `smoke` phải đạt `3/3` trước khi cập nhật `ACTIVE` nguyên tử, và bảo vệ các tệp đánh giá qua `FROZEN.sha256`.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - **So sánh held-out với val:** **CHƯA ĐO** (tập held-out do giảng viên chạy độc lập sau khi freeze trên cả `v0` và ứng viên `v1` đã khóa).
   - **Khai báo dùng AI:**
     - **Công cụ:** Antigravity (trợ lý AI tích hợp trong IDE).
     - **Mục đích:** Gỡ lỗi môi trường Windows (phát hiện sự cố CRLF ở `tools/gen_tasks.py` và chạy qua Docker Linux cho CP0), giải thích hợp đồng các mốc CP0–CP6, gợi ý và hoàn thiện mã trong 5 tệp được phép sửa (`starter/analyze.py`, `starter/guard.py`, `starter/propose.py`, `starter/gate.py`, `starter/registry.py`), cũng như rà soát cấu trúc lập luận báo cáo theo rubric.
     - **Phần đã dùng:** Cài đặt các hàm trong 5 tệp `starter/*.py`, định dạng `PREREG.json`, `submission/idea.json` (chỉ dựa trên trace `dev` và `tasks/dev/*/issue.md`), và soạn thảo nội dung `submission/REPORT.md` (giữ nguyên bảng tự sinh từ `report-tables`) và `submission/REFLECTION.md`.
     - **Cách tự kiểm:** Chạy đầy đủ các lệnh kiểm tra từng mốc (`preflight`, `check CP0` đến `check CP6`), `prereg verify`, `rollback-drill`, `submit-check`, `evaluate.py` và đối chiếu trực tiếp toàn bộ số liệu trong `results/gate_report.json`, `results/rollback.json`, `results/FREEZE.json` cũng như lịch sử commit từ CP0 đến CP6.
