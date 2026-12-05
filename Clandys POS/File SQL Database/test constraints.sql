USE clandys_pos;

PENGUJIAN 20 CONSTRAINT DATABASE (Uji 1 - Uji 20)

//Uji 1: Input valid: tambah member baru -> DITERIMA (biaya default 15.000)
START TRANSACTION;
INSERT INTO member (id_member, nama_member, tgl_daftar)
VALUES ('MB06', 'Made Test', '2026-10-20');
SELECT * FROM member WHERE id_member = 'MB06';
ROLLBACK;

//Uji 2: Primary key ganda (member) -> DITOLAK (Error 1062)
START TRANSACTION;
INSERT INTO member (id_member, nama_member, tgl_daftar)
VALUES ('MB01', 'Duplikat Member', '2026-10-20');
ROLLBACK;

//Uji 3: Primary key gabungan ganda (detail_transaksi) -> DITOLAK (Error 1062)
START TRANSACTION;
INSERT INTO detail_transaksi (no_transaksi, kode_produk, jumlah, harga_satuan)
VALUES ('T001', 'SG01', 1, 5500.00);
ROLLBACK;

//Uji 4: Foreign key tidak valid (member) -> DITOLAK (Error 1452)
START TRANSACTION;
INSERT INTO transaksi (no_transaksi, tanggal_waktu, id_karyawan, id_member, metode_bayar)
VALUES ('T099', '2026-10-20 09:00:00', 'KR01', 'MB99', 'Tunai');
ROLLBACK;

//Uji 5: Foreign key tidak valid (produk) -> DITOLAK (Error 1452)
START TRANSACTION;
INSERT INTO detail_transaksi (no_transaksi, kode_produk, jumlah, harga_satuan)
VALUES ('T001', 'XX99', 1, 10000.00);
ROLLBACK;

//Uji 6: Foreign key tidak valid (induk kategori) -> DITOLAK (Error 1452)
START TRANSACTION;
INSERT INTO kategori (id_kategori, nama_kategori, id_induk)
VALUES ('K98', 'Subkategori Salah', 'K99');
ROLLBACK;

//Uji 7: Kode promo ganda (UNIQUE) -> DITOLAK (Error 1062)
START TRANSACTION;
INSERT INTO promo (id_promo, kode_promo, momen_promo, jenis_promo, nilai_promo, mulai_berlaku, berlaku_sampai)
VALUES ('PM99', 'FRESH10', 'Promo Duplikat', 'PERSEN', 10.00, '2026-11-01 00:00:00', '2026-11-30 23:59:00');
ROLLBACK;

//Uji 8: CHECK harga member < harga jual -> DITOLAK (Error 3819)
START TRANSACTION;
UPDATE produk
SET harga_member = harga_jual
WHERE kode_produk = 'BY01';
ROLLBACK;

//Uji 9: CHECK jumlah > 0 -> DITOLAK (Error 3819)
START TRANSACTION;
INSERT INTO detail_transaksi (no_transaksi, kode_produk, jumlah, harga_satuan)
VALUES ('T001', 'BY02', 0, 29500.00);
ROLLBACK;

//Uji 10: CHECK potongan <= nilai baris -> DITOLAK (Error 3819)
START TRANSACTION;
INSERT INTO detail_transaksi (no_transaksi, kode_produk, jumlah, harga_satuan, potongan)
VALUES ('T001', 'BY02', 1, 5500.00, 9000.00);
ROLLBACK;

//Uji 11: CHECK persen <= 100 -> DITOLAK (Error 3819)
START TRANSACTION;
INSERT INTO promo (id_promo, kode_promo, momen_promo, jenis_promo, nilai_promo, mulai_berlaku, berlaku_sampai)
VALUES ('PM99', 'OVER150', 'Promo Persen Salah', 'PERSEN', 150.00, '2026-11-01 00:00:00', '2026-11-30 23:59:00');
ROLLBACK;

//Uji 12: CHECK pasangan jam harian -> DITOLAK (Error 3819)
START TRANSACTION;
INSERT INTO promo (id_promo, kode_promo, momen_promo, jenis_promo, nilai_promo, mulai_berlaku, berlaku_sampai, jam_mulai, jam_selesai)
VALUES ('PM99', 'JAMSALAH', 'Jam Tidak Lengkap', 'PERSEN', 10.00, '2026-11-01 00:00:00', '2026-11-30 23:59:00', '08:00:00', NULL);
ROLLBACK;

//Uji 13: CHECK periode promo valid -> DITOLAK (Error 3819)
START TRANSACTION;
INSERT INTO promo (id_promo, kode_promo, momen_promo, jenis_promo, nilai_promo, mulai_berlaku, berlaku_sampai)
VALUES ('PM99', 'TGLSALAH', 'Periode Terbalik', 'PERSEN', 10.00, '2026-11-30 00:00:00', '2026-11-01 23:59:00');
ROLLBACK;

//Uji 14: CHECK kuota harian (terpakai <= kuota) -> DITOLAK (Error 3819)
START TRANSACTION;
UPDATE promo
SET terpakai_hari_ini = 4
WHERE id_promo = 'PM06';
ROLLBACK;

//Uji 15: CHECK biaya keanggotaan >= 0 -> DITOLAK (Error 3819)
START TRANSACTION;
INSERT INTO member (id_member, nama_member, tgl_daftar, biaya_keanggotaan)
VALUES ('MB06', 'Biaya Negatif', '2026-10-20', -1000.00);
ROLLBACK;

//Uji 16: CHECK metode bayar valid -> DITOLAK (Error 3819)
START TRANSACTION;
INSERT INTO transaksi (no_transaksi, tanggal_waktu, id_karyawan, id_member, metode_bayar)
VALUES ('T099', '2026-10-20 09:00:00', 'KR01', NULL, 'Kredit');
ROLLBACK;

//Uji 17: NOT NULL kolom wajib -> DITOLAK (Error 1048)
START TRANSACTION;
INSERT INTO karyawan (id_karyawan, nama_karyawan, jabatan)
VALUES ('KR99', NULL, 'Kasir');
ROLLBACK;

//Uji 18: Hapus produk terpakai (FK RESTRICT) -> DITOLAK (Error 1451)
START TRANSACTION;
DELETE FROM produk
WHERE kode_produk = 'BY01';
ROLLBACK;

//Uji 19: Hapus kategori induk bersubkategori (FK RESTRICT) -> DITOLAK (Error 1451)
START TRANSACTION;
DELETE FROM kategori
WHERE id_kategori = 'K01';
ROLLBACK;

//Uji 20: Hapus transaksi (ON DELETE CASCADE) -> DITERIMA (4 detail ikut terhapus)
START TRANSACTION;
SELECT COUNT(*) AS detail_sebelum FROM detail_transaksi WHERE no_transaksi = 'T001';
DELETE FROM transaksi WHERE no_transaksi = 'T001';
SELECT COUNT(*) AS detail_sesudah FROM detail_transaksi WHERE no_transaksi = 'T001';
ROLLBACK;