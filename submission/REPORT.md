# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | Mode `mock` (offline, 0 USD), model mặc định `qwen/qwen3-coder-30b-a3b-instruct` (chạy trên cùng cấu hình cho toàn bộ dev, propose, val ghép cặp và smoke). |
| Lý do chọn ngưỡng trước val | Chọn `min_net_gain=4` (+10 pp trên 40 cặp) để mức cải thiện đủ rõ; `max_broken=2` để chặn đánh đổi làm hỏng nhiều bài cũ; cố định `max_protected_broken=0`, `max_critical=0`, `smoke_required=3` để bảo vệ bài quan trọng và khả năng vận hành; `max_token_increase_pct=20` để tránh nhồi context; giữ `require_significance=false` với `alpha=0.10` và luôn báo p-value cùng CI bootstrap 90%. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không. Tự viết `starter/propose.py` và `submission/idea.json` hoàn toàn từ bằng chứng `dev` (`used_example: false`, `edited_by_human: false`). |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | c4a04c2eff791a2dc7e3dd0043c59031bbd6249781fb27f028b6e8fbd62115ca |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 15.0 pp |
| Dự đoán Δtoken | 8.0 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 17 / 6 / 3 / 14 |
| Hồi quy protected | 2 |
| Δpass | 7,50 pp |
| McNemar exact p | 0,5078 |
| Khoảng tin cậy 90 % | -5,00 đến 20,00 pp |
| Δtoken | 11,31 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu 1 (*"For chunk, raise ValueError on empty input or nonpositive size and keep the final partial batch."*) dựa trên cụm `chunk:edge_empty` gồm 3 tác vụ trượt `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf` (cả 3 đều qua `visible` nhưng trượt `evaluator` với tag `edge_empty`, trong khi `issue.md` yêu cầu từ chối input rỗng và `size <= 0`). Câu 2 (*"For moving_average, raise ValueError on empty input, nonpositive window, or when window exceeds input length."*) dựa trên cụm `moving_average:edge_window` gồm `dev-moving-average-67f4d2b7bd`, `dev-moving-average-e03ee8f35c`, `dev-moving-average-fb26dc304b` (đều qua `visible` nhưng trượt `evaluator` với tag `edge_window` do bỏ sót kiểm tra `window <= 0` hoặc `window > len(items)` nêu trong `issue.md`). |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | Quyết định: **REJECT** (mã thoát `1`), giữ `ACTIVE` ở `v0`. Có 3 ngưỡng trong `PREREG.json` bị vi phạm: (1) Tăng ròng `b - c = 6 - 3 = 3 < min_net_gain (4)`; (2) Số bài bị làm hỏng `c = 3 > max_broken (2)`; (3) Hồi quy bài bảo vệ `c_protected = 2 > max_protected_broken (0)`. Các ngưỡng còn lại đạt (`critical = 0 <= 0`, `Δtoken = +11,31% <= 20%`, và `require_significance = false` nên `p = 0,5078` chỉ báo cáo kèm CI 90% `[-5,00; 20,00] pp`). |
| Δpass và Δtoken: dự đoán so với đo thật | **Δpass:** dự đoán `+15,0 pp`, đo thật `+7,50 pp` (thấp hơn dự đoán 7,50 pp). Dù nhóm `chunk` cải thiện tốt (`+4` bài), `moving_average` không tăng thêm bài nào trên `val` và xuất hiện `3` hồi quy ở các nhóm khác khiến tăng ròng chỉ còn `3/40` (`+7,50 pp`), khoảng tin cậy 90% `[-5,00; 20,00] pp` chứa 0. **Δtoken:** dự đoán `+8,0%`, đo thật `+11,31%` (từ `466,55` lên `519,30` token/tác vụ, cao hơn dự đoán 3,31 điểm phần trăm do cả 2 câu bổ sung vào prompt làm tăng độ dài input trên mọi tác vụ, nhưng vẫn nằm dưới trần `20%`). |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | Tổng 9 bài đổi kết quả (`b = 6`, `c = 3`): **6 bài cải thiện (`b`)** gồm 4 bài nhóm `chunk` (`val-chunk-09ac7d7dec`, `val-chunk-3877a78313`, `val-chunk-89d0ae5397` [protected], `val-chunk-aca6163b3d`), 1 bài `merge_config` (`val-merge-config-ab1d9cd77f`) và 1 bài `normalize_name` (`val-normalize-name-9e8f1ddaab`). **3 bài bị làm hỏng (`c`)** gồm `val-paginate-0e8af1df35` (`paginate`, **protected**), `val-parse-ts-dec8951ad8` (`parse_ts`) và `val-round-money-1df8f3af68` (`round_money`, **protected**). Dù cải thiện mạnh ở `chunk`, câu lệnh thêm vào gây nhiễu sang các nhóm vốn đã ổn định ở `v0` (đặc biệt làm hỏng 2 bài protected thuộc `paginate` và `round_money`). |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Thứ nhất, tập `val` chỉ có `n = 40` cặp (mỗi họ lỗi 5 bài, 8 bài protected) nên độ mạnh thống kê thấp: khoảng tin cậy 90% của Δpass rất rộng (`[-5,00; 20,00] pp`) và chỉ 1–2 cặp flip đã có thể đổi kết quả `ACCEPT`/`REJECT`. Thứ hai, nếu học viên lặp đi lặp lại việc sửa ứng viên sau khi xem kết quả `val` rồi chọn bản cao điểm nhất, `val` sẽ bị thiên lệch chọn lọc (winner's curse / overfitting lên `val`) và không còn là thước đo tổng quát hóa độc lập. Thứ ba, ở mode `mock` hành vi sinh mã mang tính mô phỏng từ khóa, chưa phản ánh đầy đủ độ nhiễu của LLM thật. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO** (tập held-out do giảng viên chấm độc lập sau khi freeze trên cả `v0` và ứng viên `v1` đã khóa). |
| Bước tiếp theo và cách kiểm chứng | Do `v1` bị **REJECT**, giữ nguyên `ACTIVE = v0` trên workspace hiện tại. Ở vòng cải tiến mới (trên nhánh/workspace độc lập với commit `PREREG` mới hoặc giữ nguyên ngưỡng đã chốt), cần: (1) viết lại chỉ dẫn hẹp hơn, nhấn mạnh rõ việc **bảo toàn hợp đồng riêng của từng họ hàm** (không áp dụng quy tắc từ chối input rỗng của `chunk`/`moving_average` lên `paginate` hay thay đổi cách xử lý của `parse_ts`/`round_money`); (2) khóa ứng viên mới trước khi chạy `val` ghép cặp, và kiểm chứng xem `c_protected` có giảm về `0`, `c <= 2` và `b - c >= 4` hay không; (3) sau đó kiểm tra thêm trên tập `val_b` / held-out để loại trừ overfit. |
