Họ và tên: Nguyễn Vũ Khanh
Mã sinh viên: 2A202603427
Tên nhóm: DemaCia
Hình thức thực hiện: Cá nhân (1 người)
Công khai AI coding assistant: Có sử dụng AI coding assistant để hỗ trợ viết mã Python, bổ sung kiểm thử và tổng hợp báo cáo; mọi số liệu đều được chạy kiểm chứng offline từ log gốc.

# Lab 19 · Environment & Dataset Xếp lịch Phòng học

## 1. Mục tiêu & Luật chấm
Bài toán yêu cầu model xếp lịch cho các buổi học dài 1 ca vào phòng và ca học sao cho thỏa mãn đồng thời 7 ràng buộc cứng: mỗi buổi xuất hiện đúng 1 lần, phòng tồn tại, ca thuộc cả `allowed_slots` của buổi lẫn `open_slots` của phòng, đủ sức chứa (`capacity >= size`), đủ thiết bị, không trùng phòng cùng ca và không trùng nhóm sinh viên cùng ca.
- **Environment (`src/env.py`) & Solver (`src/solver.py`):** `ClassroomSchedulingEnv.reset(seed, difficulty)` sinh đề xác định ở 3 mức `easy`, `medium`, `hard`; bộ giải quay lui MRV độc lập xác nhận 12 đề đều có nghiệm (và loại 19 đề vô nghiệm ở `v1`, 20 đề ở `v2`).
- **Verifier (`src/verifier.py`):** Trích JSON từ fence ```` ```json ... ``` ```` hoặc từ `{` đầu đến `}` cuối; dùng `object_pairs_hook` chặn khóa JSON trùng (`DUPLICATE_JSON_KEY`); trả `PASS`/`FAIL` kèm mã lỗi xác định.

## 2. Thử đánh lừa Verifier & Đối chiếu Độc lập
- **10 ca thử thách ([reports/verifier_cases.md](reports/verifier_cases.md)):** Gồm lịch rỗng, bỏ sót buổi, lặp mã buổi, phòng bịa, trùng phòng, thiếu thiết bị, JSON khóa trùng, tự khai `PASS` dù sai sức chứa (`CAPACITY_EXCEEDED`), trùng nhóm khác phòng, và 1 ca nhiều nghiệm: **10/10 khớp kỳ vọng**.
- **Đối chiếu vét cạn ([reports/exhaustive_check.md](reports/exhaustive_check.md)):** Liệt kê toàn bộ `80` lịch ứng viên trên 2 đề nhỏ giữa `verify_schedule` và `independent_naive_oracle` (tách biệt hoàn toàn): **`0/80` bất đồng**.

## 3. Số liệu chính & Phân tích lỗi
- **Đợt đo chính ([data/raw.jsonl](data/raw.jsonl), [reports/dataset_stats.md](reports/dataset_stats.md)):** Model `nvidia/nemotron-3.5-lightning:free` (`temperature=0.7`, `max_tokens=1024`, `reasoning_enabled=False`; ghi chú: đợt pilot 3 đề dùng để chốt tham số này không lưu thành file log riêng, chỉ số liệu kiểm chứng được nằm trong `raw.jsonl`). Trên **36 lượt** (12 đề × 3 lượt): `0` lỗi API, **`10` `PASS`**, **`26` `FAIL`** (pass rate theo lượt **`27.8%`**). Khử `4` bản `PASS` trùng trong cùng đề, giữ **`6` mẫu** vào [data/accepted.jsonl](data/accepted.jsonl) (vd. `medium_02__t1__2026-12-03T04:24:13Z`) và loại **`30` mẫu** vào [data/rejected.jsonl](data/rejected.jsonl) (vd. `easy_02__t1__2026-12-03T04:24:13Z` lỗi `MISSING_EQUIPMENT`). Chỉ `1/12` đề (`medium_02`) có cả `PASS` lẫn `FAIL`.
- **Phân tích đa lỗi ([reports/error_analysis.md](reports/error_analysis.md)):** `19/26` lượt `FAIL` vi phạm nhiều ràng buộc cùng lúc (vd. `hard_02__t2__2026-12-03T04:24:13Z` mắc 5 loại lỗi); tổng cộng `18` lượt thiếu thiết bị, `16` thiếu sức chứa, `12` trùng nhóm, `6` sai ca buổi, `5` trùng phòng, `3` phòng đóng cửa.
- **So sánh bổ sung ([reports/ablation_comparison.md](reports/ablation_comparison.md)):** Chạy 12 lượt/nhánh vào `data/ablation_raw.jsonl`: `prompt_v2` checklist đạt `3/12`, `nemotron-3.5-super-vl:free` đạt `2/12`, `gemma-4-26b-a4b-it:free` gặp `12` lỗi API (chưa đo được). Không kết luận model nào tốt hơn do số lượt khác nhánh chính.
- **Hiệu chỉnh độ khó trên `v2` ([reports/difficulty_calibration.md](reports/difficulty_calibration.md)):** Nới `+1` ca được phép cho mỗi buổi (giữ nguyên 6 buổi, 6 seed mới × 2 cấu hình × 3 lượt vào `data/calibration/`): `v2_hard` đạt `0/18` (`0/6` cả PASS & FAIL), còn `v2_hard_relaxed` đạt `2/18` (`11.1%`, `1/6` đề ở seed `4010` có cả PASS & FAIL).

## 4. Hạn chế chính
- Bộ sinh `v1` dùng cho `data/tasks.jsonl` có lỗi gọi `rng.sample` trong vòng lặp khiến `23` trường hợp ở `11` đề có số ca ngoài khoảng cấu hình (vd. `easy_01/R103`, `medium_01/S1`). Đã giữ `v1` để tái lập nguyên trạng thí nghiệm và sửa triệt để ở `v2` (`data/v2/`).
- Lọc chỉ giữ `PASS` gây thiên lệch nếu không xem kèm `rejected.jsonl`; buổi học chỉ dài 1 ca; verifier chưa chấm tối ưu mềm. Chi tiết kỹ thuật & đối chiếu rubric xem thêm tại [reports/rubric_and_collection.md](reports/rubric_and_collection.md).

## 5. Lệnh kiểm tra & tái chấm offline (PowerShell · Python 3.14.8 · Thư viện chuẩn)
```powershell
Set-Location submission
python -O -m unittest discover -s tests -v
python scripts/run_adversarial.py
python scripts/run_exhaustive.py
python scripts/process_logs.py --raw data/raw.jsonl --accepted scratch/accepted.jsonl --rejected scratch/rejected.jsonl --report scratch/stats.md
python scripts/run_ablation.py report --baseline-raw data/raw.jsonl --ablation-raw data/ablation_raw.jsonl --report scratch/ablation.md
python scripts/analyze_errors.py --raw data/raw.jsonl --report scratch/error_analysis.md
```
