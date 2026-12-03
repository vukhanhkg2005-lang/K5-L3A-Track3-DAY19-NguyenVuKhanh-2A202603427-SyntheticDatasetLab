# So sánh Biến thể Prompt & Chéo nhiều Model Miễn phí (Tái chấm Offline)

Báo cáo được tái chấm offline hoàn toàn từ `data/raw.jsonl` và `data/ablation_raw.jsonl` (không gọi lại API).
- **Baseline (`data/raw.jsonl`):** `0/36` dòng có nhãn lưu sẵn, `36` dòng thiếu nhãn -> chưa đối chiếu được với nhãn lưu sẵn (vẫn tái chấm toàn bộ từ `raw_response` để tính số liệu).
- **Ablation (`data/ablation_raw.jsonl`):** `36/36` dòng có nhãn lưu sẵn, `0` dòng thiếu nhãn, bất đồng trên các dòng đối chiếu được = `0/36`.

| Nhánh | Model | Prompt | Lượt (Đủ đề) | Lỗi API | Pass rate | Easy | Medium | Hard | Lỗi chính |
|---|---|---|---:|---:|---|---|---|---|---|
| `lightning_v1_baseline` | `nvidia/nemotron-3.5-lightning:free` | `v1` | 36 (12/12 đề) | 0 | 27.8% (10/36) | 6/12 | 4/12 | 0/12 | MISSING_EQUIPMENT:10, CAPACITY_EXCEEDED:10, SLOT_NOT_ALLOWED:5 |
| `lightning_v2_checklist` | `nvidia/nemotron-3.5-lightning:free` | `v2` | 12 (12/12 đề) | 0 | 25.0% (3/12) | 2/4 | 1/4 | 0/4 | MISSING_EQUIPMENT:3, CAPACITY_EXCEEDED:3, SLOT_NOT_ALLOWED:3 |
| `super_vl_v1_baseline` | `nvidia/nemotron-3.5-super-vl:free` | `v1` | 12 (12/12 đề) | 0 | 16.7% (2/12) | 2/4 | 0/4 | 0/4 | GROUP_CONFLICT:3, MISSING_EQUIPMENT:2, CAPACITY_EXCEEDED:2 |
| `gemma4_26b_v1_baseline` | `google/gemma-4-26b-a4b-it:free` | `v1` | 12 (12/12 đề) | 12 | chưa đo được (toàn lỗi API) | 0/0 (err=4) | 0/0 (err=4) | 0/0 (err=4) | — |

## Ghi chú phương pháp & giới hạn

- Lỗi API được tách riêng khỏi `FAIL` và không tính vào mẫu số `PASS + FAIL` (vì vậy nhánh Gemma với `12` lỗi API được ghi là chưa đo được tỷ lệ đúng).
- Nhánh chính (`lightning_v1_baseline`) chạy 3 lượt/đề (36 lượt), trong khi mỗi nhánh bổ sung chạy 1 lượt/đề (12 lượt). Không kết luận model nào tốt hơn chỉ từ thí nghiệm nhỏ có số lượt khác nhau này.
