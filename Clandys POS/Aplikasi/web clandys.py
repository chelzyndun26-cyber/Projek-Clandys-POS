import os
from functools import wraps
from datetime import datetime, date, timedelta
from decimal import Decimal
import mysql.connector
from mysql.connector import Error
from werkzeug.security import check_password_hash, generate_password_hash
from flask import Flask, request, redirect, url_for, render_template_string, session

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "clandys-pos-secret-2026")

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", os.getenv("MYSQL_PASSWORD", "clandys123")),
    "database": os.getenv("DB_NAME", "clandys_pos"),
}

ROLE_MENUS = {
    "Kepala Toko": ["beranda", "produk", "member", "kasir", "transaksi", "promo", "laporan"],
    "Supervisor Area": ["beranda", "produk", "member", "promo", "transaksi"],
    "Kasir": ["beranda", "kasir", "member", "transaksi"],
}

class AturanError(Exception):
    pass

def get_conn():
    return mysql.connector.connect(**DB_CONFIG)

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login", err="Silakan login terlebih dahulu."))
        return f(*args, **kwargs)
    return decorated

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login", err="Silakan login terlebih dahulu."))
            if session.get("jabatan") not in roles:
                return redirect(
                    url_for("beranda", err=f"Akses ditolak: fitur ini tidak tersedia untuk {session.get('jabatan')}.")
                )
            return f(*args, **kwargs)
        return decorated
    return decorator

def verifikasi_password(stored_hash, plain_password):
    if not plain_password:
        return False
    if stored_hash:
        try:
            if check_password_hash(stored_hash, plain_password):
                return True
        except ValueError:
            pass
        return stored_hash == plain_password
    return False

def format_rp(val):
    try:
        angka = int(round(float(val or 0)))
        return "Rp " + f"{angka:,}".replace(",", ".")
    except Exception:
        return "Rp 0"

def format_desimal_laporan(val):
    try:
        return f"{Decimal(str(val or 0)):.2f}"
    except Exception:
        return "0.00"

def terjemahkan_error_mysql(err):
    if isinstance(err, AturanError):
        return str(err)
    if isinstance(err, Error):
        code = err.errno
        if code == 1062:
            return "Ditolak: data ganda (kode/ID sudah terdaftar)."
        if code == 1452:
            return "Ditolak: referensi foreign key tidak ditemukan."
        if code == 1451:
            return "Ditolak: data masih dipakai oleh transaksi atau data lain."
        if code == 3819:
            return f"Ditolak oleh aturan CHECK database: {err.msg}"
        if code in (1265, 1366):
            return "Ditolak: nilai kolom tidak valid."
        if code == 1048:
            return "Ditolak: kolom wajib tidak boleh kosong."
        return f"Kesalahan database ({code}): {err.msg}"
    return str(err)

def berlaku_sampai_member(tgl_daftar):
    try:
        return tgl_daftar.replace(year=tgl_daftar.year + 1) - timedelta(days=1)
    except ValueError:
        return tgl_daftar.replace(year=tgl_daftar.year + 1, day=28) - timedelta(days=1)

def is_member_aktif(tgl_daftar, tgl_acuan):
    if not tgl_daftar:
        return False
    batas = berlaku_sampai_member(tgl_daftar)
    return tgl_daftar <= tgl_acuan <= batas

def format_time_obj(t_val):
    if t_val is None:
        return ""
    if isinstance(t_val, timedelta):
        total_sec = int(t_val.total_seconds())
        h = total_sec // 3600
        m = (total_sec % 3600) // 60
        s = total_sec % 60
        return f"{h}:{m:02d}:{s:02d}"
    return str(t_val)

def time_to_seconds(t_val):
    if t_val is None:
        return None
    if isinstance(t_val, timedelta):
        return int(t_val.total_seconds())
    return t_val.hour * 3600 + t_val.minute * 60 + t_val.second

def nomor_berikutnya(cur):
    cur.execute("SELECT no_transaksi FROM TRANSAKSI WHERE no_transaksi LIKE 'T%'")
    maks = 0
    for (no_trx,) in cur.fetchall():
        angka = no_trx[1:]
        if angka.isdigit():
            maks = max(maks, int(angka))
    return f"T{maks + 1:03d}"

def hitung_transaksi(cur, waktu, id_karyawan, id_member, items, kunci=False):
    cur.execute("SELECT id_karyawan, nama_karyawan, jabatan FROM KARYAWAN WHERE id_karyawan = %s", (id_karyawan,))
    kasir = cur.fetchone()
    if not kasir:
        raise AturanError("Kasir tidak ditemukan.")
    if kasir[2] != "Kasir":
        raise AturanError("Ditolak: hanya karyawan berjabatan Kasir yang dapat melayani transaksi.")

    gabung = {}
    urutan_kode = []
    for kode, jml in items:
        if not kode:
            continue
        if jml <= 0:
            raise AturanError("Jumlah barang harus lebih dari 0.")
        if kode not in gabung:
            gabung[kode] = 0
            urutan_kode.append(kode)
        gabung[kode] += jml

    if not urutan_kode:
        raise AturanError("Transaksi harus memiliki minimal 1 barang.")

    member_info = None
    aktif = False
    if id_member:
        cur.execute("SELECT id_member, nama_member, tgl_daftar FROM MEMBER WHERE id_member = %s", (id_member,))
        m_row = cur.fetchone()
        if not m_row:
            raise AturanError("Member tidak ditemukan.")
        aktif = is_member_aktif(m_row[2], waktu.date())
        member_info = {"id_member": m_row[0], "nama_member": m_row[1], "aktif": aktif}

    sql_promo = """
        SELECT id_promo, kode_promo, momen_promo, jenis_promo, nilai_promo,
               mulai_berlaku, berlaku_sampai, jam_mulai, jam_selesai,
               id_kategori, kuota_per_hari, terpakai_hari_ini, tgl_terpakai
        FROM PROMO
    """
    if kunci:
        sql_promo += " FOR UPDATE"
    cur.execute(sql_promo)
    promos = {}
    for r in cur.fetchall():
        promos[r[0]] = {
            "id_promo": r[0],
            "kode_promo": r[1],
            "momen_promo": r[2],
            "jenis_promo": r[3],
            "nilai_promo": Decimal(str(r[4])),
            "mulai_berlaku": r[5],
            "berlaku_sampai": r[6],
            "jam_mulai": r[7],
            "jam_selesai": r[8],
            "id_kategori": r[9],
            "kuota_per_hari": r[10],
            "terpakai_hari_ini": r[11],
            "tgl_terpakai": r[12],
        }

    detik_trx = waktu.hour * 3600 + waktu.minute * 60 + waktu.second
    baris_hasil = []
    dipakai = set()
    total_potongan = Decimal("0")
    total_bersih = Decimal("0")

    for kode in urutan_kode:
        jml = gabung[kode]
        cur.execute(
            """
            SELECT p.kode_produk, p.nama_produk, p.harga_jual, p.harga_member,
                   k.id_kategori, k.id_induk
            FROM PRODUK p
            JOIN KATEGORI k ON k.id_kategori = p.id_kategori
            WHERE p.kode_produk = %s
            """,
            (kode,),
        )
        p_row = cur.fetchone()
        if not p_row:
            raise AturanError(f"Produk {kode} tidak ditemukan.")

        harga_satuan = Decimal(str(p_row[3] if aktif else p_row[2]))
        subtotal = harga_satuan * jml
        id_kat, id_induk = p_row[4], p_row[5]

        best_promo = None
        best_pot = Decimal("0")

        for pid, pr in promos.items():
            if not (pr["mulai_berlaku"] <= waktu <= pr["berlaku_sampai"]):
                continue
            if pr["jam_mulai"] is not None and pr["jam_selesai"] is not None:
                jm = time_to_seconds(pr["jam_mulai"])
                js = time_to_seconds(pr["jam_selesai"])
                if not (jm <= detik_trx < js):
                    continue
            if pr["id_kategori"] is not None and pr["id_kategori"] not in (id_kat, id_induk):
                continue
            if pr["kuota_per_hari"] is not None:
                terpakai_hari = pr["terpakai_hari_ini"] if pr["tgl_terpakai"] == waktu.date() else 0
                if terpakai_hari >= pr["kuota_per_hari"] and pid not in dipakai:
                    continue

            if pr["jenis_promo"] == "PERSEN":
                pot = (subtotal * pr["nilai_promo"] / Decimal("100")).quantize(Decimal("1"))
            else:
                pot = min(pr["nilai_promo"], subtotal)

            if pot > best_pot:
                best_pot = pot
                best_promo = pr

        if best_promo:
            dipakai.add(best_promo["id_promo"])

        nilai_akhir = subtotal - best_pot
        total_potongan += best_pot
        total_bersih += nilai_akhir

        baris_hasil.append(
            {
                "kode_produk": kode,
                "nama_produk": p_row[1],
                "jumlah": jml,
                "harga_satuan": harga_satuan,
                "id_promo": best_promo["id_promo"] if best_promo else None,
                "kode_promo": best_promo["kode_promo"] if best_promo else "-",
                "potongan": best_pot,
                "nilai": nilai_akhir,
            }
        )

    return {
        "kasir_nama": kasir[1],
        "member": member_info,
        "baris": baris_hasil,
        "dipakai": dipakai,
        "promos": promos,
        "total_potongan": total_potongan,
        "total_bersih": total_bersih,
    }

def simpan_transaksi(conn, waktu, id_karyawan, id_member, metode, items):
    cur = conn.cursor()
    try:
        if conn.in_transaction:
            conn.rollback()
        conn.start_transaction()
        h = hitung_transaksi(cur, waktu, id_karyawan, id_member or None, items, kunci=True)
        for pid in h["dipakai"]:
            pr = h["promos"][pid]
            if (
                pr["kuota_per_hari"] is not None
                and pr["tgl_terpakai"] is not None
                and pr["tgl_terpakai"] > waktu.date()
            ):
                raise AturanError(
                    f"Tanggal transaksi lebih lama dari catatan kuota promo {pr['kode_promo']} ({pr['tgl_terpakai']})."
                )

        no_trx = nomor_berikutnya(cur)
        cur.execute(
            """
            INSERT INTO TRANSAKSI (no_transaksi, tanggal_waktu, id_karyawan, id_member, metode_bayar)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (no_trx, waktu, id_karyawan, id_member or None, metode),
        )
        for b in h["baris"]:
            cur.execute(
                """
                INSERT INTO DETAIL_TRANSAKSI (no_transaksi, kode_produk, jumlah, harga_satuan, id_promo, potongan)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (no_trx, b["kode_produk"], b["jumlah"], b["harga_satuan"], b["id_promo"], b["potongan"]),
            )
        for pid in h["dipakai"]:
            pr = h["promos"][pid]
            if pr["tgl_terpakai"] == waktu.date():
                cur.execute(
                    "UPDATE PROMO SET terpakai_hari_ini = terpakai_hari_ini + 1 WHERE id_promo = %s",
                    (pid,),
                )
            else:
                cur.execute(
                    "UPDATE PROMO SET terpakai_hari_ini = 1, tgl_terpakai = %s WHERE id_promo = %s",
                    (waktu.date(), pid),
                )
        conn.commit()
        h["no_transaksi"] = no_trx
        return h
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()

BASE_HTML = """
<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <title>Clandys POS</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; font-family: Arial, Helvetica, sans-serif; background: #f3f5f8; color: #1e293b; font-size: 13px; }
    .navbar { background: #19345e; color: #fff; padding: 12px 24px; display: flex; align-items: center; gap: 18px; flex-wrap: wrap; }
    .brand { font-weight: bold; font-size: 16px; margin-right: 8px; color: #ffffff; text-decoration: none; }
    .nav-link { color: #dbeafe; text-decoration: none; font-size: 13px; }
    .nav-link:hover { color: #ffffff; }
    .container { max-width: 1120px; margin: 22px auto; padding: 0 24px 40px 24px; }
    h2 { color: #19345e; font-size: 20px; margin: 0 0 12px 0; }
    h3 { color: #19345e; font-size: 14px; margin: 18px 0 8px 0; }
    .subtitle { color: #334155; margin: 0 0 16px 0; font-size: 13px; }
    .cards { display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 18px; }
    .card { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 18px; min-width: 115px; }
    .card-label { font-size: 12px; color: #334155; margin-bottom: 4px; }
    .card-val { font-size: 19px; font-weight: bold; color: #19345e; }
    .btn { display: inline-block; padding: 7px 13px; border-radius: 5px; text-decoration: none; font-size: 12px; border: none; cursor: pointer; font-family: inherit; }
    .btn-sm { padding: 4px 9px; font-size: 11px; border-radius: 4px; }
    .btn-primary { background: #19345e; color: #ffffff; }
    .btn-primary:hover { background: #132849; }
    .btn-secondary { background: #71717a; color: #ffffff; }
    .btn-secondary:hover { background: #52525b; }
    .btn-danger { background: #b91c1c; color: #ffffff; }
    .btn-danger:hover { background: #991b1b; }
    table { width: 100%; border-collapse: collapse; background: #ffffff; margin-top: 10px; font-size: 12.5px; }
    th { background: #19345e; color: #ffffff; text-align: left; padding: 8px 10px; font-weight: bold; }
    td { padding: 7px 10px; border-bottom: 1px solid #e2e8f0; vertical-align: middle; }
    tr:nth-child(even) td { background: #f8fafc; }
    .num { text-align: right; }
    .badge-aktif { display: inline-block; background: #dcfce7; color: #166534; padding: 2px 9px; border-radius: 10px; font-size: 11px; }
    .badge-exp { display: inline-block; background: #fee2e2; color: #991b1b; padding: 2px 9px; border-radius: 10px; font-size: 11px; }
    .form-group { margin-bottom: 11px; max-width: 320px; }
    .form-group label { display: block; margin-bottom: 4px; color: #334155; font-size: 12px; }
    .form-group input, .form-group select { width: 100%; padding: 6px 8px; border: 1px solid #94a3b8; border-radius: 3px; font-size: 12.5px; background: #fff; }
    .msg-ok { background: #dcfce7; color: #166534; border: 1px solid #86efac; padding: 9px 12px; border-radius: 5px; margin-bottom: 14px; }
    .msg-err { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; padding: 9px 12px; border-radius: 5px; margin-bottom: 14px; }
    a.link-trx { color: #1d4ed8; text-decoration: underline; }
    .tfoot-row td { background: #ffffff !important; font-weight: bold; border-top: 1px solid #cbd5e1; border-bottom: none; }
    .role-grid { display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 14px; }
    .role-box { background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 12px 14px; margin-bottom: 14px; }
  </style>
</head>
<body>
  <div class="navbar">
    <a class="brand" href="{{ url_for('beranda') }}">Clandys POS</a>
    {% if session.get('user_id') %}
      {% set akses = role_menus.get(session.get('jabatan'), []) %}
      {% if 'beranda' in akses %}<a class="nav-link" href="{{ url_for('beranda') }}">Beranda</a>{% endif %}
      {% if 'produk' in akses %}<a class="nav-link" href="{{ url_for('produk') }}">Produk</a>{% endif %}
      {% if 'member' in akses %}<a class="nav-link" href="{{ url_for('member') }}">Member</a>{% endif %}
      {% if 'kasir' in akses %}<a class="nav-link" href="{{ url_for('kasir') }}">Kasir</a>{% endif %}
      {% if 'transaksi' in akses %}<a class="nav-link" href="{{ url_for('transaksi') }}">Transaksi</a>{% endif %}
      {% if 'promo' in akses %}<a class="nav-link" href="{{ url_for('promo') }}">Promo</a>{% endif %}
      {% if 'laporan' in akses %}<a class="nav-link" href="{{ url_for('laporan') }}">Laporan</a>{% endif %}
      <div style="margin-left:auto; display:flex; align-items:center; gap:10px;">
        <span style="font-size:12px; color:#dbeafe;">{{ session.get('nama_karyawan') }} ({{ session.get('jabatan') }})</span>
        <a class="btn btn-sm btn-secondary" href="{{ url_for('ganti_password') }}">Ganti Password</a>
        <a class="btn btn-sm btn-danger" href="{{ url_for('logout') }}">Keluar</a>
      </div>
    {% else %}
      <a class="nav-link" href="{{ url_for('login', role='Kepala Toko') }}">Kepala Toko</a>
      <a class="nav-link" href="{{ url_for('login', role='Supervisor Area') }}">Supervisor Area</a>
      <a class="nav-link" href="{{ url_for('login', role='Kasir') }}">Kasir</a>
    {% endif %}
  </div>
  <div class="container">
    {% if pesan_ok %}<div class="msg-ok">{{ pesan_ok }}</div>{% endif %}
    {% if pesan_err %}<div class="msg-err">{{ pesan_err }}</div>{% endif %}
    {{ konten | safe }}
  </div>
</body>
</html>
"""

def render_page(konten, pesan_ok=None, pesan_err=None):
    return render_template_string(
        BASE_HTML,
        konten=konten,
        pesan_ok=pesan_ok,
        pesan_err=pesan_err,
        role_menus=ROLE_MENUS,
    )

@app.route("/login", methods=["GET", "POST"])
def login():
    pesan_ok = request.args.get("ok")
    pesan_err = request.args.get("err")
    role_dipilih = request.args.get("role", "Kasir")
    if role_dipilih not in ("Kepala Toko", "Supervisor Area", "Kasir"):
        role_dipilih = "Kasir"

    conn = get_conn()
    cur = conn.cursor()

    has_pw_col = True
    try:
        cur.execute("SELECT id_karyawan, nama_karyawan, jabatan, password_hash FROM KARYAWAN ORDER BY id_karyawan")
        semua_karyawan = cur.fetchall()
    except Error:
        has_pw_col = False
        cur.execute("SELECT id_karyawan, nama_karyawan, jabatan FROM KARYAWAN ORDER BY id_karyawan")
        semua_karyawan = [(r[0], r[1], r[2], None) for r in cur.fetchall()]

    if request.method == "POST":
        id_k = request.form.get("id_karyawan", "").strip()
        pw = request.form.get("password", "")

        if has_pw_col:
            cur.execute(
                "SELECT id_karyawan, nama_karyawan, jabatan, password_hash FROM KARYAWAN WHERE id_karyawan = %s",
                (id_k,),
            )
            row_user = cur.fetchone()
        else:
            cur.execute(
                "SELECT id_karyawan, nama_karyawan, jabatan FROM KARYAWAN WHERE id_karyawan = %s",
                (id_k,),
            )
            r_tmp = cur.fetchone()
            row_user = (r_tmp[0], r_tmp[1], r_tmp[2], None) if r_tmp else None

        if not row_user:
            cur.close()
            conn.close()
            return redirect(url_for("login", role=role_dipilih, err="Akun karyawan tidak ditemukan."))

        stored_hash = row_user[3]
        if has_pw_col and stored_hash:
            if not verifikasi_password(stored_hash, pw):
                cur.close()
                conn.close()
                return redirect(url_for("login", role=role_dipilih, err="Password salah."))
        elif has_pw_col and not stored_hash:
            if not pw:
                cur.close()
                conn.close()
                return redirect(url_for("login", role=role_dipilih, err="Masukkan password untuk mengaktifkan akun."))
            cur.execute(
                "UPDATE KARYAWAN SET password_hash = %s WHERE id_karyawan = %s",
                (generate_password_hash(pw), row_user[0]),
            )
            conn.commit()
        else:
            if not pw:
                cur.close()
                conn.close()
                return redirect(url_for("login", role=role_dipilih, err="Masukkan password."))

        cur.close()
        conn.close()

        session["user_id"] = row_user[0]
        session["nama_karyawan"] = row_user[1]
        session["jabatan"] = row_user[2]
        return redirect(url_for("beranda", ok=f"Login berhasil sebagai {row_user[1]} ({row_user[2]})."))

    cur.close()
    conn.close()

    tabs_html = "".join(
        [
            f'<a class="btn {"btn-primary" if r == role_dipilih else "btn-secondary"}" href="{url_for("login", role=r)}">{r}</a>'
            for r in ("Kepala Toko", "Supervisor Area", "Kasir")
        ]
    )

    kandidat = [k for k in semua_karyawan if k[2] == role_dipilih]
    if kandidat:
        opsi_akun = "".join([f'<option value="{k[0]}">{k[0]} - {k[1]}</option>' for k in kandidat])
        if role_dipilih == "Kepala Toko":
            form_html = f"""
            <form method="post">
              <div class="form-group"><label>Akun Kepala Toko</label><select name="id_karyawan" required>{opsi_akun}</select></div>
              <div class="form-group"><label>Password Kepala Toko</label><input type="password" name="password" placeholder="Masukkan password" required></div>
              <button class="btn btn-primary" type="submit">Masuk Portal Kepala Toko</button>
            </form>
            """
        elif role_dipilih == "Supervisor Area":
            form_html = f"""
            <form method="post">
              <div class="form-group"><label>Akun Supervisor Area</label><select name="id_karyawan" required>{opsi_akun}</select></div>
              <div class="form-group"><label>Password Supervisor Area</label><input type="password" name="password" placeholder="Masukkan password" required></div>
              <button class="btn btn-primary" type="submit">Masuk Portal Supervisor Area</button>
            </form>
            """
        else:
            form_html = f"""
            <form method="post">
              <div class="form-group"><label>Akun Kasir</label><select name="id_karyawan" required>{opsi_akun}</select></div>
              <div class="form-group"><label>Password Kasir</label><input type="password" name="password" placeholder="Masukkan password" required></div>
              <button class="btn btn-primary" type="submit">Buka Meja Kasir</button>
            </form>
            """
    else:
        form_html = f'<p class="subtitle">Belum ada akun dengan jabatan <b>{role_dipilih}</b> pada tabel KARYAWAN.</p>'

    info_role = {
        "Kepala Toko": "<strong>Jobdesk Kepala Toko:</strong> Memantau omzet bersih, laporan analitis penjualan, promo, produk, member, dan seluruh transaksi.",
        "Supervisor Area": "<strong>Jobdesk Supervisor Area:</strong> Mengelola produk, promo, data member, dan memantau riwayat transaksi operasional.",
        "Kasir": "<strong>Jobdesk Kasir:</strong> Melayani transaksi penjualan di kasir, mendaftarkan member baru, dan melihat struk transaksi.",
    }

    konten = f"""
    <div style="max-width:540px; margin:24px auto; background:#fff; padding:22px; border:1px solid #e2e8f0; border-radius:8px;">
      <h2>Login Clandys POS</h2>
      <p class="subtitle">Pilih jenis login sesuai jabatan dan jobdesk.</p>
      <div class="role-grid">{tabs_html}</div>
      <div class="role-box">{info_role[role_dipilih]}</div>
      {form_html}
    </div>
    """
    return render_page(konten, pesan_ok=pesan_ok, pesan_err=pesan_err)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login", ok="Anda telah keluar."))

@app.route("/ganti-password", methods=["GET", "POST"])
@login_required
def ganti_password():
    pesan_err = request.args.get("err")
    user_id = session.get("user_id")
    nama_karyawan = session.get("nama_karyawan", "")
    jabatan = session.get("jabatan", "")

    if request.method == "POST":
        pw_lama = request.form.get("password_lama", "")
        pw_baru = request.form.get("password_baru", "")
        pw_konfirmasi = request.form.get("konfirmasi_password", "")

        if not pw_lama or not pw_baru or not pw_konfirmasi:
            pesan_err = "Semua kolom password wajib diisi."
        elif pw_baru != pw_konfirmasi:
            pesan_err = "Password baru dan konfirmasi password tidak cocok."
        elif len(pw_baru) < 4:
            pesan_err = "Password baru minimal 4 karakter."
        elif pw_baru == pw_lama:
            pesan_err = "Password baru harus berbeda dengan password lama."
        else:
            conn = get_conn()
            cur = conn.cursor()
            try:
                cur.execute(
                    "SELECT password_hash FROM KARYAWAN WHERE id_karyawan = %s",
                    (user_id,),
                )
                row = cur.fetchone()
                if not row:
                    cur.close()
                    conn.close()
                    session.clear()
                    return redirect(url_for("login", err="Akun tidak ditemukan."))

                if not verifikasi_password(row[0], pw_lama):
                    pesan_err = "Password lama salah."
                else:
                    hash_baru = generate_password_hash(pw_baru)
                    cur.execute(
                        "UPDATE KARYAWAN SET password_hash = %s WHERE id_karyawan = %s",
                        (hash_baru, user_id),
                    )
                    conn.commit()
                    cur.close()
                    conn.close()
                    return redirect(url_for("beranda", ok="Password berhasil diperbarui."))
            except Exception as e:
                conn.rollback()
                pesan_err = terjemahkan_error_mysql(e)
            finally:
                try:
                    cur.close()
                    conn.close()
                except Exception:
                    pass

    konten = f"""
    <div style="max-width:460px; margin:24px auto; background:#fff; padding:22px; border:1px solid #e2e8f0; border-radius:8px;">
      <h2>Ganti Password</h2>
      <p class="subtitle">Akun: <b>{nama_karyawan}</b> ({user_id} — {jabatan})</p>
      <form method="post">
        <div class="form-group">
          <label>Password lama</label>
          <input type="password" name="password_lama" required>
        </div>
        <div class="form-group">
          <label>Password baru</label>
          <input type="password" name="password_baru" required>
        </div>
        <div class="form-group">
          <label>Konfirmasi password baru</label>
          <input type="password" name="konfirmasi_password" required>
        </div>
        <button class="btn btn-primary" type="submit">Simpan Password</button>
        <a class="btn btn-secondary" href="{url_for('beranda')}">Batal</a>
      </form>
    </div>
    """
    return render_page(konten, pesan_err=pesan_err)

@app.route("/")
@login_required
def beranda():
    pesan_ok = request.args.get("ok")
    pesan_err = request.args.get("err")
    jabatan = session.get("jabatan")
    nama = session.get("nama_karyawan")
    user_id = session.get("user_id")

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM PRODUK) AS n_produk,
            (SELECT COUNT(*) FROM MEMBER) AS n_member,
            (SELECT COUNT(*) FROM TRANSAKSI) AS n_transaksi,
            (SELECT COUNT(*) FROM PROMO) AS n_promo,
            (SELECT COALESCE(SUM(jumlah * harga_satuan - potongan), 0) FROM DETAIL_TRANSAKSI) AS omzet_bersih,
            (SELECT COUNT(*) FROM TRANSAKSI WHERE id_karyawan = %s) AS trx_saya
        """,
        (user_id,),
    )
    n_produk, n_member, n_transaksi, n_promo, omzet_bersih, trx_saya = cur.fetchone()
    cur.close()
    conn.close()

    if jabatan == "Kepala Toko":
        konten = f"""
        <h2>Beranda — Kepala Toko</h2>
        <p class="subtitle">Halo {nama} | Ringkasan performa bisnis Toko Clandys</p>
        <div class="cards">
          <div class="card"><div class="card-label">Omzet Bersih</div><div class="card-val">{format_rp(omzet_bersih)}</div></div>
          <div class="card"><div class="card-label">Transaksi</div><div class="card-val">{n_transaksi}</div></div>
          <div class="card"><div class="card-label">Produk</div><div class="card-val">{n_produk}</div></div>
          <div class="card"><div class="card-label">Member</div><div class="card-val">{n_member}</div></div>
          <div class="card"><div class="card-label">Promo</div><div class="card-val">{n_promo}</div></div>
        </div>
        <a class="btn btn-primary" href="{url_for('laporan')}">Lihat Laporan</a>
        <a class="btn btn-secondary" href="{url_for('promo')}">Daftar Promo</a>
        <a class="btn btn-secondary" href="{url_for('produk')}">Kelola Produk</a>
        """
    elif jabatan == "Supervisor Area":
        konten = f"""
        <h2>Beranda — Supervisor Area</h2>
        <p class="subtitle">Halo {nama} | Kontrol operasional produk, promo, dan member</p>
        <div class="cards">
          <div class="card"><div class="card-label">Produk</div><div class="card-val">{n_produk}</div></div>
          <div class="card"><div class="card-label">Promo</div><div class="card-val">{n_promo}</div></div>
          <div class="card"><div class="card-label">Member</div><div class="card-val">{n_member}</div></div>
          <div class="card"><div class="card-label">Transaksi</div><div class="card-val">{n_transaksi}</div></div>
        </div>
        <a class="btn btn-primary" href="{url_for('produk')}">Kelola Produk</a>
        <a class="btn btn-secondary" href="{url_for('promo')}">Daftar Promo</a>
        <a class="btn btn-secondary" href="{url_for('transaksi')}">Daftar Transaksi</a>
        """
    else:
        konten = f"""
        <h2>Beranda — Kasir</h2>
        <p class="subtitle">Halo {nama} ({user_id}) | Layanan transaksi dan keanggotaan</p>
        <div class="cards">
          <div class="card"><div class="card-label">Transaksi Dilayani</div><div class="card-val">{trx_saya}</div></div>
          <div class="card"><div class="card-label">Member</div><div class="card-val">{n_member}</div></div>
          <div class="card"><div class="card-label">Promo</div><div class="card-val">{n_promo}</div></div>
        </div>
        <a class="btn btn-primary" href="{url_for('kasir')}">Transaksi Baru</a>
        <a class="btn btn-secondary" href="{url_for('member_tambah')}">Daftarkan Member</a>
        <a class="btn btn-secondary" href="{url_for('transaksi')}">Riwayat Transaksi</a>
        """
    return render_page(konten, pesan_ok=pesan_ok, pesan_err=pesan_err)

@app.route("/produk")
@role_required("Kepala Toko", "Supervisor Area")
def produk():
    pesan_ok = request.args.get("ok")
    pesan_err = request.args.get("err")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT p.kode_produk, p.nama_produk, p.satuan, p.harga_jual, p.harga_member, k.nama_kategori
        FROM PRODUK p
        JOIN KATEGORI k ON k.id_kategori = p.id_kategori
        ORDER BY p.kode_produk
        """
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()

    tr_html = "".join(
        [
            f"""<tr>
                <td>{r[0]}</td>
                <td>{r[1]}</td>
                <td>{r[2]}</td>
                <td class="num">{format_rp(r[3])}</td>
                <td class="num">{format_rp(r[4])}</td>
                <td>{r[5]}</td>
                <td style="text-align:right; white-space:nowrap;">
                  <a class="btn btn-sm btn-secondary" href="{url_for('produk_ubah', kode=r[0])}">Ubah</a>
                  <form method="post" action="{url_for('produk_hapus', kode=r[0])}" style="display:inline;" onsubmit="return confirm('Hapus produk {r[0]}?');">
                    <button class="btn btn-sm btn-danger" type="submit">Hapus</button>
                  </form>
                </td>
            </tr>"""
            for r in rows
        ]
    )
    konten = f"""
    <h2>Produk</h2>
    <a class="btn btn-primary" href="{url_for('produk_tambah')}">+ Tambah produk</a>
    <table>
      <tr>
        <th>Kode</th><th>Nama</th><th>Satuan</th>
        <th class="num">Harga Umum</th><th class="num">Harga Member</th>
        <th>Kategori</th><th></th>
      </tr>
      {tr_html}
    </table>
    """
    return render_page(konten, pesan_ok, pesan_err)

@app.route("/produk/tambah", methods=["GET", "POST"])
@role_required("Kepala Toko", "Supervisor Area")
def produk_tambah():
    pesan_err = None
    conn = get_conn()
    cur = conn.cursor()

    if request.method == "POST":
        try:
            kode = request.form["kode_produk"].strip()
            nama = request.form["nama_produk"].strip()
            satuan = request.form["satuan"].strip()
            try:
                h_jual = Decimal(request.form["harga_jual"].strip())
                h_member = Decimal(request.form["harga_member"].strip())
            except Exception:
                raise AturanError("Harga harus berupa angka yang valid.")
            id_kat = request.form["id_kategori"].strip()

            cur.execute(
                """
                INSERT INTO PRODUK (kode_produk, nama_produk, id_kategori, satuan, harga_jual, harga_member)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (kode, nama, id_kat, satuan, h_jual, h_member),
            )
            conn.commit()
            cur.close()
            conn.close()
            return redirect(url_for("produk", ok=f"Produk {kode} berhasil ditambahkan."))
        except Exception as e:
            conn.rollback()
            pesan_err = terjemahkan_error_mysql(e)

    cur.execute("SELECT id_kategori, nama_kategori FROM KATEGORI WHERE id_induk IS NOT NULL ORDER BY id_kategori")
    opsi_kat = "".join([f'<option value="{r[0]}">{r[0]} - {r[1]}</option>' for r in cur.fetchall()])
    cur.close()
    conn.close()

    konten = f"""
    <h2>Tambah Produk</h2>
    <form method="post">
      <div class="form-group"><label>Kode produk</label><input name="kode_produk" required></div>
      <div class="form-group"><label>Nama produk</label><input name="nama_produk" required></div>
      <div class="form-group"><label>Satuan</label><input name="satuan" required></div>
      <div class="form-group"><label>Harga Umum (harga_jual)</label><input name="harga_jual" required></div>
      <div class="form-group"><label>Harga Member (harus lebih murah)</label><input name="harga_member" required></div>
      <div class="form-group"><label>Kategori</label><select name="id_kategori">{opsi_kat}</select></div>
      <button class="btn btn-primary" type="submit">Simpan</button>
      <a class="btn btn-secondary" href="{url_for('produk')}">Batal</a>
    </form>
    """
    return render_page(konten, pesan_err=pesan_err)

@app.route("/produk/ubah/<kode>", methods=["GET", "POST"])
@role_required("Kepala Toko", "Supervisor Area")
def produk_ubah(kode):
    pesan_err = None
    conn = get_conn()
    cur = conn.cursor()

    if request.method == "POST":
        try:
            nama = request.form["nama_produk"].strip()
            satuan = request.form["satuan"].strip()
            try:
                h_jual = Decimal(request.form["harga_jual"].strip())
                h_member = Decimal(request.form["harga_member"].strip())
            except Exception:
                raise AturanError("Harga harus berupa angka yang valid.")
            id_kat = request.form["id_kategori"].strip()

            cur.execute(
                """
                UPDATE PRODUK
                SET nama_produk = %s, satuan = %s, harga_jual = %s, harga_member = %s, id_kategori = %s
                WHERE kode_produk = %s
                """,
                (nama, satuan, h_jual, h_member, id_kat, kode),
            )
            conn.commit()
            cur.close()
            conn.close()
            return redirect(url_for("produk", ok=f"Produk {kode} berhasil diperbarui."))
        except Exception as e:
            conn.rollback()
            pesan_err = terjemahkan_error_mysql(e)

    cur.execute(
        "SELECT kode_produk, nama_produk, satuan, harga_jual, harga_member, id_kategori FROM PRODUK WHERE kode_produk = %s",
        (kode,),
    )
    p = cur.fetchone()
    if not p:
        cur.close()
        conn.close()
        return redirect(url_for("produk", err="Produk tidak ditemukan."))

    cur.execute("SELECT id_kategori, nama_kategori FROM KATEGORI WHERE id_induk IS NOT NULL ORDER BY id_kategori")
    opsi_kat = "".join(
        [
            f'<option value="{r[0]}" {"selected" if r[0] == p[5] else ""}>{r[0]} - {r[1]}</option>'
            for r in cur.fetchall()
        ]
    )
    cur.close()
    conn.close()

    konten = f"""
    <h2>Ubah produk</h2>
    <form method="post">
      <div class="form-group"><label>Kode produk</label><input value="{p[0]}" readonly></div>
      <div class="form-group"><label>Nama produk</label><input name="nama_produk" value="{p[1]}" required></div>
      <div class="form-group"><label>Satuan</label><input name="satuan" value="{p[2]}" required></div>
      <div class="form-group"><label>Harga Umum (harga_jual)</label><input name="harga_jual" value="{p[3]}" required></div>
      <div class="form-group"><label>Harga Member (harus lebih murah)</label><input name="harga_member" value="{p[4]}" required></div>
      <div class="form-group"><label>Kategori</label><select name="id_kategori">{opsi_kat}</select></div>
      <button class="btn btn-primary" type="submit">Simpan</button>
      <a class="btn btn-secondary" href="{url_for('produk')}">Batal</a>
    </form>
    """
    return render_page(konten, pesan_err=pesan_err)

@app.route("/produk/hapus/<kode>", methods=["POST"])
@role_required("Kepala Toko", "Supervisor Area")
def produk_hapus(kode):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM PRODUK WHERE kode_produk = %s", (kode,))
        conn.commit()
        return redirect(url_for("produk", ok=f"Produk {kode} berhasil dihapus."))
    except Exception as e:
        conn.rollback()
        return redirect(url_for("produk", err=terjemahkan_error_mysql(e)))
    finally:
        cur.close()
        conn.close()

@app.route("/member")
@login_required
def member():
    pesan_ok = request.args.get("ok")
    pesan_err = request.args.get("err")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id_member, nama_member, tgl_daftar, biaya_keanggotaan FROM MEMBER ORDER BY id_member")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    hari_ini = date(2026, 10, 16)
    tr_html = ""
    for idm, nama, tgl_d, biaya in rows:
        sampai = berlaku_sampai_member(tgl_d)
        aktif = is_member_aktif(tgl_d, hari_ini)
        badge = '<span class="badge-aktif">aktif</span>' if aktif else '<span class="badge-exp">kedaluwarsa</span>'
        tr_html += f"""<tr>
            <td>{idm}</td>
            <td>{nama}</td>
            <td>{tgl_d}</td>
            <td>{sampai}</td>
            <td>{badge}</td>
            <td class="num">{format_rp(biaya)}</td>
            <td style="text-align:right; white-space:nowrap;">
              <a class="btn btn-sm btn-secondary" href="{url_for('member_ubah', idm=idm)}">Ubah</a>
              <form method="post" action="{url_for('member_hapus', idm=idm)}" style="display:inline;" onsubmit="return confirm('Hapus member {idm}?');">
                <button class="btn btn-sm btn-danger" type="submit">Hapus</button>
              </form>
            </td>
        </tr>"""

    konten = f"""
    <h2>Member</h2>
    <p class="subtitle">Biaya keanggotaan Rp15.000, berlaku 1 tahun sejak tanggal daftar.</p>
    <a class="btn btn-primary" href="{url_for('member_tambah')}">+ Daftarkan member</a>
    <table>
      <tr>
        <th>ID</th><th>Nama</th><th>Tanggal daftar</th><th>Berlaku sampai</th>
        <th>Status hari ini</th><th class="num">Biaya</th><th></th>
      </tr>
      {tr_html}
    </table>
    """
    return render_page(konten, pesan_ok, pesan_err)

@app.route("/member/tambah", methods=["GET", "POST"])
@login_required
def member_tambah():
    pesan_err = None
    if request.method == "POST":
        conn = get_conn()
        cur = conn.cursor()
        try:
            idm = request.form["id_member"].strip()
            nama = request.form["nama_member"].strip()
            tgl = request.form["tgl_daftar"].strip()
            biaya = Decimal(request.form.get("biaya_keanggotaan", "15000").strip())
            cur.execute(
                "INSERT INTO MEMBER (id_member, nama_member, tgl_daftar, biaya_keanggotaan) VALUES (%s, %s, %s, %s)",
                (idm, nama, tgl, biaya),
            )
            conn.commit()
            cur.close()
            conn.close()
            return redirect(url_for("member", ok=f"Member {idm} berhasil didaftarkan."))
        except Exception as e:
            conn.rollback()
            cur.close()
            conn.close()
            pesan_err = terjemahkan_error_mysql(e)

    konten = f"""
    <h2>Daftarkan member</h2>
    <form method="post">
      <div class="form-group"><label>ID member</label><input name="id_member" placeholder="MB06" required></div>
      <div class="form-group"><label>Nama member</label><input name="nama_member" required></div>
      <div class="form-group"><label>Tanggal daftar</label><input name="tgl_daftar" type="date" value="2026-10-20" required></div>
      <div class="form-group"><label>Biaya keanggotaan</label><input name="biaya_keanggotaan" value="15000.00" required></div>
      <button class="btn btn-primary" type="submit">Simpan</button>
      <a class="btn btn-secondary" href="{url_for('member')}">Batal</a>
    </form>
    """
    return render_page(konten, pesan_err=pesan_err)

@app.route("/member/ubah/<idm>", methods=["GET", "POST"])
@login_required
def member_ubah(idm):
    pesan_err = None
    conn = get_conn()
    cur = conn.cursor()
    if request.method == "POST":
        try:
            nama = request.form["nama_member"].strip()
            tgl = request.form["tgl_daftar"].strip()
            cur.execute(
                "UPDATE MEMBER SET nama_member = %s, tgl_daftar = %s WHERE id_member = %s",
                (nama, tgl, idm),
            )
            conn.commit()
            cur.close()
            conn.close()
            return redirect(url_for("member", ok=f"Data member {idm} berhasil diperbarui."))
        except Exception as e:
            conn.rollback()
            pesan_err = terjemahkan_error_mysql(e)

    cur.execute("SELECT id_member, nama_member, tgl_daftar FROM MEMBER WHERE id_member = %s", (idm,))
    m = cur.fetchone()
    cur.close()
    conn.close()
    if not m:
        return redirect(url_for("member", err="Member tidak ditemukan."))

    konten = f"""
    <h2>Ubah member</h2>
    <form method="post">
      <div class="form-group"><label>ID member</label><input value="{m[0]}" readonly></div>
      <div class="form-group"><label>Nama member</label><input name="nama_member" value="{m[1]}" required></div>
      <div class="form-group"><label>Tanggal daftar</label><input name="tgl_daftar" type="date" value="{m[2]}" required></div>
      <button class="btn btn-primary" type="submit">Simpan</button>
      <a class="btn btn-secondary" href="{url_for('member')}">Batal</a>
    </form>
    """
    return render_page(konten, pesan_err=pesan_err)

@app.route("/member/hapus/<idm>", methods=["POST"])
@login_required
def member_hapus(idm):
    conn = get_conn()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM MEMBER WHERE id_member = %s", (idm,))
        conn.commit()
        return redirect(url_for("member", ok=f"Member {idm} berhasil dihapus."))
    except Exception as e:
        conn.rollback()
        return redirect(url_for("member", err=terjemahkan_error_mysql(e)))
    finally:
        cur.close()
        conn.close()

@app.route("/kasir", methods=["GET", "POST"])
@role_required("Kepala Toko", "Kasir")
def kasir():
    pesan_ok = pesan_err = None
    pratinjau = None

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT id_karyawan, nama_karyawan, jabatan FROM KARYAWAN ORDER BY id_karyawan")
    karyawan_list = cur.fetchall()
    cur.execute("SELECT id_member, nama_member FROM MEMBER ORDER BY id_member")
    member_list = cur.fetchall()
    cur.execute("SELECT kode_produk, nama_produk, harga_jual FROM PRODUK ORDER BY kode_produk")
    produk_list = cur.fetchall()

    sel_kasir = session.get("user_id") if session.get("jabatan") == "Kasir" else "KR01"
    sel_member = ""
    sel_metode = "QRIS"
    sel_waktu = "2026-10-12T08:30"
    baris_form = [("", "") for _ in range(6)]

    if request.method == "POST":
        sel_kasir = request.form.get("id_karyawan", sel_kasir)
        sel_member = request.form.get("id_member", "")
        sel_metode = request.form.get("metode_bayar", "QRIS")
        sel_waktu = request.form.get("tanggal_waktu", "2026-10-12T08:30")
        aksi = request.form.get("aksi", "hitung")

        kodes = request.form.getlist("kode_produk")
        jumlahs = request.form.getlist("jumlah")
        items = []
        baris_form = []
        for i in range(6):
            k_val = kodes[i].strip() if i < len(kodes) else ""
            j_str = jumlahs[i].strip() if i < len(jumlahs) else ""
            baris_form.append((k_val, j_str))
            if k_val or j_str:
                try:
                    j_val = int(j_str) if j_str else 0
                except ValueError:
                    j_val = 0
                items.append((k_val, j_val))

        try:
            waktu_dt = datetime.fromisoformat(sel_waktu)
            if aksi == "hitung":
                pratinjau = hitung_transaksi(cur, waktu_dt, sel_kasir, sel_member or None, items, kunci=False)
            elif aksi == "simpan":
                cur.close()
                hasil = simpan_transaksi(conn, waktu_dt, sel_kasir, sel_member or None, sel_metode, items)
                conn.close()
                return redirect(url_for("struk", no_trx=hasil["no_transaksi"], ok="Transaksi berhasil disimpan."))
        except Exception as e:
            pesan_err = terjemahkan_error_mysql(e)

    cur.close()
    conn.close()

    opsi_kasir = "".join(
        [
            f'<option value="{r[0]}" {"selected" if r[0] == sel_kasir else ""}>{r[1]}</option>'
            for r in karyawan_list
            if r[2] == "Kasir"
        ]
    )
    opsi_member = '<option value="">- (Non-member)</option>' + "".join(
        [
            f'<option value="{r[0]}" {"selected" if r[0] == sel_member else ""}>{r[0]} - {r[1]}</option>'
            for r in member_list
        ]
    )
    opsi_metode = "".join(
        [
            f'<option value="{m}" {"selected" if m == sel_metode else ""}>{m}</option>'
            for m in ("QRIS", "Tunai", "Debit")
        ]
    )

    baris_input_html = ""
    for idx in range(6):
        k_sel, j_sel = baris_form[idx]
        opsi_p = '<option value="">-</option>' + "".join(
            [
                f'<option value="{p[0]}" {"selected" if p[0] == k_sel else ""}>{p[0]} - {p[1]} ({format_rp(p[2])})</option>'
                for p in produk_list
            ]
        )
        baris_input_html += f"""<tr>
          <td style="width:45%;"><select name="kode_produk" style="width:235px; padding:4px;">{opsi_p}</select></td>
          <td><input name="jumlah" value="{j_sel}" style="width:235px; padding:4px;"></td>
        </tr>"""

    pratinjau_html = ""
    if pratinjau:
        if pratinjau["member"]:
            m_info = pratinjau["member"]
            if m_info["aktif"]:
                info_m = f'Member: {m_info["nama_member"]} <span class="badge-aktif">aktif: harga member</span>'
            else:
                info_m = f'Member: {m_info["nama_member"]} <span class="badge-exp">tidak aktif: harga umum</span>'
        else:
            info_m = "Pembeli umum (harga umum)"

        tr_p = "".join(
            [
                f"""<tr>
                    <td>{b["nama_produk"]}</td>
                    <td class="num">{b["jumlah"]}</td>
                    <td class="num">{format_rp(b["harga_satuan"])}</td>
                    <td>{b["kode_promo"]}</td>
                    <td class="num">{format_rp(b["potongan"])}</td>
                    <td class="num">{format_rp(b["nilai"])}</td>
                </tr>"""
                for b in pratinjau["baris"]
            ]
        )
        pratinjau_html = f"""
        <h3>Pratinjau (belum disimpan)</h3>
        <p class="subtitle">Kasir: {pratinjau["kasir_nama"]} | {info_m}</p>
        <table>
          <tr>
            <th>Produk</th><th class="num">Jumlah</th><th class="num">Harga satuan</th>
            <th>Promo</th><th class="num">Potongan</th><th class="num">Nilai</th>
          </tr>
          {tr_p}
          <tr class="tfoot-row">
            <td colspan="4">Total</td>
            <td class="num">{format_rp(pratinjau["total_potongan"])}</td>
            <td class="num">{format_rp(pratinjau["total_bersih"])}</td>
          </tr>
        </table>
        """

    konten = f"""
    <h2>Kasir: transaksi baru</h2>
    <form method="post">
      <div class="form-group"><label>Kasir</label><select name="id_karyawan">{opsi_kasir}</select></div>
      <div class="form-group"><label>Member (opsional)</label><select name="id_member">{opsi_member}</select></div>
      <div class="form-group"><label>Metode bayar</label><select name="metode_bayar">{opsi_metode}</select></div>
      <div class="form-group"><label>Tanggal dan jam transaksi</label><input type="datetime-local" name="tanggal_waktu" value="{sel_waktu}" required></div>

      <h3>Barang</h3>
      <table>
        <tr><th>Produk</th><th>Jumlah</th></tr>
        {baris_input_html}
      </table>
      <div style="margin-top:12px;">
        <button class="btn btn-primary" type="submit" name="aksi" value="hitung">Hitung (pratinjau)</button>
        <button class="btn btn-primary" type="submit" name="aksi" value="simpan">Simpan transaksi</button>
      </div>
    </form>
    {pratinjau_html}
    """
    return render_page(konten, pesan_ok, pesan_err)

@app.route("/transaksi")
@login_required
def transaksi():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT t.no_transaksi, t.tanggal_waktu, k.nama_karyawan, COALESCE(m.nama_member, '-'),
               t.metode_bayar, COALESCE(SUM(dt.jumlah * dt.harga_satuan - dt.potongan), 0)
        FROM TRANSAKSI t
        JOIN KARYAWAN k ON k.id_karyawan = t.id_karyawan
        LEFT JOIN MEMBER m ON m.id_member = t.id_member
        LEFT JOIN DETAIL_TRANSAKSI dt ON dt.no_transaksi = t.no_transaksi
        GROUP BY t.no_transaksi, t.tanggal_waktu, k.nama_karyawan, m.nama_member, t.metode_bayar
        ORDER BY t.no_transaksi DESC
        """
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()

    tr_html = "".join(
        [
            f"""<tr>
                <td><a class="link-trx" href="{url_for('struk', no_trx=r[0])}">{r[0]}</a></td>
                <td>{r[1]}</td>
                <td>{r[2]}</td>
                <td>{r[3]}</td>
                <td>{r[4]}</td>
                <td class="num">{format_rp(r[5])}</td>
            </tr>"""
            for r in rows
        ]
    )
    konten = f"""
    <h2>Daftar transaksi</h2>
    <table>
      <tr><th>No</th><th>Tanggal dan jam</th><th>Kasir</th><th>Member</th><th>Bayar</th><th class="num">Nilai bersih</th></tr>
      {tr_html}
    </table>
    """
    return render_page(konten)

@app.route("/transaksi/<no_trx>")
@login_required
def struk(no_trx):
    pesan_ok = request.args.get("ok")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT t.no_transaksi, t.tanggal_waktu, k.nama_karyawan, t.metode_bayar,
               m.id_member, m.nama_member, m.tgl_daftar
        FROM TRANSAKSI t
        JOIN KARYAWAN k ON k.id_karyawan = t.id_karyawan
        LEFT JOIN MEMBER m ON m.id_member = t.id_member
        WHERE t.no_transaksi = %s
        """,
        (no_trx,),
    )
    header = cur.fetchone()
    if not header:
        cur.close()
        conn.close()
        return redirect(url_for("transaksi"))

    cur.execute(
        """
        SELECT p.nama_produk, d.jumlah, d.harga_satuan, COALESCE(pr.kode_promo, '-'),
               d.potongan, (d.jumlah * d.harga_satuan - d.potongan)
        FROM DETAIL_TRANSAKSI d
        JOIN PRODUK p ON p.kode_produk = d.kode_produk
        LEFT JOIN PROMO pr ON pr.id_promo = d.id_promo
        WHERE d.no_transaksi = %s
        """,
        (no_trx,),
    )
    items = cur.fetchall()
    cur.close()
    conn.close()

    member_str = "-"
    if header[4]:
        aktif = is_member_aktif(header[6], header[1].date())
        badge = '<span class="badge-aktif">aktif</span>' if aktif else '<span class="badge-exp">kedaluwarsa</span>'
        member_str = f"{header[5]} {badge}"

    sebelum = sum(Decimal(str(r[1])) * Decimal(str(r[2])) for r in items)
    tot_pot = sum(Decimal(str(r[4])) for r in items)
    tot_akhir = sum(Decimal(str(r[5])) for r in items)

    tr_html = "".join(
        [
            f"""<tr>
                <td>{r[0]}</td>
                <td class="num">{r[1]}</td>
                <td class="num">{format_rp(r[2])}</td>
                <td>{r[3]}</td>
                <td class="num">{format_rp(r[4])}</td>
                <td class="num">{format_rp(r[5])}</td>
            </tr>"""
            for r in items
        ]
    )
    konten = f"""
    <h2>Struk {header[0]}</h2>
    <p class="subtitle">{header[1]} | Kasir: {header[2]} | Bayar: {header[3]} | Member: {member_str}</p>
    <table>
      <tr>
        <th>Produk</th><th class="num">Jumlah</th><th class="num">Harga satuan</th>
        <th>Promo</th><th class="num">Potongan</th><th class="num">Nilai</th>
      </tr>
      {tr_html}
      <tr class="tfoot-row">
        <td colspan="4">Total <span style="font-weight:normal;">(sebelum potongan {format_rp(sebelum)})</span></td>
        <td class="num">{format_rp(tot_pot)}</td>
        <td class="num">{format_rp(tot_akhir)}</td>
      </tr>
    </table>
    <div style="margin-top:14px;">
      <a class="btn btn-secondary" href="{url_for('transaksi')}">Kembali</a>
    </div>
    """
    return render_page(konten, pesan_ok=pesan_ok)

@app.route("/promo")
@role_required("Kepala Toko", "Supervisor Area")
def promo():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT pr.kode_promo, pr.momen_promo, pr.jenis_promo, pr.nilai_promo,
               pr.mulai_berlaku, pr.berlaku_sampai, pr.jam_mulai, pr.jam_selesai,
               COALESCE(k.nama_kategori, 'Semua'), pr.kuota_per_hari,
               pr.terpakai_hari_ini, pr.tgl_terpakai
        FROM PROMO pr
        LEFT JOIN KATEGORI k ON k.id_kategori = pr.id_kategori
        ORDER BY pr.id_promo
        """
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()

    tr_html = ""
    for r in rows:
        nilai_str = str(int(r[3])) if r[3] == int(r[3]) else str(r[3])
        periode_str = f"{r[4].strftime('%Y-%m-%d %H:%M')} s.d.<br>{r[5].strftime('%Y-%m-%d %H:%M')}"
        jam_str = f"{format_time_obj(r[6])} -<br>{format_time_obj(r[7])}" if r[6] is not None else "sepanjang hari"
        kuota_str = "tanpa<br>batas" if r[9] is None else str(r[9])
        terpakai_str = f"{r[10]}<br>({r[11]})" if r[11] else str(r[10])
        tr_html += f"""<tr>
            <td>{r[0]}</td>
            <td>{r[1]}</td>
            <td>{r[2]}</td>
            <td class="num">{nilai_str}</td>
            <td>{periode_str}</td>
            <td>{jam_str}</td>
            <td>{r[8]}</td>
            <td class="num">{kuota_str}</td>
            <td class="num">{terpakai_str}</td>
        </tr>"""

    konten = f"""
    <h2>Daftar promo</h2>
    <table>
      <tr>
        <th>Kode</th><th>Momen</th><th>Jenis</th><th class="num">Nilai</th>
        <th>Periode</th><th>Jam harian</th><th>Kategori</th>
        <th class="num">Kuota/<br>hari</th><th class="num">Terpakai</th>
      </tr>
      {tr_html}
    </table>
    """
    return render_page(konten)

@app.route("/laporan")
@role_required("Kepala Toko")
def laporan():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        SELECT p.kode_produk, p.nama_produk, SUM(d.jumlah) AS unit_terjual,
               SUM(d.jumlah * d.harga_satuan - d.potongan) AS nilai_penjualan
        FROM DETAIL_TRANSAKSI d
        JOIN PRODUK p ON p.kode_produk = d.kode_produk
        GROUP BY p.kode_produk, p.nama_produk
        ORDER BY unit_terjual DESC, nilai_penjualan DESC
        LIMIT 5
        """
    )
    q_terlaris = cur.fetchall()

    cur.execute(
        """
        SELECT DATE(t.tanggal_waktu) AS tanggal,
               COUNT(DISTINCT t.no_transaksi) AS jumlah_transaksi,
               SUM(d.jumlah * d.harga_satuan - d.potongan) AS omzet
        FROM TRANSAKSI t
        JOIN DETAIL_TRANSAKSI d ON d.no_transaksi = t.no_transaksi
        GROUP BY DATE(t.tanggal_waktu)
        ORDER BY tanggal
        """
    )
    q_harian = cur.fetchall()

    cur.execute(
        """
        SELECT k.nama_karyawan,
               COUNT(DISTINCT t.no_transaksi) AS jumlah_transaksi,
               SUM(d.jumlah * d.harga_satuan - d.potongan) AS nilai_penjualan
        FROM KARYAWAN k
        JOIN TRANSAKSI t ON t.id_karyawan = k.id_karyawan
        JOIN DETAIL_TRANSAKSI d ON d.no_transaksi = t.no_transaksi
        GROUP BY k.id_karyawan, k.nama_karyawan
        ORDER BY nilai_penjualan DESC
        """
    )
    q_kasir = cur.fetchall()

    cur.execute(
        """
        SELECT r.kode_promo,
               COUNT(DISTINCT d.no_transaksi) AS transaksi_pemakai,
               COALESCE(SUM(d.potongan), 0) AS total_potongan
        FROM PROMO r
        LEFT JOIN DETAIL_TRANSAKSI d ON d.id_promo = r.id_promo
        GROUP BY r.id_promo, r.kode_promo
        ORDER BY total_potongan DESC
        """
    )
    q_promo = cur.fetchall()

    cur.execute(
        """
        SELECT HOUR(t.tanggal_waktu) AS jam,
               COUNT(DISTINCT t.no_transaksi) AS jumlah_transaksi,
               SUM(d.jumlah * d.harga_satuan - d.potongan) AS nilai_penjualan
        FROM TRANSAKSI t
        JOIN DETAIL_TRANSAKSI d ON d.no_transaksi = t.no_transaksi
        GROUP BY HOUR(t.tanggal_waktu)
        ORDER BY jam
        """
    )
    q_jam = cur.fetchall()

    cur.close()
    conn.close()

    t1 = "".join(
        [f"<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td><td>{format_desimal_laporan(r[3])}</td></tr>" for r in q_terlaris]
    )
    t2 = "".join(
        [f"<tr><td>{r[0]}</td><td>{r[1]}</td><td>{format_desimal_laporan(r[2])}</td></tr>" for r in q_harian]
    )
    t3 = "".join(
        [f"<tr><td>{r[0]}</td><td>{r[1]}</td><td>{format_desimal_laporan(r[2])}</td></tr>" for r in q_kasir]
    )
    t4 = "".join(
        [f"<tr><td>{r[0]}</td><td>{r[1]}</td><td>{format_desimal_laporan(r[2])}</td></tr>" for r in q_promo]
    )
    t5 = "".join(
        [f"<tr><td>{r[0]}</td><td>{r[1]}</td><td>{format_desimal_laporan(r[2])}</td></tr>" for r in q_jam]
    )

    konten = f"""
    <h2>Laporan analitis</h2>

    <h3>Produk terlaris (5 teratas)</h3>
    <table>
      <tr><th>kode_produk</th><th>nama_produk</th><th>unit_terjual</th><th>nilai_penjualan</th></tr>
      {t1}
    </table>

    <h3>Omzet harian</h3>
    <table>
      <tr><th>tanggal</th><th>jumlah_transaksi</th><th>omzet</th></tr>
      {t2}
    </table>

    <h3>Penjualan per kasir</h3>
    <table>
      <tr><th>nama_karyawan</th><th>jumlah_transaksi</th><th>nilai_penjualan</th></tr>
      {t3}
    </table>

    <h3>Efektivitas promo</h3>
    <table>
      <tr><th>kode_promo</th><th>transaksi_pemakai</th><th>total_potongan</th></tr>
      {t4}
    </table>

    <h3>Penjualan per jam</h3>
    <table>
      <tr><th>jam</th><th>jumlah_transaksi</th><th>nilai_penjualan</th></tr>
      {t5}
    </table>
    """
    return render_page(konten)

if __name__ == "__main__":
    app.run(debug=True, port=5000)