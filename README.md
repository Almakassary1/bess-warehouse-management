# Bess WMS — Warehouse Management System

Aplikasi manajemen stok gudang berbasis web dengan akses bertingkat (role-based access control), dibangun untuk membantu tim gudang mencatat pergerakan barang secara akurat sekaligus memberi tim management visibilitas penuh tanpa risiko data diubah sembarangan.

Dibangun dengan **Python (Flask)** dan **SQLite**, dengan antarmuka modern-minimalis menggunakan **Tailwind CSS**.

## Mengapa Dibuat

Di banyak gudang skala kecil-menengah, pencatatan stok masih manual (spreadsheet atau buku) sehingga rawan human error dan sulit dilacak siapa yang mengubah apa. Bess WMS mencoba menyelesaikan masalah ini dengan:

- Satu sumber data stok yang selalu akurat (stok otomatis ter-update setiap ada transaksi).
- Pemisahan wewenang yang jelas: yang boleh mencatat transaksi vs. yang hanya perlu memantau.
- Jejak audit — setiap perubahan stok tercatat lengkap dengan siapa, kapan, dan berapa jumlahnya, dan bisa dikoreksi jika ada salah input.

## Fitur

**Admin** — mengelola operasional harian gudang:
- Dashboard stok real-time (total jenis barang, total stok, barang yang perlu direstock, aktivitas hari ini)
- Grafik pergerakan barang 7 hari terakhir, distribusi stok per kategori, dan ranking barang paling aktif bergerak
- Input **Barang Masuk** dan **Barang Keluar**, dengan validasi otomatis agar stok tidak pernah minus
- Tambah barang baru ke katalog
- **Riwayat & Koreksi** — edit atau hapus catatan transaksi yang salah input; stok otomatis dihitung ulang
- Export riwayat transaksi ke CSV

**Management** — memantau tanpa bisa mengubah data:
- Dashboard yang sama seperti Admin
- **Tracking Log** — riwayat lengkap seluruh pergerakan barang, dengan filter berdasarkan barang, tipe transaksi, dan rentang tanggal
- Export log ke CSV
- Tidak memiliki akses ke form input — read-only, dan ini diberlakukan di sisi server (bukan sekadar disembunyikan di tampilan), jadi tidak bisa dilewati lewat URL langsung

## Tech Stack

- **Backend:** Python, Flask
- **Database:** SQLite
- **Frontend:** Tailwind CSS, Chart.js, Lucide Icons
- **Auth:** Session-based, password di-hash dengan `werkzeug.security`

## Instalasi & Menjalankan

Butuh Python 3.9 atau lebih baru.

```bash
git clone https://github.com/Almakassary1/bess-warehouse-management.git
cd bess-warehouse-management
pip install -r requirements.txt
python app.py
```

Buka **http://127.0.0.1:5000** di browser. Database SQLite akan otomatis dibuat dan diisi data contoh saat pertama kali dijalankan.

### Akun Demo

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin123` |
| Management | `management` | `management123` |

## Struktur Project

```
warehouse-app/
├── app.py               # Routing, business logic, dan database layer
├── requirements.txt
├── templates/
│   ├── base.html          # Layout utama: sidebar responsif + navigasi berbasis role
│   ├── login.html
│   ├── dashboard.html     # Statistik, grafik tren, distribusi kategori
│   ├── items.html         # Katalog barang + tambah barang baru
│   ├── stock_form.html    # Form barang masuk/keluar
│   ├── tracking.html      # Log tracking untuk Management + export CSV
│   ├── history.html       # Riwayat & koreksi untuk Admin + export CSV
│   ├── edit_movement.html # Form koreksi transaksi
│   └── error.html
└── static/css/style.css
```

## Deploy ke Production

Aplikasi ini siap dijalankan dengan WSGI server (`gunicorn app:app`) dan bisa di-deploy ke platform seperti Render, Railway, atau PythonAnywhere. Sebelum deploy ke publik:

- Set environment variable `WMS_SECRET_KEY` dengan nilai rahasia (bukan default di kode).
- Gunakan `gunicorn app:app` sebagai start command, bukan `python app.py`.

## Catatan Teknis

- Role-based access control diterapkan lewat decorator di level route (`@role_required`), bukan hanya menyembunyikan menu di UI.
- Setiap perubahan pada catatan transaksi (edit/hapus) menghitung ulang stok barang secara konsisten, termasuk saat barang atau tipe transaksi ikut diubah.
- Data disimpan di SQLite — cocok untuk skala kecil-menengah; untuk kebutuhan multi-instance/production skala besar bisa dimigrasikan ke PostgreSQL.

## Kemungkinan Pengembangan Selanjutnya

- Manajemen akun pengguna dari UI (saat ini akun masih perlu ditambahkan langsung lewat database)
- Notifikasi otomatis (email/WhatsApp) saat stok barang mencapai ambang minimum
- Dukungan multi-gudang/multi-lokasi
- Automated testing (pytest) untuk regresi