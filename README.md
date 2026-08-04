# Bess WMS — Warehouse Management System

Aplikasi web sederhana untuk manajemen stok gudang. Dibangun dengan **Python (Flask)** + **SQLite**, UI modern minimalis dengan **Tailwind CSS**.

## Fitur

**Role: Admin**
- Dashboard stok barang (total jenis barang, total stok, barang menipis, pergerakan hari ini, grafik 7 hari terakhir)
- Form input **Barang Masuk**
- Form input **Barang Keluar** (otomatis validasi agar stok tidak minus)
- Tambah barang baru

**Role: Management**
- Dashboard yang sama seperti Admin
- **Tracking Log** — tabel riwayat semua pergerakan barang masuk/keluar (hanya view, dengan filter tanggal/tipe/barang)
- Tidak bisa mengakses form input (read-only)

Role-based access control diterapkan di server (bukan cuma disembunyikan di UI) — kalau admin coba akses `/tracking` atau management coba akses `/stock/in`, akan mendapat 403.

## Cara Menjalankan

Butuh Python 3.9+.

```bash
cd warehouse-app
pip install -r requirements.txt
python app.py
```

Buka browser ke **http://127.0.0.1:5000**

Database SQLite (`warehouse.db`) otomatis dibuat + diisi data contoh saat pertama kali dijalankan.

## Akun Demo

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin123` |
| Management | `management` | `management123` |

## Struktur Project

```
warehouse-app/
├── app.py              # Semua route, logic, dan DB helper
├── requirements.txt
├── templates/
│   ├── base.html        # Layout sidebar + navigasi role-based
│   ├── login.html
│   ├── dashboard.html   # Stat cards + chart (Chart.js)
│   ├── items.html       # Daftar stok barang + tambah barang (admin)
│   ├── stock_form.html  # Form barang masuk/keluar (dipakai untuk keduanya)
│   ├── tracking.html    # Log tracking (management only)
│   └── error.html
└── static/css/style.css
```

## Tips Rekam Video Demo

1. Login sebagai **admin** → tunjukkan dashboard, lalu input barang masuk & keluar.
2. Coba akses `/tracking` sebagai admin → tunjukkan halaman 403 (bukti role terpisah di backend, bukan cuma UI).
3. Logout, login sebagai **management** → tunjukkan dashboard yang sama, lalu buka Tracking Log dan pakai filter.
4. Coba akses `/stock/in` sebagai management → tunjukkan 403 juga.

## Catatan Teknis

- Auth pakai session cookie Flask (server-side), password di-hash dengan `werkzeug.security`.
- Data disimpan di SQLite, tidak butuh setup database eksternal.
- Untuk deploy production, ganti `app.secret_key` dengan environment variable rahasia dan jalankan lewat WSGI server (gunicorn/waitress), bukan `python app.py`.
