# Thí nghiệm Hiệu chỉnh Độ khó (`v2_hard` vs `v2_hard_relaxed`)

Thí nghiệm kiểm tra xem việc nới 1 ràng buộc (`+1` ca được phép cho mỗi buổi, tối đa 4 ca, giữ nguyên 6 buổi) trên bộ sinh `v2` có làm tăng số đề mà cùng một model cho cả `PASS` lẫn `FAIL` qua nhiều lượt hay không.

## 1. Cấu hình cố định & Thiết kế cặp ghép theo seed
- **Model & tham số:** `nvidia/nemotron-3.5-lightning:free`, `temperature=0.7`, `max_tokens=1024`, `reasoning_enabled=False` (giữ nguyên luật verifier và định dạng `format_prompt`).
- **Đề bị loại do vô nghiệm khi chọn seed:** `26` seed (`[4000, 4002, 4003, 4004, 4005, 4006, 4007, 4008, 4011, 4012, 4013, 4014, 4015, 4016, 4018, 4019, 4021, 4022, 4023, 4024, 4025, 4026, 4029, 4030, 4031, 4032]`).
- **Seed pilot (tách riêng):** `[4001, 4009]` (2 lượt/đề).
- **Seed đo chính (mới hoàn toàn):** `[4010, 4017, 4020, 4027, 4028, 4033]` (3 lượt/đề = 36 lượt dự kiến).
- **Số cặp (phòng, ca) khả thi trung bình mỗi buổi (6 đề đo chính):** `v2_hard` = `3.70`, `v2_hard_relaxed` = `5.14`.

## 2. Kết quả Pilot (seed riêng)

| Cấu hình | Lượt dự kiến | Lượt thực tế | Lỗi API | PASS | FAIL | Pass rate | Đề có cả PASS & FAIL |
|---|---:|---:|---:|---:|---:|---|---|
| `v2_hard` | 4 | 4 | 0 | 0 | 4 | 0.0% (0/4) | 0/2 |
| `v2_hard_relaxed` | 4 | 4 | 0 | 0 | 4 | 0.0% (0/4) | 0/2 |

## 3. Kết quả Đo chính (6 seed mới × 2 cấu hình × 3 lượt)

| Cấu hình | Lượt dự kiến | Lượt thực tế | Lỗi API | PASS | FAIL | Pass rate | Đủ 3 phản hồi | Cả PASS & FAIL | Toàn PASS | Toàn FAIL | Thiếu lượt |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `v2_hard` | 18 | 18 | 0 | 0 | 18 | 0.0% (0/18) | 6/6 | 0/6 | 0/6 | 6/6 | 0 |
| `v2_hard_relaxed` | 18 | 18 | 0 | 2 | 16 | 11.1% (2/18) | 6/6 | 1/6 | 0/6 | 5/6 | 0 |

### So sánh cặp seed đủ 3 phản hồi cả hai bên
- **Số cặp seed đủ 3 phản hồi hợp lệ ở cả `v2_hard` và `v2_hard_relaxed`:** `6/6`.
- **Tỷ lệ đề có cả `PASS` và `FAIL` trên cặp đủ 3 phản hồi:** `v2_hard` = `0/6` vs `v2_hard_relaxed` = `1/6`.

### Chi tiết từng seed đo chính & Số cặp (phòng, ca) khả thi

| Seed | `v2_hard` (cặp khả thi TB/buổi) | `v2_hard` (PASS/3) | `v2_hard_relaxed` (cặp khả thi TB/buổi) | `v2_hard_relaxed` (PASS/3) |
|---:|---:|---|---:|---|
| `4010` | 5.67 | 0/3 (`FAIL,FAIL,FAIL`) | 8.00 | 2/3 (`FAIL,PASS,PASS`) |
| `4017` | 3.00 | 0/3 (`FAIL,FAIL,FAIL`) | 4.33 | 0/3 (`FAIL,FAIL,FAIL`) |
| `4020` | 2.67 | 0/3 (`FAIL,FAIL,FAIL`) | 4.00 | 0/3 (`FAIL,FAIL,FAIL`) |
| `4027` | 4.00 | 0/3 (`FAIL,FAIL,FAIL`) | 5.17 | 0/3 (`FAIL,FAIL,FAIL`) |
| `4028` | 2.83 | 0/3 (`FAIL,FAIL,FAIL`) | 4.33 | 0/3 (`FAIL,FAIL,FAIL`) |
| `4033` | 4.00 | 0/3 (`FAIL,FAIL,FAIL`) | 5.00 | 0/3 (`FAIL,FAIL,FAIL`) |

## 4. Đặt cạnh kết quả thí nghiệm gốc (`v1`, 12 đề × 3 lượt)
- **Thí nghiệm gốc (`data/raw.jsonl`):** `10/36` `PASS` (`27.8%`), mức `hard` đạt `0/12` `PASS`, toàn bộ 12 đề có `1/12` đề (`medium_02`) cho cả `PASS` lẫn `FAIL`.
- **Đợt hiệu chỉnh mới (`data/calibration/raw.jsonl`):** `v2_hard` đạt `0.0% (0/18)` (`0/6` cả PASS & FAIL); `v2_hard_relaxed` đạt `11.1% (2/18)` (`1/6` cả PASS & FAIL).

## 5. Kết luận & Giới hạn mẫu nhỏ
- Giới hạn: Mẫu đo mới chỉ gồm `6` cặp seed (`18` lượt/cấu hình), và với `reasoning_enabled=False` trên 6 buổi học, model vẫn gặp khó khăn đáng kể ở các ràng buộc tổ hợp đồng thời (thiết bị, sức chứa, xung đột nhóm).
