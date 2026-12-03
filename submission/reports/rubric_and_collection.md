# Chi tiết Kỹ thuật, Thu thập Tùy chọn & Đối chiếu Rubric

## 1. Đối chiếu 4 tiêu chí `RUBRIC.md`
| Tiêu chí | Bằng chứng cụ thể |
|---|---|
| **Verifier** | `src/verifier.py` chấm xác định 7 ràng buộc cứng, từ chối khóa JSON trùng (`object_pairs_hook`), kiểm tra kiểu dữ liệu. `21/21` unit test đạt cả ở chế độ thường lẫn `python -O`; đối chiếu vét cạn `80` lịch ứng viên với `independent_naive_oracle` đạt `0` bất đồng (`reports/exhaustive_check.md`). |
| **Tự thử lừa** | `scripts/run_adversarial.py` thử 10 ca có mục đích (lịch rỗng, bỏ sót buổi, lặp mã buổi, phòng bịa, trùng phòng, thiếu thiết bị, JSON khóa trùng, tự khai `PASS` dù sai sức chứa, trùng nhóm khác phòng, và ca nhiều nghiệm): `10/10` khớp (`reports/verifier_cases.md`). |
| **Số liệu** | `scripts/process_logs.py` kiểm tra đường dẫn riêng biệt, ghi tệp tạm nguyên tử (`os.replace`), không phụ thuộc `assert`, truy ngược 100% `raw_id` về `data/raw.jsonl` (`reports/dataset_stats.md`). Phân tích đa lỗi & số nghiệm ở `reports/error_analysis.md`. |
| **Ý tưởng & Giới hạn** | Bài toán CSP xếp lịch nhiều ràng buộc. Nêu rõ lỗi bộ sinh `v1` (`23` trường hợp ngoài khoảng ca trên `11` đề, đã giữ `v1` để tái lập và sửa ở `v2`), hạn chế chỉ `1/12` đề có cả `PASS` lẫn `FAIL`, và phân biệt ghi chú pilot với số liệu kiểm chứng được. |

## 2. Hướng dẫn thu thập thêm (tùy chọn, không ghi đè log đã nộp)
```powershell
Set-Location submission
# Sao chép .env.example thành .env và điền OPENROUTER_API_KEY
python scripts/run_eval.py --tasks data/v2/tasks.jsonl --out data/new_runs/raw_v2.jsonl run --provider openrouter --trials 3
python scripts/process_logs.py --tasks data/v2/tasks.jsonl --raw data/new_runs/raw_v2.jsonl --accepted data/new_runs/accepted.jsonl --rejected data/new_runs/rejected.jsonl --report data/new_runs/stats.md
```
