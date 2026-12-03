# Báo cáo cá nhân — 2A202603427_NguyenVuKhanh

## 1. Thông tin sinh viên

- **Họ tên:** Nguyễn Vũ Khanh
- **MSSV:** 2A202603427
- **Email:** 26ai.khanhnv@vinuni.edu.vn
- **Tên nhóm:** DemaCia
- **Hình thức thực hiện:** Cá nhân (1 người)
- **Repository:** https://github.com/vukhanhkg2005-lang/K5-L3A-Track3-DAY19-DemaCia-SyntheticDatasetLab (bài nộp tại `submission/`)

## 2. Phạm vi thực hiện (Cá nhân)

Thực hiện toàn bộ 2 phần cốt lõi của Lab 19 (Environment + Dataset) và các thí nghiệm mở rộng:
- Thiết kế và triển khai `ClassroomSchedulingEnv` (`src/env.py`) cho bài toán xếp lịch phòng học một ca nhiều ràng buộc (`v1` tái lập thí nghiệm gốc và `v2` sửa lỗi lấy mẫu ca).
- Xây dựng bộ giải quay lui MRV độc lập (`src/solver.py`) để lọc đề vô nghiệm và đếm số nghiệm khả thi.
- Xây dựng verifier xác định (`src/verifier.py`) kèm phát hiện khóa JSON trùng (`object_pairs_hook`), phân tích đa lỗi (`analyze_all_violations`), 10 ca thử đánh lừa (`scripts/run_adversarial.py`) và đối chiếu vét cạn 80 lịch ứng viên với oracle độc lập (`scripts/run_exhaustive.py`).
- Triển khai runner gọi model thật qua OpenRouter & nhập JSONL (`src/runner.py`, `scripts/run_eval.py`) và pipeline tái chấm offline, khử trùng lặp, kiểm tra bảo toàn số lượng (`src/pipeline.py`, `scripts/process_logs.py`).
- Chạy thí nghiệm chính 12 đề × 3 lượt (`data/raw.jsonl`), thí nghiệm đối chứng biến thể prompt & chéo model (`data/ablation_raw.jsonl`), phân tích đa lỗi (`scripts/analyze_errors.py`) và thí nghiệm hiệu chỉnh độ khó trên `v2` (`data/calibration/`, `scripts/run_calibration.py`).

## 3. Đóng góp cụ thể theo chuỗi Commit

1. **`f004b2e` — Environment, Solver, Verifier & Kiểm chứng đối kháng:**
   - Triển khai `src/models.py`, `src/env.py`, `src/solver.py`, `src/verifier.py`.
   - `reports/verifier_cases.md`: 10 ca thử thách (lịch rỗng, bỏ sót buổi, lặp mã buổi, phòng bịa, trùng phòng, thiếu thiết bị, JSON khóa trùng, tự khai `PASS` dù sai sức chứa, trùng nhóm khác phòng, ca nhiều nghiệm) — **10/10 khớp kỳ vọng**.
   - `reports/exhaustive_check.md`: liệt kê toàn bộ **80** lịch ứng viên trên 2 đề nhỏ, đối chiếu `verify_schedule` với `independent_naive_oracle` — **0/80 bất đồng**.
2. **`c836e31` — Bộ đề (`v1`/`v2`), Runner & Log thí nghiệm:**
   - Sinh 12 đề `v1` (`data/tasks.jsonl`, loại 19 đề vô nghiệm) và 12 đề `v2` (`data/v2/tasks.jsonl`, loại 20 đề vô nghiệm).
   - Chạy model miễn phí `nvidia/nemotron-3.5-lightning:free` (`temperature=0.7`, `max_tokens=1024`, `reasoning_enabled=False`) trên 12 đề × 3 lượt = **36 lượt** (`data/raw.jsonl`), và 36 lượt đối chứng (`data/ablation_raw.jsonl`).
3. **`3012c8c` — Pipeline tái chấm offline & Phân tích đa lỗi:**
   - Kiểm tra đường dẫn riêng biệt, ghi tệp tạm nguyên tử (`os.replace`), không phụ thuộc `assert` (an toàn dưới `python -O`), kiểm tra `--run-id` và trùng lượt.
   - Sinh `data/accepted.jsonl` (6 mẫu), `data/rejected.jsonl` (30 mẫu), `reports/dataset_stats.md`, `reports/ablation_comparison.md` và `reports/error_analysis.md`.
4. **`3715749` — Bộ test hồi quy & Tài liệu:**
   - Hoàn thiện `tests/test_verifier.py`, `tests/test_env_solver.py`, `tests/test_pipeline.py`, `reports/rubric_and_collection.md`, `submission/README.md` và liên kết từ `README.md` gốc.
5. **`72c7cbe` — Thí nghiệm hiệu chỉnh độ khó trên `v2`:**
   - Thêm `extra_allowed_slots` vào `src/env.py` và `scripts/run_calibration.py` (chặn ghi đè log pilot và chặn trùng `id`/trùng lượt).
   - Chạy pilot 2 seed riêng (8 lượt) và đo chính 6 seed mới × 2 cấu hình × 3 lượt = **36 lượt** (`data/calibration/raw.jsonl`), xuất `reports/difficulty_calibration.md`.

## 4. Bằng chứng & Số liệu thực đo

- **Unit & Regression Tests:**
  - `python -m unittest discover -s tests -v`: **23/23 passed** (`0.545s`).
  - `python -O -m unittest discover -s tests -v`: **23/23 passed** (`0.614s`).
- **Đợt đo chính (`data/raw.jsonl`, 12 đề × 3 lượt = 36 lượt):**
  - Lỗi gọi API: **0** | `PASS`: **10** | `FAIL`: **26** | Pass rate theo lượt: **27.8%** (`10/36`).
  - Lọc trùng `PASS` trong cùng đề: loại **4** `DUPLICATE_PASS`, giữ **6** mẫu (`accepted.jsonl`), loại **30** mẫu (`rejected.jsonl`).
  - Theo độ khó: `easy` **50.0%** (`6/12`), `medium` **33.3%** (`4/12`), `hard` **0.0%** (`0/12`); **1/12** đề (`medium_02`) có cả `PASS` lẫn `FAIL`.
  - Phân tích đa lỗi (`reports/error_analysis.md`): **19/26** lượt `FAIL` vi phạm nhiều ràng buộc cùng lúc (`18` thiếu thiết bị, `16` thiếu sức chứa, `12` trùng nhóm, `6` sai ca buổi, `5` trùng phòng, `3` phòng đóng cửa).
- **Đối chứng prompt & model (`reports/ablation_comparison.md`):**
  - `lightning_v2_checklist`: **3/12** `PASS` (`25.0%`); `super_vl_v1_baseline`: **2/12** `PASS` (`16.7%`); `gemma4_26b_v1_baseline`: **12** lỗi API (chưa đo được).
- **Hiệu chỉnh độ khó trên `v2` (`reports/difficulty_calibration.md`, 6 seed mới × 3 lượt/cấu hình):**
  - `v2_hard`: **0/18** `PASS` (`0.0%`), **0/6** đề có cả `PASS` và `FAIL`.
  - `v2_hard_relaxed` (`+1` ca được phép mỗi buổi): **2/18** `PASS` (`11.1%`), **1/6** đề (seed `4010`: `2/3` `PASS`) có cả `PASS` và `FAIL`.

## 5. Công cụ AI đã dùng

**Antigravity**, sử dụng vào các công việc:
- Hỗ trợ viết mã Python (`src/`, `scripts/`), xây dựng bộ unit/regression test (`tests/`), và tổng hợp các tệp báo cáo trong `reports/` dựa trên kết quả chạy thực tế. Toàn bộ luật chấm, ca đánh lừa và số liệu đều được chạy kiểm chứng offline từ log gốc.

## 6. Tự đánh giá & Bài học kinh nghiệm

- **Tự đánh giá:** Hoàn thành đầy đủ mã nguồn environment, verifier, bộ đề `v1`/`v2`, dữ liệu đo thật, pipeline tái chấm offline và các báo cáo đối chiếu theo 4 tiêu chí `RUBRIC.md`; mọi kiểm tra tính nhất quán đều chạy được lại hoàn toàn offline và bảo toàn hash của dữ liệu gốc.
- **Bài học kinh nghiệm:**
  - Với reasoning model (`nvidia/nemotron-3.5-lightning:free`), cần kiểm tra pilot trước để phát hiện hiện tượng tiêu hết `max_tokens` vào suy luận ẩn trước khi xuất JSON.
  - Phải kiểm tra định dạng chặt chẽ từ tầng parser (`object_pairs_hook` chặn khóa JSON trùng) và đối chiếu verifier với oracle độc lập trên toàn bộ không gian ứng viên nhỏ để tránh lỗ hổng chấm sót hoặc chấm oan.
  - Trong bài toán tổ hợp, nhãn độ khó sinh đề chỉ phản ánh cấu hình tham số; cần đo số nghiệm khả thi và thử hiệu chỉnh ràng buộc để tạo vùng độ khó trung gian có cả `PASS` lẫn `FAIL`.
