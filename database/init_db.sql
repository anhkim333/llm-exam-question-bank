CREATE EXTENSION IF NOT EXISTS vector;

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

CREATE TABLE cau_hoi (
    ma_cau_hoi      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ma_chuong       INT          NOT NULL REFERENCES chuong(ma_chuong),
    ma_muc_do       SMALLINT     NOT NULL REFERENCES muc_do_bloom(ma_muc_do),
    noi_dung        TEXT         NOT NULL,
    dap_an          JSONB,
    ma_bam          CHAR(64)     NOT NULL,
    vector_noi_dung vector(768),
    ten_model       VARCHAR(100),
    ma_cau_cha      BIGINT       REFERENCES cau_hoi(ma_cau_hoi) ON DELETE CASCADE,
    thu_tu_y        SMALLINT,
    ngay_tao        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    trang_thai      BOOLEAN      NOT NULL DEFAULT TRUE
);

CREATE TABLE de_thi (
    ma_de_thi         VARCHAR(30)  PRIMARY KEY,
    ma_mon_hoc        VARCHAR(20)  NOT NULL REFERENCES mon_hoc(ma_mon_hoc),
    tieu_de           VARCHAR(200) NOT NULL,
    thoi_gian_lam_bai INT          NOT NULL,
    tong_so_cau       INT          NOT NULL,
    ngay_tao          TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chi_tiet_de_thi (
    ma_de_thi  VARCHAR(30) NOT NULL REFERENCES de_thi(ma_de_thi) ON DELETE CASCADE,
    ma_cau_hoi BIGINT      NOT NULL REFERENCES cau_hoi(ma_cau_hoi),
    thu_tu     INT         NOT NULL,
    diem       NUMERIC(5,2),
    PRIMARY KEY (ma_de_thi, ma_cau_hoi)
);

CREATE INDEX IF NOT EXISTS idx_chi_tiet_de_thi_cau_hoi
    ON chi_tiet_de_thi (ma_cau_hoi);

CREATE INDEX IF NOT EXISTS idx_de_thi_mon_ngay
    ON de_thi (ma_mon_hoc, ngay_tao DESC);

CREATE UNIQUE INDEX uq_cau_hoi_ma_bam
    ON cau_hoi (ma_chuong, ma_bam)
    WHERE trang_thai = TRUE;

CREATE INDEX idx_cau_hoi_vector
    ON cau_hoi USING hnsw (vector_noi_dung vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_cau_hoi_cha
    ON cau_hoi (ma_cau_cha)
    WHERE ma_cau_cha IS NOT NULL;

CREATE TABLE lich_su_kiem_tra_trung (
    ma_lich_su         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ma_cau_hoi_goc     BIGINT       REFERENCES cau_hoi(ma_cau_hoi),
    noi_dung_kiem_tra  TEXT         NOT NULL,
    ma_cau_hoi_trung   BIGINT       NOT NULL REFERENCES cau_hoi(ma_cau_hoi),
    diem_tuong_dong    NUMERIC(5,4) NOT NULL,
    thuat_toan_su_dung VARCHAR(50)  NOT NULL,
    ngay_kiem_tra      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

INSERT INTO muc_do_bloom (ma_muc_do, ten_muc_do, mo_ta) VALUES
    (1, 'Nhận biết',     'Ghi nhớ, nhắc lại khái niệm và định nghĩa cơ bản'),
    (2, 'Thông hiểu',    'Giải thích, so sánh, diễn đạt lại bằng lời của mình'),
    (3, 'Vận dụng',      'Áp dụng kiến thức để giải quyết bài toán cụ thể'),
    (4, 'Vận dụng cao',  'Phân tích, tổng hợp, tối ưu hóa tình huống phức tạp');

INSERT INTO mon_hoc (ma_mon_hoc, ten_mon_hoc, mo_ta) VALUES
    ('DSA',  'Cấu trúc dữ liệu và Giải thuật', 'Học phần cơ sở ngành CNTT'),
    ('CSDL', 'Cơ sở dữ liệu',                 'Học phần cơ sở ngành CNTT')
ON CONFLICT (ma_mon_hoc) DO NOTHING;