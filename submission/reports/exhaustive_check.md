# Đối chiếu Verifier bằng Liệt kê Toàn bộ trên Đề nhỏ

Để kiểm chứng độ tin cậy của `verify_schedule` không chỉ trên vài test thủ công, `scripts/run_exhaustive.py` liệt kê **toàn bộ** lịch ứng viên `(số_phòng × số_ca)^số_buổi` trên các đề nhỏ và đối chiếu `verify_schedule` với `independent_naive_oracle` (viết độc lập hoàn toàn, không dùng chung hàm kiểm luật).

| Đề | Số buổi | Số phòng | Số ca | Tổng lịch ứng viên | Số lịch hợp lệ | Số lịch sai | Số bất đồng thực đo |
|---|---:|---:|---:|---:|---:|---:|---:|
| `small_1` | 2 | 2 | 2 | 16 | 4 | 12 | 0 |
| `small_2` | 3 | 2 | 2 | 64 | 4 | 60 | 0 |

**Tổng cộng:** Đã kiểm tra `80` lịch ứng viên; số bất đồng giữa `verify_schedule` và oracle độc lập = **`0`**.
