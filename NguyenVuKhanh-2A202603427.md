## NguyenVuKhanh-2A202603427

### Phần việc phụ trách

Thực hiện cả hai phần của Lab 19 trong thư mục `submission/`:
- **Phần 1 (Environment & Verifier):** `submission/src/models.py`, `submission/src/env.py`, `submission/src/solver.py`, `submission/src/verifier.py`, `submission/scripts/run_adversarial.py`, `submission/scripts/run_exhaustive.py`, `submission/tests/test_verifier.py`, `submission/tests/test_env_solver.py`.
- **Phần 2 (Sinh đề, Chạy model, Lọc dataset, Báo cáo & README):** `submission/src/runner.py`, `submission/src/pipeline.py`, `submission/scripts/generate_tasks.py`, `submission/scripts/run_eval.py`, `submission/scripts/process_logs.py`, `submission/scripts/run_ablation.py`, `submission/scripts/analyze_errors.py`, `submission/scripts/run_calibration.py`, `submission/tests/test_pipeline.py`, `submission/tests/test_calibration.py`, `submission/README.md`.

### Đóng góp cụ thể

- **Task & Verifier:** `ClassroomSchedulingEnv` (`v1` tái lập thí nghiệm gốc, `v2` sửa lỗi lấy mẫu ca lặp và hỗ trợ `extra_allowed_slots`) cùng bộ giải quay lui MRV độc lập `solve_task()` lọc đề vô nghiệm (loại 19 đề ở `v1`, 20 đề ở `v2`, 26 seed ở đợt hiệu chỉnh). `verify_schedule()` kiểm tra đủ 7 ràng buộc cứng (đủ buổi học duy nhất, mã phòng hợp lệ, ca thuộc cả `allowed_slots` và `open_slots`, sức chứa `capacity >= size`, thiết bị, không trùng phòng, không trùng nhóm sinh viên) và dùng `object_pairs_hook` chặn khóa JSON trùng (`DUPLICATE_JSON_KEY`).
- **Ca đã thử lừa & vá/kiểm chứng:** Thử 10 ca đánh lừa (lịch rỗng, bỏ sót buổi, lặp mã buổi, phòng bịa, trùng phòng, thiếu thiết bị, JSON khóa trùng, tự khai `PASS` dù sai sức chứa, trùng nhóm khác phòng, ca nhiều nghiệm) đạt `10/10` khớp kỳ vọng (`submission/reports/verifier_cases.md`), và đối chiếu vét cạn `80` lịch ứng viên với `independent_naive_oracle` đạt `0/80` bất đồng (`submission/reports/exhaustive_check.md`).
- **Dataset & Thí nghiệm:**
  - Đợt đo chính (`submission/data/raw.jsonl`, model `nvidia/nemotron-3.5-lightning:free`, `temperature=0.7`, `max_tokens=1024`, `reasoning_enabled=False`): `36` lượt (12 đề × 3 lượt), `0` lỗi API, `10` `PASS`, `26` `FAIL` (`27.8%`), khử `4` bản `PASS` trùng để giữ `6` mẫu trong `submission/data/accepted.jsonl` và loại `30` mẫu trong `submission/data/rejected.jsonl` (`1/12` đề có cả `PASS` và `FAIL`).
  - Thí nghiệm bổ sung: đối chứng prompt/model `36` lượt (`submission/data/ablation_raw.jsonl`), phân tích đa lỗi (`19/26` lượt `FAIL` mắc nhiều lỗi), và hiệu chỉnh độ khó `v2` (`submission/data/calibration/raw.jsonl`, 6 seed mới × 2 cấu hình × 3 lượt = `36` lượt: `v2_hard` `0/18` vs `v2_hard_relaxed` `2/18`, `1/6` đề có cả `PASS` và `FAIL`).
- **Công khai AI coding assistant:** Có sử dụng AI coding assistant (Antigravity) để hỗ trợ viết mã Python, bổ sung unit/regression test và tổng hợp báo cáo; mọi số liệu đều được kiểm chứng offline từ log gốc.

### Bằng chứng

- **Tệp & Commit:** [submission/README.md](submission/README.md), [submission/reports/dataset_stats.md](submission/reports/dataset_stats.md), [submission/reports/error_analysis.md](submission/reports/error_analysis.md), [submission/reports/difficulty_calibration.md](submission/reports/difficulty_calibration.md); chuỗi commit `f004b2e`, `c836e31`, `3012c8c`, `3715749`, `72c7cbe`.
- **Lệnh chạy lại offline (từ `submission/`):**
  - `python -m unittest discover -s tests -v` và `python -O -m unittest discover -s tests -v` (`23/23` test đạt).
  - `python scripts/process_logs.py --raw data/raw.jsonl --accepted scratch/acc.jsonl --rejected scratch/rej.jsonl --report scratch/stats.md` (tái tính ra `36` lượt, `10` `PASS`, `26` `FAIL`, `4` `PASS` trùng, `6` giữ, `30` loại).
- **Phần chưa chạy:** Chưa chạy đợt đo 12 đề mới trên `v2` (`submission/data/v2/tasks.jsonl`); trong bảng đối chứng, `google/gemma-4-26b-a4b-it:free` gặp `12` lỗi API với payload `reasoning.enabled=False` nên chưa đo được tỷ lệ đúng.
