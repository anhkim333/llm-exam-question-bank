-- 1. extension pgvector .
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. nhóm bảng cấu trúc học thuật .
CREATE TABLE mon_hoc (
    ma_mon_hoc  VARCHAR(20)  PRIMARY KEY,
    ten_mon_hoc VARCHAR(100) NOT NULL,
    mo_ta       TEXT
);

CREATE TABLE chuong (
    ma_chuong  INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ma_mon_hoc VARCHAR(20)  NOT NULL REFERENCES mon_hoc(ma_mon_hoc),
    ten_chuong VARCHAR(200) NOT NULL,
    thu_tu     INT          NOT NULL DEFAULT 1
);

CREATE TABLE muc_do_bloom (
    ma_muc_do  SMALLINT     PRIMARY KEY,
    ten_muc_do VARCHAR(50)  NOT NULL,
    mo_ta      VARCHAR(250)
);

-- 3. nhóm bảng ngân hàng câu hỏi .
CREATE TABLE cau_hoi (
    ma_cau_hoi      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ma_chuong       INT          NOT NULL REFERENCES chuong(ma_chuong),
    ma_muc_do       SMALLINT     NOT NULL REFERENCES muc_do_bloom(ma_muc_do),
    noi_dung        TEXT         NOT NULL,
    dap_an          JSONB,
    ma_bam          CHAR(64)     NOT NULL,
    vector_noi_dung vector(768),
    ten_model       VARCHAR(100),
    ngay_tao        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    trang_thai      BOOLEAN      NOT NULL DEFAULT TRUE
);

CREATE UNIQUE INDEX uq_cau_hoi_ma_bam
    ON cau_hoi (ma_bam)
    WHERE trang_thai = TRUE;


CREATE INDEX idx_cau_hoi_vector
    ON cau_hoi USING hnsw (vector_noi_dung vector_cosine_ops);

-- 4. Đề thi và câu hỏi .
CREATE TABLE de_thi (
    ma_de_thi         VARCHAR(30)  PRIMARY KEY,
    ma_mon_hoc        VARCHAR(20)  NOT NULL REFERENCES mon_hoc(ma_mon_hoc),
    tieu_de           VARCHAR(200) NOT NULL,
    thoi_gian_lam_bai INT          NOT NULL,
    tong_so_cau       INT          NOT NULL,
    ngay_tao          TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE chi_tiet_de_thi (
    ma_de_thi  VARCHAR(30) NOT NULL REFERENCES de_thi(ma_de_thi) ON DELETE CASCADE,
    ma_cau_hoi BIGINT      NOT NULL REFERENCES cau_hoi(ma_cau_hoi),
    thu_tu     INT         NOT NULL,
    diem       NUMERIC(5,2),
    PRIMARY KEY (ma_de_thi, ma_cau_hoi)
);


-- 5. lịch sử kiểm tra trùng .
CREATE TABLE lich_su_kiem_tra_trung (
    ma_lich_su         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ma_cau_hoi_goc     BIGINT       REFERENCES cau_hoi(ma_cau_hoi),
    noi_dung_kiem_tra  TEXT         NOT NULL,
    ma_cau_hoi_trung   BIGINT       NOT NULL REFERENCES cau_hoi(ma_cau_hoi),
    diem_tuong_dong    NUMERIC(5,4) NOT NULL,
    thuat_toan_su_dung VARCHAR(50)  NOT NULL,
    ngay_kiem_tra      TIMESTAMPTZ  NOT NULL DEFAULT now()
);


-- 6. dữ liệu mẫu .
INSERT INTO muc_do_bloom (ma_muc_do, ten_muc_do, mo_ta) VALUES
    (1, 'Nhận biết',     'Ghi nhớ, nhắc lại khái niệm và định nghĩa cơ bản'),
    (2, 'Thông hiểu',    'Giải thích, so sánh, diễn đạt lại bằng lời của mình'),
    (3, 'Vận dụng',      'Áp dụng kiến thức để giải quyết bài toán cụ thể'),
    (4, 'Vận dụng cao',  'Phân tích, tổng hợp, tối ưu hóa tình huống phức tạp');

INSERT INTO mon_hoc (ma_mon_hoc, ten_mon_hoc, mo_ta) VALUES
    ('INT1234', 'Cấu trúc dữ liệu và Giải thuật', 'Môn học về cấu trúc dữ liệu và phân tích thuật toán'),
    ('INT1332', 'Cơ sở dữ liệu',                  'Môn học về mô hình quan hệ, SQL và chuẩn hóa dữ liệu');

INSERT INTO chuong (ma_mon_hoc, ten_chuong, thu_tu) VALUES
    ('INT1234', 'Chương 1: Ngăn xếp và Hàng đợi',        1),
    ('INT1234', 'Chương 2: Thuật toán sắp xếp và tìm kiếm', 2),
    ('INT1332', 'Chương 1: Mô hình quan hệ và SQL cơ bản', 1);