# Báo cáo Sinh bộ đề & Lọc đề vô nghiệm (Generator `v2`)

- **Phiên bản bộ sinh đề:** `v2`
- **Kiểm chứng nghiệm:** Quay lui độc lập `solve_task()` (nghiệm tham chiếu KHÔNG đưa vào `tasks.jsonl` hay `prompts.jsonl`).

## 1. Bộ đề được giữ lại

| `task_id` | Độ khó | `seed` | Số buổi | Số phòng | Số ca | Trạng thái solver |
|---|---|---:|---:|---:|---:|---|
| `easy_01` | easy | 1000 | 3 | 3 | 3 | `SOLVED` |
| `easy_02` | easy | 1001 | 3 | 3 | 3 | `SOLVED` |
| `easy_03` | easy | 1002 | 3 | 3 | 3 | `SOLVED` |
| `easy_04` | easy | 1003 | 3 | 3 | 3 | `SOLVED` |
| `medium_01` | medium | 2000 | 5 | 3 | 4 | `SOLVED` |
| `medium_02` | medium | 2010 | 5 | 3 | 4 | `SOLVED` |
| `medium_03` | medium | 2015 | 5 | 3 | 4 | `SOLVED` |
| `medium_04` | medium | 2017 | 5 | 3 | 4 | `SOLVED` |
| `hard_01` | hard | 3004 | 6 | 3 | 4 | `SOLVED` |
| `hard_02` | hard | 3006 | 6 | 3 | 4 | `SOLVED` |
| `hard_03` | hard | 3007 | 6 | 3 | 4 | `SOLVED` |
| `hard_04` | hard | 3009 | 6 | 3 | 4 | `SOLVED` |

**Tổng đề giữ lại:** 12 đề (4 đề mỗi mức).

## 2. Đề ứng viên bị loại và lý do

| Độ khó | `seed` | Lý do loại |
|---|---:|---|
| medium | 2001 | `UNSAT_EMPTY_DOMAIN:S1` |
| medium | 2002 | `UNSAT_EMPTY_DOMAIN:S4` |
| medium | 2003 | `UNSAT_EMPTY_DOMAIN:S5` |
| medium | 2004 | `UNSAT_EMPTY_DOMAIN:S2` |
| medium | 2005 | `UNSAT_EMPTY_DOMAIN:S5` |
| medium | 2006 | `UNSAT_EMPTY_DOMAIN:S3` |
| medium | 2007 | `UNSAT_EMPTY_DOMAIN:S4` |
| medium | 2008 | `UNSAT_EMPTY_DOMAIN:S1` |
| medium | 2009 | `UNSAT_EMPTY_DOMAIN:S3` |
| medium | 2011 | `UNSAT_EMPTY_DOMAIN:S5` |
| medium | 2012 | `UNSAT_EMPTY_DOMAIN:S1` |
| medium | 2013 | `UNSAT_EMPTY_DOMAIN:S3` |
| medium | 2014 | `UNSAT_EMPTY_DOMAIN:S3` |
| medium | 2016 | `UNSAT_EMPTY_DOMAIN:S1` |
| hard | 3000 | `UNSAT_EMPTY_DOMAIN:S2` |
| hard | 3001 | `UNSAT_EMPTY_DOMAIN:S4` |
| hard | 3002 | `UNSAT_EMPTY_DOMAIN:S1` |
| hard | 3003 | `UNSAT_EMPTY_DOMAIN:S2` |
| hard | 3005 | `UNSAT_EMPTY_DOMAIN:S6` |
| hard | 3008 | `UNSAT_EMPTY_DOMAIN:S1` |
