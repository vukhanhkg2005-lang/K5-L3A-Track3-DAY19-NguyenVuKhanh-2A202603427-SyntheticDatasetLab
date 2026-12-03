# Phân tích Lỗi Đa chiều & Số nghiệm Khả thi

Báo cáo này bổ sung cho `reports/dataset_stats.md` (vốn chỉ đếm mã lỗi đầu tiên khi `verify_schedule()` dừng sớm) bằng cách liệt kê **toàn bộ** loại vi phạm trên mỗi lượt `FAIL` đọc được (mỗi loại tính tối đa 1 lần/lượt).

## 1. Phân bố mọi loại vi phạm trên các lượt FAIL

- **Tổng lượt `FAIL` phân tích (mẫu số):** `26`
- **Lỗi cấu trúc (không đọc được thành danh sách lịch đầy đủ):** `0` / `26`
- **Lượt `FAIL` vi phạm nhiều hơn 1 loại ràng buộc cùng lúc:** `19` / `26`

| Loại vi phạm | Số lượt `FAIL` có vi phạm này | Tỷ lệ trên 26 lượt `FAIL` |
|---|---:|---:|
| `MISSING_EQUIPMENT` | 18 | 69.2% |
| `CAPACITY_EXCEEDED` | 16 | 61.5% |
| `GROUP_CONFLICT` | 12 | 46.2% |
| `SLOT_NOT_ALLOWED` | 6 | 23.1% |
| `ROOM_CONFLICT` | 5 | 19.2% |
| `ROOM_CLOSED` | 3 | 11.5% |

*Giải thích:* Tổng số lượt theo từng loại (`60`) lớn hơn số lượt `FAIL` (`26`) vì một lịch sai thường vi phạm đồng thời nhiều ràng buộc độc lập (có `19/26` lượt mắc từ 2 loại lỗi trở lên).

### Ví dụ mẫu thật vi phạm nhiều loại lỗi cùng lúc
- **`raw_id`:** `hard_02__t2__2026-12-03T04:24:13Z`
- **Các loại vi phạm (5 loại):** `CAPACITY_EXCEEDED, GROUP_CONFLICT, MISSING_EQUIPMENT, ROOM_CLOSED, SLOT_NOT_ALLOWED`
- **Chi tiết:**
  - S1: slot Mon_AM not in allowed_slots.
  - S2: size 49 > R101 cap 40.
  - S2: R101 missing equipment ['smartboard'].
  - S6: room R102 closed in Tue_PM.
  - Group CS2 in Mon_PM shared by ['S4', 'S5'].

## 2. Số nghiệm khả thi của từng đề & Thảo luận nhãn độ khó

| `task_id` | Độ khó (nhãn sinh đề) | Số buổi | Số nghiệm khả thi | Kết quả model (PASS/Tổng) |
|---|---|---:|---:|---|
| `easy_01` | easy | 3 | 52 | 3/3 |
| `easy_02` | easy | 3 | 4 | 0/3 |
| `easy_03` | easy | 3 | 132 | 3/3 |
| `easy_04` | easy | 3 | 5 | 0/3 |
| `medium_01` | medium | 5 | 226 | 0/3 |
| `medium_02` | medium | 5 | 1020 | 1/3 |
| `medium_03` | medium | 5 | 258 | 3/3 |
| `medium_04` | medium | 5 | 456 | 0/3 |
| `hard_01` | hard | 6 | 76 | 0/3 |
| `hard_02` | hard | 6 | 93 | 0/3 |
| `hard_03` | hard | 6 | 308 | 0/3 |
| `hard_04` | hard | 6 | 1 | 0/3 |

### Nhận xét về độ khó thực tế và tín hiệu phân biệt
- Nhãn `easy` / `medium` / `hard` chỉ là **cấu hình sinh đề** (số buổi, độ chặt sức chứa, số ca mở cửa), không đồng nghĩa trực tiếp với số nghiệm ít hay nhiều ở từng đề riêng lẻ: `hard_04` chỉ có `1` nghiệm duy nhất (`0/3` PASS), `easy_02` chỉ có `4` nghiệm (`0/3` PASS), trong khi `medium_02` có `1020` nghiệm (`1/3` PASS) và `medium_03` có `258` nghiệm (`3/3` PASS).
- Trong đợt đo 36 lượt, chỉ `1/12` đề (`medium_02`) cho cả `PASS` lẫn `FAIL`, còn lại `3` đề `PASS` toàn bộ và `8` đề `FAIL` toàn bộ. Theo nguyên lý Lab 19, để tăng số đề có tín hiệu phân biệt cao hơn cho các vòng sau (mà không sửa tập đo đã chốt), nên bổ sung thêm đề ở vùng độ khó trung gian.
