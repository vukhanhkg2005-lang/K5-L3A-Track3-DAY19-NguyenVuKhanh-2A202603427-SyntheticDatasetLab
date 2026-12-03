# Thống kê Dataset & Tái chấm Offline

Báo cáo này được sinh tự động từ `data/raw.jsonl` và `data/tasks.jsonl` bằng `scripts/process_logs.py`.

## 1. Tổng quan theo lượt gọi (Trial-level)

| Chỉ số | Giá trị |
|---|---|
| Số đề trong bộ đề (`tasks.jsonl`) | 12 |
| Tổng lượt gọi (`total_calls`) | 36 |
| Lỗi gọi model (`api_errors`) | 0 |
| Phản hồi chấm được (`PASS + FAIL`) | 36 |
| Hợp lệ (`PASS`) | 10 |
| Sai ràng buộc / định dạng (`FAIL`) | 26 |
| `PASS` trùng trong cùng đề (`DUPLICATE_PASS`) | 4 |
| Mẫu giữ lại cuối cùng (`accepted.jsonl`) | 6 |
| Mẫu bị loại (`rejected.jsonl`) | 30 |
| Lượt trùng `(task_id, trial)` | 0 |
| Đề thừa lượt (`> 3`) | 0 |
| Pass rate theo lượt (`PASS / (PASS + FAIL)`) | 27.8% (10/36) |

## 2. Phân biệt tỷ lệ theo đề (Task-level)

| Chỉ số | Giá trị |
|---|---|
| Số đề có ít nhất 1 lượt gọi | 12 / 12 |
| Số đề có ít nhất 1 lượt chấm được (`PASS` hoặc `FAIL`) | 12 / 12 |
| Số đề thiếu lượt (ít hơn 3 lượt phân biệt/đề) | 0 / 12 |
| Số đề có cả `PASS` lẫn `FAIL` | 1 / 12 |
| Số đề `PASS` toàn bộ | 3 / 12 |
| Số đề `FAIL` toàn bộ | 8 / 12 |
| Tỷ lệ đề có ít nhất 1 `PASS` | 33.3% (4/12) |

## 3. Kết quả theo độ khó

| Độ khó | Lượt gọi | Lỗi gọi | PASS | FAIL | PASS trùng | Giữ lại | Pass rate |
|---|---:|---:|---:|---:|---:|---:|---|
| easy | 12 | 0 | 6 | 6 | 4 | 2 | 50.0% |
| medium | 12 | 0 | 4 | 8 | 0 | 4 | 33.3% |
| hard | 12 | 0 | 0 | 12 | 0 | 0 | 0.0% |

## 4. Mã lỗi phổ biến (đếm lỗi đầu tiên theo thứ tự duyệt)

*(Ghi chú: bảng này đếm mã lỗi đầu tiên mà `verify_schedule()` gặp phải; xem phân tích đa lỗi đầy đủ trong `reports/error_analysis.md`.)*

| Mã lỗi | Số lần |
|---|---:|
| `MISSING_EQUIPMENT` | 10 |
| `CAPACITY_EXCEEDED` | 10 |
| `SLOT_NOT_ALLOWED` | 5 |
| `GROUP_CONFLICT` | 1 |

## 5. Kiểm tra tính nhất quán (Self-consistency)

- `total_calls == api_errors + pass_count + fail_count`: `36 == 0 + 10 + 26` (Đạt)
- `pass_count == accepted_count + duplicate_pass_count`: `10 == 6 + 4` (Đạt)
- Mọi mẫu trong `data/accepted.jsonl` đều vượt qua `verify_schedule()` và truy ngược được về `raw_id` trong `data/raw.jsonl`.
- Các kiểm tra bảo toàn dùng `if ... raise` (không phụ thuộc `assert`, an toàn cả khi chạy `python -O`).
- Lưu ý: Tái chấm offline đảm bảo chấm lại **chính xác 100%** trên log đã lưu; nó không tái sinh cùng câu trả lời từ model (vốn phụ thuộc sampling/nhiệt độ/endpoint).
