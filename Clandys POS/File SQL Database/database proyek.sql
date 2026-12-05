DROP DATABASE IF EXISTS clandys_pos;
CREATE DATABASE clandys_pos
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE clandys_pos;
--1. STRUKTUR TABEL (7 TABEL, 16 CHECK CONSTRAINT)

CREATE TABLE kategori (
  id_kategori VARCHAR(5) PRIMARY KEY,
  nama_kategori VARCHAR(60) NOT NULL,
  id_induk VARCHAR(5) NULL,
  CONSTRAINT fk_kategori_induk
    FOREIGN KEY (id_induk) REFERENCES kategori(id_kategori)
    ON UPDATE RESTRICT ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE produk (
  kode_produk VARCHAR(8) PRIMARY KEY,
  nama_produk VARCHAR(80) NOT NULL,
  satuan VARCHAR(15) NOT NULL,
  harga_jual DECIMAL(12,2) NOT NULL,
  harga_member DECIMAL(12,2) NOT NULL,
  id_kategori VARCHAR(5) NOT NULL,
  CONSTRAINT ck_produk_harga_jual CHECK (harga_jual >= 0),
  CONSTRAINT ck_produk_harga_member CHECK (harga_member >= 0 AND harga_member < harga_jual),
  CONSTRAINT fk_produk_kategori
    FOREIGN KEY (id_kategori) REFERENCES kategori(id_kategori)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE member (
  id_member VARCHAR(5) PRIMARY KEY,
  nama_member VARCHAR(60) NOT NULL,
  tgl_daftar DATE NOT NULL,
  biaya_keanggotaan DECIMAL(12,2) NOT NULL DEFAULT 15000.00,
  CONSTRAINT ck_member_biaya CHECK (biaya_keanggotaan >= 0)
) ENGINE=InnoDB;

CREATE TABLE karyawan (
  id_karyawan VARCHAR(5) PRIMARY KEY,
  nama_karyawan VARCHAR(60) NOT NULL,
  jabatan VARCHAR(30) NOT NULL,
  password_hash VARCHAR(255) NULL,
  CONSTRAINT ck_karyawan_jabatan CHECK (
    jabatan IN (
      'Kasir',
      'Supervisor Area',
      'Kepala Toko',
      'Administrasi',
      'HRD',
      'Content Creator',
      'Buyer/Purchasing Fresh Food',
      'Pramuniaga',
      'Satpam',
      'Staff Building',
      'Staff Stok Opname',
      'Waker/Penjaga Malam'
    )
  )
) ENGINE=InnoDB;

CREATE TABLE promo (
  id_promo VARCHAR(8) PRIMARY KEY,
  kode_promo VARCHAR(20) NOT NULL UNIQUE,
  momen_promo VARCHAR(60) NOT NULL,
  jenis_promo VARCHAR(20) NOT NULL,
  nilai_promo DECIMAL(12,2) NOT NULL,
  mulai_berlaku DATETIME NOT NULL,
  berlaku_sampai DATETIME NOT NULL,
  jam_mulai TIME NULL,
  jam_selesai TIME NULL,
  id_kategori VARCHAR(5) NULL,
  kuota_per_hari INT NULL,
  terpakai_hari_ini INT NOT NULL DEFAULT 0,
  tgl_terpakai DATE NULL,
  CONSTRAINT ck_promo_jenis CHECK (jenis_promo IN ('POTONGAN_LANGSUNG', 'PERSEN')),
  CONSTRAINT ck_promo_nilai CHECK (
    nilai_promo > 0 AND (jenis_promo <> 'PERSEN' OR nilai_promo <= 100)
  ),
  CONSTRAINT ck_promo_periode CHECK (berlaku_sampai > mulai_berlaku),
  CONSTRAINT ck_promo_jam CHECK (
    (jam_mulai IS NULL AND jam_selesai IS NULL)
    OR (jam_mulai IS NOT NULL AND jam_selesai IS NOT NULL AND jam_mulai < jam_selesai)
  ),
  CONSTRAINT ck_promo_kuota CHECK (kuota_per_hari IS NULL OR kuota_per_hari > 0),
  CONSTRAINT ck_promo_terpakai CHECK (
    terpakai_hari_ini >= 0
    AND (kuota_per_hari IS NULL OR terpakai_hari_ini <= kuota_per_hari)
  ),
  CONSTRAINT fk_promo_kategori
    FOREIGN KEY (id_kategori) REFERENCES kategori(id_kategori)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE transaksi (
  no_transaksi VARCHAR(10) PRIMARY KEY,
  tanggal_waktu DATETIME NOT NULL,
  id_karyawan VARCHAR(5) NOT NULL,
  id_member VARCHAR(5) NULL,
  metode_bayar VARCHAR(10) NOT NULL,
  CONSTRAINT ck_transaksi_metode CHECK (metode_bayar IN ('Tunai', 'QRIS', 'Debit')),
  CONSTRAINT ck_transaksi_tanggal CHECK (tanggal_waktu >= '2020-01-01 00:00:00'),
  CONSTRAINT fk_transaksi_karyawan
    FOREIGN KEY (id_karyawan) REFERENCES karyawan(id_karyawan)
    ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_transaksi_member
    FOREIGN KEY (id_member) REFERENCES member(id_member)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE detail_transaksi (
  no_transaksi VARCHAR(10) NOT NULL,
  kode_produk VARCHAR(8) NOT NULL,
  jumlah INT NOT NULL,
  harga_satuan DECIMAL(12,2) NOT NULL,
  id_promo VARCHAR(8) NULL,
  potongan DECIMAL(12,2) NOT NULL DEFAULT 0.00,
  PRIMARY KEY (no_transaksi, kode_produk),
  CONSTRAINT ck_detail_jumlah CHECK (jumlah > 0),
  CONSTRAINT ck_detail_harga CHECK (harga_satuan >= 0),
  CONSTRAINT ck_detail_potongan_min CHECK (potongan >= 0),
  CONSTRAINT ck_detail_potongan_max CHECK (potongan <= jumlah * harga_satuan),
  CONSTRAINT fk_detail_transaksi
    FOREIGN KEY (no_transaksi) REFERENCES transaksi(no_transaksi)
    ON UPDATE CASCADE ON DELETE CASCADE,
  CONSTRAINT fk_detail_produk
    FOREIGN KEY (kode_produk) REFERENCES produk(kode_produk)
    ON UPDATE CASCADE ON DELETE RESTRICT,
  CONSTRAINT fk_detail_promo
    FOREIGN KEY (id_promo) REFERENCES promo(id_promo)
    ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

--2. PENGISIAN DATA MASTER & TRANSAKSI (DML)

--14 Karyawan (KR01 - KR14)
INSERT INTO karyawan (id_karyawan, nama_karyawan, jabatan, password_hash) VALUES
('KR01', 'Kadek Sari', 'Kasir', NULL),
('KR02', 'Wayan Budi', 'Kasir', NULL),
('KR03', 'Komang Dewi', 'Kasir', NULL),
('KR04', 'Ketut Agus', 'Supervisor Area', NULL),
('KR05', 'Made Ratna', 'Kepala Toko', NULL),
('KR06', 'Putu Ayu', 'Administrasi', NULL),
('KR07', 'Nyoman Surya', 'HRD', NULL),
('KR08', 'Luh Putu Dina', 'Content Creator', NULL),
('KR09', 'Gede Pratama', 'Buyer/Purchasing Fresh Food', NULL),
('KR10', 'Ni Luh Eka', 'Pramuniaga', NULL),
('KR11', 'Wayan Ardana', 'Satpam', NULL),
('KR12', 'Kadek Putra', 'Staff Building', NULL),
('KR13', 'Komang Hendra', 'Staff Stok Opname', NULL),
('KR14', 'Ketut Sudarma', 'Waker/Penjaga Malam', NULL);

--17 Kategori (4 Kategori Induk + 13 Subkategori)
INSERT INTO kategori (id_kategori, nama_kategori, id_induk) VALUES
('K01', 'Perlengkapan Bayi', NULL),
('K02', 'Produk Segar', NULL),
('K03', 'Makanan dan Minuman Kemasan', NULL),
('K04', 'Kebutuhan Rumah dan Sekolah', NULL),
('K11', 'Mandi Bayi', 'K01'),
('K12', 'Popok dan Tisu Bayi', 'K01'),
('K13', 'Susu dan Makanan Bayi', 'K01'),
('K14', 'Pakaian dan Tidur Bayi', 'K01'),
('K15', 'Makan dan Minum Bayi', 'K01'),
('K16', 'Perawatan Kulit Bayi', 'K01'),
('K21', 'Sayur dan Buah', 'K02'),
('K22', 'Daging Ikan dan Telur', 'K02'),
('K23', 'Roti Segar', 'K02'),
('K31', 'Mie dan Sembako', 'K03'),
('K32', 'Minuman Kemasan', 'K03'),
('K41', 'Pembersih Rumah', 'K04'),
('K42', 'Alat Tulis Sekolah', 'K04');

--25 Produk
INSERT INTO produk (kode_produk, nama_produk, satuan, harga_jual, harga_member, id_kategori) VALUES
('BY01', 'Zwitsal Natural Baby Bath 200 ml', 'botol', 35500.00, 33700.00, 'K11'),
('BY02', 'Pigeon Baby Shampoo 200 ml', 'botol', 29500.00, 28000.00, 'K11'),
('BY03', 'Handuk Bayi Berkerudung Katun', 'pcs', 59000.00, 56000.00, 'K11'),
('BY04', 'MamyPoko Pants Standar M20', 'pack', 47500.00, 45100.00, 'K12'),
('BY05', 'Mitu Baby Wipes Fragrance Free 50 s', 'pack', 17900.00, 17000.00, 'K12'),
('BY06', 'SGM Eksplor 1 Presinutri 400 g', 'kaleng', 68500.00, 65100.00, 'K13'),
('BY07', 'Milna Bubur Bayi Beras Merah 120 g', 'box', 14500.00, 13800.00, 'K13'),
('BY08', 'Bedong Bayi Katun Motif (isi 2)', 'pack', 42500.00, 40400.00, 'K14'),
('BY09', 'Pigeon Botol Susu RPP 240 ml', 'pcs', 54900.00, 52200.00, 'K15'),
('BY10', 'My Baby Minyak Telon Plus 60 ml', 'botol', 22500.00, 21400.00, 'K16'),
('BY11', 'Zwitsal Baby Powder 100 g', 'botol', 19500.00, 18500.00, 'K16'),
('SG01', 'Bayam Hijau Segar (ikat 250 g)', 'ikat', 5500.00, 5200.00, 'K21'),
('SG02', 'Pisang Cavendish (sisir +-600 g)', 'sisir', 21500.00, 20400.00, 'K21'),
('SG03', 'Apel Fuji Impor 500 g', 'pack', 27500.00, 26100.00, 'K21'),
('SG04', 'Telur Ayam Ras 10 Butir', 'pack', 29800.00, 28300.00, 'K22'),
('SG05', 'Dada Ayam Fillet Segar 500 g', 'pack', 39500.00, 37500.00, 'K22'),
('SG06', 'Sari Roti Tawar Kupas', 'pcs', 17800.00, 16900.00, 'K23'),
('MK01', 'Indomie Mi Goreng Original 85 g', 'pcs', 3700.00, 3500.00, 'K31'),
('MK02', 'Beras Premium Fortune 5 kg', 'pack', 81900.00, 77800.00, 'K31'),
('MK03', 'Bimoli Spesial Minyak Goreng Refill 1 L', 'pouch', 26900.00, 25600.00, 'K31'),
('MK04', 'Aqua Air Mineral 600 ml', 'botol', 4800.00, 4600.00, 'K32'),
('MK05', 'Ultra Teh Kotak 250 ml', 'kotak', 4300.00, 4100.00, 'K32'),
('RT01', 'Rinso Cair Anti Noda 800 ml', 'pouch', 32900.00, 31300.00, 'K41'),
('RT02', 'Sidu Buku Tulis 38 Lembar', 'pcs', 4800.00, 4600.00, 'K42'),
('RT03', 'Joyko Pulpen Gel 0,5 mm Hitam', 'pcs', 4000.00, 3800.00, 'K42');

--5 Member
INSERT INTO member (id_member, nama_member, tgl_daftar, biaya_keanggotaan) VALUES
('MB01', 'Ayu Lestari', '2025-12-05', 15000.00),
('MB02', 'Intan Permata', '2026-03-18', 15000.00),
('MB03', 'Rina Wulandari', '2026-10-08', 15000.00),
('MB04', 'Sinta Dewi', '2025-09-20', 15000.00),
('MB05', 'Yoga Pratama', '2026-06-12', 15000.00);

--6 Promo
INSERT INTO promo (
  id_promo, kode_promo, momen_promo, jenis_promo, nilai_promo,
  mulai_berlaku, berlaku_sampai, jam_mulai, jam_selesai,
  id_kategori, kuota_per_hari, terpakai_hari_ini, tgl_terpakai
) VALUES
('PM01', 'FRESH10', 'Diskon Pagi Produk Segar', 'PERSEN', 10.00, '2026-10-01 00:00:00', '2026-12-31 23:59:00', '07:00:00', '10:00:00', 'K02', NULL, 1, '2026-10-16'),
('PM02', 'MANDIBAYI', 'Promo Mandi Bayi Ceria', 'POTONGAN_LANGSUNG', 5000.00, '2026-10-01 00:00:00', '2026-10-31 23:59:00', NULL, NULL, 'K11', 100, 1, '2026-10-15'),
('PM03', 'SEKOLAH26', 'Tahun Ajaran Baru', 'PERSEN', 15.00, '2026-07-01 00:00:00', '2026-08-15 23:59:00', NULL, NULL, 'K42', 100, 0, NULL),
('PM04', 'NATARU26', 'Natal dan Tahun Baru', 'PERSEN', 12.00, '2026-12-15 00:00:00', '2027-01-02 23:59:00', NULL, NULL, 'K03', 200, 0, NULL),
('PM05', 'SUSU10K', 'Pekan Ibu dan Bayi', 'POTONGAN_LANGSUNG', 10000.00, '2026-10-05 00:00:00', '2026-10-18 23:59:00', NULL, NULL, 'K13', 50, 1, '2026-10-15'),
('PM06', 'POPOK5K', 'Flash Sale Popok', 'POTONGAN_LANGSUNG', 5000.00, '2026-10-09 00:00:00', '2026-10-12 23:59:00', NULL, NULL, 'K12', 3, 1, '2026-10-12');

--22 Transaksi
INSERT INTO transaksi (no_transaksi, tanggal_waktu, id_karyawan, id_member, metode_bayar) VALUES
('T001', '2026-10-01 08:05:00', 'KR01', NULL, 'Tunai'),
('T002', '2026-10-01 14:30:00', 'KR02', 'MB01', 'QRIS'),
('T003', '2026-10-02 07:02:00', 'KR03', NULL, 'Tunai'),
('T004', '2026-10-02 19:40:00', 'KR01', 'MB02', 'Debit'),
('T005', '2026-10-03 10:12:00', 'KR02', NULL, 'Tunai'),
('T006', '2026-10-03 16:20:00', 'KR03', 'MB04', 'QRIS'),
('T007', '2026-10-04 06:58:00', 'KR01', NULL, 'Tunai'),
('T008', '2026-10-05 09:55:00', 'KR02', NULL, 'QRIS'),
('T009', '2026-10-05 13:15:00', 'KR03', 'MB01', 'Debit'),
('T010', '2026-10-06 11:30:00', 'KR01', NULL, 'Tunai'),
('T011', '2026-10-07 20:05:00', 'KR02', NULL, 'QRIS'),
('T012', '2026-10-08 08:20:00', 'KR03', 'MB03', 'Tunai'),
('T013', '2026-10-09 09:10:00', 'KR01', 'MB03', 'QRIS'),
('T014', '2026-10-09 10:45:00', 'KR02', NULL, 'Debit'),
('T015', '2026-10-09 15:30:00', 'KR03', NULL, 'Tunai'),
('T016', '2026-10-09 18:50:00', 'KR01', NULL, 'QRIS'),
('T017', '2026-10-11 12:00:00', 'KR03', 'MB02', 'QRIS'),
('T018', '2026-10-12 08:30:00', 'KR01', NULL, 'Tunai'),
('T019', '2026-10-13 17:25:00', 'KR02', 'MB05', 'Debit'),
('T020', '2026-10-14 07:15:00', 'KR03', 'MB02', 'QRIS'),
('T021', '2026-10-15 13:40:00', 'KR01', 'MB01', 'Tunai'),
('T022', '2026-10-16 09:30:00', 'KR02', 'MB03', 'QRIS');

--72 Baris Detail Transaksi
INSERT INTO detail_transaksi (no_transaksi, kode_produk, jumlah, harga_satuan, id_promo, potongan) VALUES
('T001', 'SG01', 3, 5500.00, 'PM01', 1650.00),
('T001', 'SG04', 1, 29800.00, 'PM01', 2980.00),
('T001', 'SG06', 1, 17800.00, 'PM01', 1780.00),
('T001', 'MK01', 5, 3700.00, NULL, 0.00),
('T002', 'BY01', 1, 33700.00, 'PM02', 5000.00),
('T002', 'BY02', 1, 28000.00, 'PM02', 5000.00),
('T002', 'BY03', 1, 56000.00, 'PM02', 5000.00),
('T002', 'BY05', 2, 17000.00, NULL, 0.00),
('T002', 'BY10', 1, 21400.00, NULL, 0.00),
('T003', 'SG02', 1, 21500.00, 'PM01', 2150.00),
('T003', 'SG03', 2, 27500.00, 'PM01', 5500.00),
('T003', 'SG06', 1, 17800.00, 'PM01', 1780.00),
('T004', 'BY06', 2, 65100.00, NULL, 0.00),
('T004', 'BY07', 6, 13800.00, NULL, 0.00),
('T005', 'SG01', 2, 5500.00, NULL, 0.00),
('T005', 'SG05', 1, 39500.00, NULL, 0.00),
('T005', 'RT03', 4, 4000.00, NULL, 0.00),
('T006', 'RT02', 10, 4800.00, NULL, 0.00),
('T006', 'RT03', 10, 4000.00, NULL, 0.00),
('T006', 'MK05', 4, 4300.00, NULL, 0.00),
('T007', 'SG01', 4, 5500.00, NULL, 0.00),
('T007', 'SG06', 1, 17800.00, NULL, 0.00),
('T008', 'SG05', 2, 39500.00, 'PM01', 7900.00),
('T008', 'SG04', 2, 29800.00, 'PM01', 5960.00),
('T008', 'MK03', 1, 25900.00, NULL, 0.00),
('T009', 'BY06', 3, 65100.00, 'PM05', 30000.00),
('T009', 'BY07', 4, 13800.00, 'PM05', 40000.00),
('T010', 'BY04', 2, 45500.00, NULL, 0.00),
('T010', 'BY05', 3, 17900.00, NULL, 0.00),
('T010', 'BY11', 1, 19500.00, NULL, 0.00),
('T011', 'MK02', 1, 81900.00, NULL, 0.00),
('T011', 'MK03', 2, 25900.00, NULL, 0.00),
('T011', 'RT01', 1, 32900.00, NULL, 0.00),
('T011', 'MK01', 10, 3700.00, NULL, 0.00),
('T012', 'SG01', 2, 5200.00, 'PM01', 1040.00),
('T012', 'SG03', 1, 26100.00, 'PM01', 2610.00),
('T012', 'BY01', 2, 33700.00, 'PM02', 10000.00),
('T013', 'BY04', 1, 43200.00, 'PM06', 5000.00),
('T013', 'BY08', 2, 40400.00, NULL, 0.00),
('T013', 'BY09', 1, 52200.00, NULL, 0.00),
('T014', 'BY04', 2, 45500.00, 'PM06', 10000.00),
('T014', 'BY05', 2, 17900.00, 'PM06', 10000.00),
('T015', 'BY04', 1, 45500.00, 'PM06', 5000.00),
('T015', 'BY10', 1, 22500.00, NULL, 0.00),
('T015', 'BY11', 1, 19500.00, NULL, 0.00),
('T016', 'BY04', 1, 45500.00, NULL, 0.00),
('T016', 'BY05', 1, 17900.00, NULL, 0.00),
('T017', 'BY06', 2, 65100.00, 'PM05', 20000.00),
('T017', 'BY09', 2, 52200.00, NULL, 0.00),
('T017', 'BY08', 3, 40400.00, NULL, 0.00),
('T018', 'SG04', 1, 29800.00, 'PM01', 2980.00),
('T018', 'SG05', 1, 39500.00, 'PM01', 3950.00),
('T018', 'SG01', 2, 5500.00, 'PM01', 1100.00),
('T018', 'SG06', 1, 17800.00, 'PM01', 1780.00),
('T018', 'BY04', 2, 47500.00, 'PM06', 10000.00),
('T019', 'MK01', 6, 3500.00, NULL, 0.00),
('T019', 'MK04', 12, 4600.00, NULL, 0.00),
('T019', 'MK05', 6, 4100.00, NULL, 0.00),
('T019', 'RT01', 2, 31300.00, NULL, 0.00),
('T020', 'SG01', 3, 5200.00, 'PM01', 1560.00),
('T020', 'SG02', 1, 20400.00, 'PM01', 2040.00),
('T020', 'SG03', 2, 26100.00, 'PM01', 5220.00),
('T020', 'SG05', 2, 37500.00, 'PM01', 7500.00),
('T020', 'SG04', 1, 28300.00, 'PM01', 2830.00),
('T021', 'BY06', 1, 65100.00, 'PM05', 10000.00),
('T021', 'BY07', 2, 13800.00, 'PM05', 20000.00),
('T021', 'BY01', 1, 33700.00, 'PM02', 5000.00),
('T021', 'BY10', 1, 21400.00, NULL, 0.00),
('T022', 'SG06', 2, 16900.00, 'PM01', 3380.00),
('T022', 'SG01', 1, 5200.00, 'PM01', 520.00),
('T022', 'BY05', 2, 17000.00, NULL, 0.00),
('T022', 'RT03', 3, 3800.00, NULL, 0.00);