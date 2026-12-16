-- Migration nâng cấp an toàn cho DB cục bộ: hỗ trợ câu hỏi nhiều ý (Cha - Con)
-- Không xóa hay làm mất dữ liệu câu hỏi đơn hiện có.

ALTER TABLE cau_hoi
    ADD COLUMN IF NOT EXISTS ma_cau_cha BIGINT REFERENCES cau_hoi(ma_cau_hoi) ON DELETE CASCADE,
    ADD COLUMN IF NOT EXISTS thu_tu_y   SMALLINT;

CREATE INDEX IF NOT EXISTS idx_cau_hoi_cha
    ON cau_hoi (ma_cau_cha)
    WHERE ma_cau_cha IS NOT NULL;
