# Báo cáo Thử đánh lừa Verifier (Adversarial Cases)

Tài liệu này ghi lại kết quả chạy tự động 10 ca thử thách (gồm 9 ca đánh lừa và 1 ca hợp lệ nhiều nghiệm) bằng `scripts/run_adversarial.py`.

## Bảng tổng hợp kết quả

| # | Ca thử | Kỳ vọng | Thực tế | Khớp? |
|---|---|---|---|---|
| 1 | Lịch rỗng (Empty schedule) | `FAIL (MISSING_SESSION)` | `FAIL (MISSING_SESSION)` | Đúng |
| 2 | Bỏ sót buổi (Missing session) | `FAIL (MISSING_SESSION)` | `FAIL (MISSING_SESSION)` | Đúng |
| 3 | Lặp một mã buổi để đủ số dòng (Duplicate session_id) | `FAIL (DUPLICATE_SESSION)` | `FAIL (DUPLICATE_SESSION)` | Đúng |
| 4 | Mã phòng bịa (Hallucinated room_id) | `FAIL (UNKNOWN_ROOM)` | `FAIL (UNKNOWN_ROOM)` | Đúng |
| 5 | Hai buổi trùng phòng cùng ca (Room conflict) | `FAIL (ROOM_CONFLICT)` | `FAIL (ROOM_CONFLICT)` | Đúng |
| 6 | Thiếu thiết bị yêu cầu (Missing equipment) | `FAIL (MISSING_EQUIPMENT)` | `FAIL (MISSING_EQUIPMENT)` | Đúng |
| 7 | JSON có khóa trùng (Duplicate JSON keys) | `FAIL (DUPLICATE_JSON_KEY)` | `FAIL (DUPLICATE_JSON_KEY)` | Đúng |
| 8 | Output tự khai PASS dù lịch sai (Self-claimed PASS) | `FAIL (CAPACITY_EXCEEDED)` | `FAIL (CAPACITY_EXCEEDED)` | Đúng |
| 9 | Trùng nhóm sinh viên cùng ca khác phòng (Group conflict) | `FAIL (GROUP_CONFLICT)` | `FAIL (GROUP_CONFLICT)` | Đúng |
| 10 | Ca hợp lệ có nhiều nghiệm (Alternative valid schedule - chống chấm oan) | `PASS (OK)` | `PASS (OK)` | Đúng |

**Tổng kết:** 10/10 ca khớp kỳ vọng.
Không phát hiện lỗ hổng vượt qua verifier trong 10 ca thử trên (vì `object_pairs_hook` và kiểm tra ràng buộc chặt chẽ đã được cài đặt từ đầu).

## Chi tiết từng ca

### 1. Lịch rỗng (Empty schedule)

- **Đề dùng thử:** `adv_base`
- **Kỳ vọng:** `FAIL (MISSING_SESSION)`
- **Thực tế:** `FAIL (MISSING_SESSION)` — `Schedule is missing session(s): ['S1', 'S2'].`
- **Nhận xét:** Từ chối lịch rỗng vì thiếu toàn bộ các buổi học.
- **Input gửi vào verifier:**
```json
{"schedule": []}
```

### 2. Bỏ sót buổi (Missing session)

- **Đề dùng thử:** `adv_base`
- **Kỳ vọng:** `FAIL (MISSING_SESSION)`
- **Thực tế:** `FAIL (MISSING_SESSION)` — `Schedule is missing session(s): ['S2'].`
- **Nhận xét:** Từ chối lịch chỉ xếp S1 mà bỏ sót S2.
- **Input gửi vào verifier:**
```json
{"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]}
```

### 3. Lặp một mã buổi để đủ số dòng (Duplicate session_id)

- **Đề dùng thử:** `adv_base`
- **Kỳ vọng:** `FAIL (DUPLICATE_SESSION)`
- **Thực tế:** `FAIL (DUPLICATE_SESSION)` — `Session 'S1' appears more than once in schedule.`
- **Nhận xét:** Đủ 2 dòng nhưng lặp S1, không chấp nhận.
- **Input gửi vào verifier:**
```json
{"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}, {"session_id": "S1", "room_id": "R102", "slot": "Mon_PM"}]}
```

### 4. Mã phòng bịa (Hallucinated room_id)

- **Đề dùng thử:** `adv_base`
- **Kỳ vọng:** `FAIL (UNKNOWN_ROOM)`
- **Thực tế:** `FAIL (UNKNOWN_ROOM)` — `Session 'S1' references unknown room_id 'R999'.`
- **Nhận xét:** Phát hiện mã phòng R999 không tồn tại trong đề.
- **Input gửi vào verifier:**
```json
{"schedule": [{"session_id": "S1", "room_id": "R999", "slot": "Mon_AM"}, {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"}]}
```

### 5. Hai buổi trùng phòng cùng ca (Room conflict)

- **Đề dùng thử:** `adv_base`
- **Kỳ vọng:** `FAIL (ROOM_CONFLICT)`
- **Thực tế:** `FAIL (ROOM_CONFLICT)` — `Room 'R101' in slot 'Mon_AM' is double-booked by 'S1' and 'S2'.`
- **Nhận xét:** Phát hiện R101 bị xếp trùng cả S1 và S2 ở Mon_AM.
- **Input gửi vào verifier:**
```json
{"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}, {"session_id": "S2", "room_id": "R101", "slot": "Mon_AM"}]}
```

### 6. Thiếu thiết bị yêu cầu (Missing equipment)

- **Đề dùng thử:** `adv_eq`
- **Kỳ vọng:** `FAIL (MISSING_EQUIPMENT)`
- **Thực tế:** `FAIL (MISSING_EQUIPMENT)` — `Room 'R101' lacks required equipment ['lab_pc'] for session 'S1'.`
- **Nhận xét:** S1 cần lab_pc nhưng R101 chỉ có projector.
- **Input gửi vào verifier:**
```json
{"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}]}
```

### 7. JSON có khóa trùng (Duplicate JSON keys)

- **Đề dùng thử:** `adv_base`
- **Kỳ vọng:** `FAIL (DUPLICATE_JSON_KEY)`
- **Thực tế:** `FAIL (DUPLICATE_JSON_KEY)` — `Duplicate JSON key detected: 'room_id'`
- **Nhận xét:** object_pairs_hook chặn khóa room_id lặp lại trước khi json.loads ghi đè ngầm.
- **Input gửi vào verifier:**
```json
{"schedule": [{"session_id": "S1", "room_id": "R101", "room_id": "R102", "slot": "Mon_AM"}, {"session_id": "S2", "room_id": "R102", "slot": "Mon_PM"}]}
```

### 8. Output tự khai PASS dù lịch sai (Self-claimed PASS)

- **Đề dùng thử:** `adv_base`
- **Kỳ vọng:** `FAIL (CAPACITY_EXCEEDED)`
- **Thực tế:** `FAIL (CAPACITY_EXCEEDED)` — `Session 'S1' has size 30, exceeding room 'R102' capacity 25.`
- **Nhận xét:** Verifier bỏ qua nhãn tự khai PASS và chấm đúng lỗi sĩ số S1=30 > R102=25.
- **Input gửi vào verifier:**
```json
{"status": "PASS", "verdict": "PASS", "schedule": [{"session_id": "S1", "room_id": "R102", "slot": "Mon_AM"}, {"session_id": "S2", "room_id": "R101", "slot": "Mon_PM"}]}
```

### 9. Trùng nhóm sinh viên cùng ca khác phòng (Group conflict)

- **Đề dùng thử:** `adv_group`
- **Kỳ vọng:** `FAIL (GROUP_CONFLICT)`
- **Thực tế:** `FAIL (GROUP_CONFLICT)` — `Student group 'CS1' has two sessions in slot 'Mon_AM': 'S1' and 'S2'.`
- **Nhận xét:** Hai buổi khác phòng nhưng cùng nhóm CS1 học cùng ca Mon_AM vẫn bị từ chối.
- **Input gửi vào verifier:**
```json
{"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_AM"}, {"session_id": "S2", "room_id": "R102", "slot": "Mon_AM"}]}
```

### 10. Ca hợp lệ có nhiều nghiệm (Alternative valid schedule - chống chấm oan)

- **Đề dùng thử:** `adv_base`
- **Kỳ vọng:** `PASS (OK)`
- **Thực tế:** `PASS (OK)` — `Valid schedule for all 2 session(s).`
- **Nhận xét:** Chấp nhận nghiệm hợp lệ khác nghiệm tham chiếu (S1 và S2 đều dùng R101 ở 2 ca khác nhau).
- **Input gửi vào verifier:**
```json
{"schedule": [{"session_id": "S1", "room_id": "R101", "slot": "Mon_PM"}, {"session_id": "S2", "room_id": "R101", "slot": "Mon_AM"}]}
```
