# EmuX: quy ước cho AI

- **Đọc trước khi làm:**
  - [.agent/context.md](.agent/context.md): trạng thái hiện tại và quy tắc làm việc.
  - [.agent/log.md](.agent/log.md): lịch sử, gồm cả việc đã thất bại.
- **Mỗi lần cập nhật EmuX** (code, core, workflow, build) phải thêm một dòng vào đầu khối trong `.agent/log.md`.
  - Ghi cả việc thất bại hoặc bỏ dở (`✗`, `~`), kèm lý do và đầu mối để làm tiếp.
  - Mỗi việc một dòng, viết ngắn.
- **Khi trạng thái thay đổi** (cấu hình core, nhánh, quyết định của người dùng), sửa luôn mục tương ứng trong `.agent/context.md`.
  - Sửa đè cho đúng hiện tại, không cộng dồn lịch sử. Lịch sử để ở log.
- Đưa phần sửa `.agent/` vào cùng commit với thay đổi đó.
