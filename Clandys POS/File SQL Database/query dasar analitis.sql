USE clandys_pos;

--BAGIAN A: QUERY DASAR (A1 - A10) 

--A1. Produk subkategori Mandi Bayi, termahal lebih dulu [SELECT, WHERE, ORDER BY]
SELECT kode_produk, nama_produk, harga_jual, harga_member
FROM produk
WHERE id_kategori = 'K11'
ORDER BY harga_jual DESC;

--A2. Metode pembayaran yang pernah dipakai [DISTINCT]
SELECT DISTINCT metode_bayar
FROM transaksi
ORDER BY metode_bayar;

--A3. Transaksi pada 9 Oktober 2026 [WHERE, BETWEEN, ORDER BY]
SELECT no_transaksi, tanggal_waktu, id_karyawan, id_member, metode_bayar
FROM transaksi
WHERE tanggal_waktu BETWEEN '2026-10-09 00:00:00' AND '2026-10-09 23:59:59'
ORDER BY tanggal_waktu;

--A4. Mendaftarkan member baru (biaya mengikuti DEFAULT Rp15.000), lalu ROLLBACK [INSERT]
START TRANSACTION;
INSERT INTO member (id_member, nama_member, tgl_daftar)
VALUES ('MB06', 'Made Contoh', '2026-10-20');
SELECT id_member, nama_member, tgl_daftar, biaya_keanggotaan
FROM member
WHERE id_member = 'MB06';
ROLLBACK;

--A5. Mengubah harga produk BY01 (harga umum dan harga member), lalu ROLLBACK [UPDATE]
START TRANSACTION;
UPDATE produk
SET harga_jual = 36000, harga_member = 34200
WHERE kode_produk = 'BY01';
SELECT kode_produk, nama_produk, harga_jual, harga_member
FROM produk
WHERE kode_produk = 'BY01';
ROLLBACK;

--A6. Menghapus transaksi beserta detailnya (ON DELETE CASCADE), lalu ROLLBACK [DELETE]
START TRANSACTION;
INSERT INTO transaksi (no_transaksi, tanggal_waktu, id_karyawan, id_member, metode_bayar)
VALUES ('T099', '2026-10-20 10:00:00', 'KR01', NULL, 'Tunai');
INSERT INTO detail_transaksi (no_transaksi, kode_produk, jumlah, harga_satuan)
VALUES ('T099', 'SG01', 2, 5500);
SELECT COUNT(*) AS detail_sebelum_hapus
FROM detail_transaksi
WHERE no_transaksi = 'T099';
DELETE FROM transaksi
WHERE no_transaksi = 'T099';
SELECT COUNT(*) AS detail_sesudah_hapus
FROM detail_transaksi
WHERE no_transaksi = 'T099';
ROLLBACK;

--A7. Ringkasan seluruh baris penjualan [COUNT, SUM, AVG, MIN, MAX]
SELECT COUNT(*)                              AS jumlah_baris,
       SUM(jumlah)                           AS total_unit,
       SUM(jumlah * harga_satuan - potongan) AS nilai_bersih,
       ROUND(AVG(harga_satuan), 0)           AS rata_harga_satuan,
       MIN(harga_satuan)                     AS harga_termurah,
       MAX(harga_satuan)                     AS harga_termahal
FROM detail_transaksi;

--A8. Metode bayar dengan minimal 5 transaksi [GROUP BY, HAVING]
SELECT metode_bayar, COUNT(*) AS jumlah_transaksi
FROM transaksi
GROUP BY metode_bayar
HAVING COUNT(*) >= 5
ORDER BY jumlah_transaksi DESC;

--A9. Struk transaksi T013 (transaksi, kasir, detail, produk) [INNER JOIN]
SELECT t.no_transaksi, t.tanggal_waktu, k.nama_karyawan AS kasir, p.nama_produk,
       d.jumlah, d.harga_satuan, d.potongan
FROM transaksi t
JOIN karyawan k         ON k.id_karyawan  = t.id_karyawan
JOIN detail_transaksi d ON d.no_transaksi = t.no_transaksi
JOIN produk p           ON p.kode_produk  = d.kode_produk
WHERE t.no_transaksi = 'T013';

--A10. Jumlah produk per kategori (kategori induk tanpa produk tetap tampil) [LEFT JOIN]
SELECT c.id_kategori, c.nama_kategori, COUNT(p.kode_produk) AS jumlah_produk
FROM kategori c
LEFT JOIN produk p ON p.id_kategori = c.id_kategori
GROUP BY c.id_kategori, c.nama_kategori
ORDER BY c.id_kategori;

--BAGIAN B: QUERY ANALITIS (Q1 - Q9)

--Q1. 5 produk terlaris berdasarkan unit terjual
SELECT p.kode_produk, p.nama_produk, SUM(d.jumlah) AS unit_terjual,
       SUM(d.jumlah * d.harga_satuan - d.potongan) AS nilai_penjualan
FROM detail_transaksi d
JOIN produk p ON p.kode_produk = d.kode_produk
GROUP BY p.kode_produk, p.nama_produk
ORDER BY unit_terjual DESC, nilai_penjualan DESC
LIMIT 5;

--Q2. Penjualan perlengkapan bayi per subkategori
SELECT c.id_kategori, c.nama_kategori AS subkategori, SUM(d.jumlah) AS unit_terjual,
       SUM(d.jumlah * d.harga_satuan - d.potongan) AS nilai_penjualan
FROM detail_transaksi d
JOIN produk p   ON p.kode_produk = d.kode_produk
JOIN kategori c ON c.id_kategori = p.id_kategori
WHERE c.id_induk = 'K01'
GROUP BY c.id_kategori, c.nama_kategori
ORDER BY nilai_penjualan DESC;

--Q3. Omzet harian
SELECT DATE(t.tanggal_waktu) AS tanggal,
       COUNT(DISTINCT t.no_transaksi) AS jumlah_transaksi,
       SUM(d.jumlah * d.harga_satuan - d.potongan) AS omzet
FROM transaksi t
JOIN detail_transaksi d ON d.no_transaksi = t.no_transaksi
GROUP BY DATE(t.tanggal_waktu)
ORDER BY tanggal;

--Q4. Penjualan per kasir
SELECT k.id_karyawan, k.nama_karyawan,
       COUNT(DISTINCT t.no_transaksi) AS jumlah_transaksi,
       SUM(d.jumlah * d.harga_satuan - d.potongan) AS nilai_penjualan
FROM karyawan k
JOIN transaksi t        ON t.id_karyawan  = k.id_karyawan
JOIN detail_transaksi d ON d.no_transaksi = t.no_transaksi
GROUP BY k.id_karyawan, k.nama_karyawan
ORDER BY nilai_penjualan DESC;

--Q4b. Metode pembayaran terbanyak
SELECT t.metode_bayar, COUNT(DISTINCT t.no_transaksi) AS jumlah_transaksi,
       SUM(d.jumlah * d.harga_satuan - d.potongan) AS nilai_penjualan
FROM transaksi t
JOIN detail_transaksi d ON d.no_transaksi = t.no_transaksi
GROUP BY t.metode_bayar
ORDER BY jumlah_transaksi DESC;

--Q5. Efektivitas promo (LEFT JOIN: promo yang belum dipakai tetap tampil)
SELECT r.kode_promo, r.jenis_promo, r.nilai_promo, r.kuota_per_hari,
       COUNT(DISTINCT d.no_transaksi) AS transaksi_pemakai,
       COALESCE(SUM(d.potongan), 0)   AS total_potongan
FROM promo r
LEFT JOIN detail_transaksi d ON d.id_promo = r.id_promo
GROUP BY r.id_promo, r.kode_promo, r.jenis_promo, r.nilai_promo, r.kuota_per_hari
ORDER BY total_potongan DESC;

--Q5b. Pemakaian kuota harian pada promo berkuota
SELECT r.kode_promo, DATE(t.tanggal_waktu) AS tanggal,
       COUNT(DISTINCT t.no_transaksi) AS pemakaian, r.kuota_per_hari AS kuota
FROM detail_transaksi d
JOIN promo r     ON r.id_promo     = d.id_promo
JOIN transaksi t ON t.no_transaksi = d.no_transaksi
WHERE r.kuota_per_hari IS NOT NULL
GROUP BY r.kode_promo, DATE(t.tanggal_waktu), r.kuota_per_hari
ORDER BY r.kode_promo, tanggal;

--Q6. Penjualan per jam (jam tersibuk)
SELECT HOUR(t.tanggal_waktu) AS jam,
       COUNT(DISTINCT t.no_transaksi) AS jumlah_transaksi,
       SUM(d.jumlah * d.harga_satuan - d.potongan) AS nilai_penjualan
FROM transaksi t
JOIN detail_transaksi d ON d.no_transaksi = t.no_transaksi
GROUP BY HOUR(t.tanggal_waktu)
ORDER BY jam;

--Q6b. Cakupan promo pagi pada produk segar
SELECT COUNT(*) AS baris_produk_segar,
       SUM(d.id_promo IS NOT NULL) AS baris_berpromo
FROM detail_transaksi d
JOIN produk p   ON p.kode_produk = d.kode_produk
JOIN kategori c ON c.id_kategori = p.id_kategori
WHERE c.id_induk = 'K02';

--Q7. Nilai rata-rata transaksi: member aktif vs harga umum
SELECT status_harga, COUNT(*) AS jumlah_transaksi, ROUND(AVG(nilai), 0) AS rata_nilai_transaksi
FROM (
  SELECT t.no_transaksi,
         CASE WHEN m.id_member IS NOT NULL
                   AND DATE(t.tanggal_waktu) BETWEEN m.tgl_daftar
                       AND DATE_SUB(DATE_ADD(m.tgl_daftar, INTERVAL 1 YEAR), INTERVAL 1 DAY)
              THEN 'Member aktif' ELSE 'Harga umum' END AS status_harga,
         SUM(d.jumlah * d.harga_satuan - d.potongan) AS nilai
  FROM transaksi t
  LEFT JOIN member m      ON m.id_member    = t.id_member
  JOIN detail_transaksi d ON d.no_transaksi = t.no_transaksi
  GROUP BY t.no_transaksi, t.tanggal_waktu, m.id_member, m.tgl_daftar
) x
GROUP BY status_harga
ORDER BY status_harga;

--Q8. Daftar member, masa berlaku, status per 16 Okt 2026, dan belanja
SELECT m.id_member, m.nama_member, m.tgl_daftar,
       DATE_SUB(DATE_ADD(m.tgl_daftar, INTERVAL 1 YEAR), INTERVAL 1 DAY) AS berlaku_sampai,
       CASE WHEN '2026-10-16' BETWEEN m.tgl_daftar
                 AND DATE_SUB(DATE_ADD(m.tgl_daftar, INTERVAL 1 YEAR), INTERVAL 1 DAY)
            THEN 'aktif' ELSE 'kedaluwarsa' END AS status_16_okt_2026,
       COUNT(DISTINCT t.no_transaksi) AS transaksi,
       COALESCE(SUM(d.jumlah * d.harga_satuan - d.potongan), 0) AS nilai_belanja
FROM member m
LEFT JOIN transaksi t        ON t.id_member    = m.id_member
LEFT JOIN detail_transaksi d ON d.no_transaksi = t.no_transaksi
GROUP BY m.id_member, m.nama_member, m.tgl_daftar
ORDER BY m.id_member;

--Q9. Pendapatan keanggotaan
SELECT COUNT(*) AS jumlah_member,
       SUM(biaya_keanggotaan) AS total_biaya,
       SUM(CASE WHEN tgl_daftar BETWEEN '2026-10-01' AND '2026-10-31' THEN biaya_keanggotaan ELSE 0 END) AS biaya_pendaftaran_okt_2026
FROM member;