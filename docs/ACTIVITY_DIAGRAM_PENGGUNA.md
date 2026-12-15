# Activity Diagram Pengguna - Aplikasi Web CekGarasi

Dokumen ini memetakan secara lengkap dan detail seluruh alur aktivitas pengguna (Pembeli / Pengunjung) pada aplikasi web **CekGarasi** (`https://cekgarasi2-q42dgkzfz-cek-garasi-team-s.vercel.app/`), mulai dari membuka halaman beranda, autentikasi, pencarian kategori berbasis **Dual-Model Machine Learning (K-Means & K-Medoids FasterPAM)**, penjelajahan katalog, analisis detail mobil, perbandingan harga pasar, pengelolaan mobil favorit, hingga penjadwalan *test drive*.

---

## Ringkasan Aktor & Jalur (Swimlane)

| Swimlane | Peran |
| :--- | :--- |
| **Pengguna (Pembeli / Tamu)** | Melakukan interaksi antarmuka: mencari mobil, mengatur filter, melihat detail, membandingkan unit, menyimpan favorit, dan menjadwalkan *test drive*. |
| **Sistem Frontend (React + Vite)** | Merender halaman, memvalidasi form, mengelola status login (JWT), tema terang/gelap, daftar banding (*Compare Tray*), serta mengirim permintaan API. |
| **Backend API, ML & Database (FastAPI)** | Memproses autentikasi, query 609 unit mobil, inferensi Dual-Model **K-Means & K-Medoids (FasterPAM)**, analisis kuartil harga BI, dan penyimpanan ke database. |

---

## 1. Activity Diagram Utama (End-to-End Alur Pengguna)

Diagram ini menggambarkan perjalanan menyeluruh pengguna sejak pertama kali mengakses website CekGarasi.

```mermaid
flowchart TD
    Start((Mulai)) --> A1["Buka Website CekGarasi (/)"]

    subgraph USER ["Pengguna (Tamu / Pembeli)"]
        A1 --> A2["Lihat Beranda: Hero, Statistik 609 Unit, 3 Kategori Pasar, & Unit Pilihan"]
        A2 --> D1{"Pilih Aktivitas Utama"}

        D1 -->|"Cari sesuai budget"| B1["Gunakan Widget 'Cari Kategori Mobil Sesuai Budget & Kriteria' atau /preferensi"]
        D1 -->|"Telusuri katalog"| B2["Buka Halaman Katalog (/cari)"]
        D1 -->|"Bandingkan & harga pasar"| B3["Buka Bandingkan & Panduan Harga (/bandingkan atau /segmen)"]
        D1 -->|"Akun & Favorit"| B4["Buka Masuk/Daftar (/masuk, /daftar) atau Favorit (/favorit)"]
        D1 -->|"Info showroom"| B5["Buka Tentang Kami (/about-us) atau Hubungi Kami (/contact-us)"]

        B1 --> B2
        B2 --> C1["Klik Kartu Mobil untuk Detail (/mobil/:id)"]
        B3 --> C1
        B4 -->|"Pilih mobil tersimpan"| C1

        C1 --> D2{"Tindakan pada Detail Mobil"}
        D2 -->|"Simpan Favorit"| E1["Tambah/Hapus ke Saved Vault"]
        D2 -->|"Bandingkan Unit"| E2["Tambah ke Compare Tray (maks. 4 unit)"]
        D2 -->|"Lihat Unit Acuan / Serupa"| C1
        D2 -->|"Jadwalkan Test Drive"| E3["Buka Form Booking (/booking?mobil_id=:id)"]

        E2 --> B3
        E3 --> E4["Terima Konfirmasi Kode Booking (/booking-sukses)"]
        E4 --> End((Selesai))
        B5 --> End
    end
```

---

## 2. Activity Diagram Autentikasi Pengguna (Daftar & Masuk)

Alur pembuatan akun pembeli baru (`/daftar`) dan masuk ke akun terdaftar (`/masuk`), termasuk navigasi alternatif menuju halaman login administrator (`/admin/login`).

```mermaid
flowchart TD
    Start((Mulai)) --> U1["Buka Halaman Masuk (/masuk)"]

    subgraph USER ["Pengguna"]
        U1 --> D1{"Sudah Punya Akun?"}
        D1 -->|"Belum (Daftar)"| U2["Klik 'Daftar Sebagai Pembeli' (/daftar)"]
        U2 --> U3["Isi Nama, Email, No. HP, Password, & Preferensi Awal"]
        U3 --> U4["Klik Tombol 'Daftar'"]

        D1 -->|"Sudah (Masuk)"| U5["Isi Email dan Password"]
        U5 --> U6["Klik Tombol 'Sign In'"]

        D1 -->|"Admin Dealer"| U7["Klik Tombol 'Login Sebagai Administrator'"]
    end

    subgraph FRONTEND ["Sistem Frontend"]
        U4 --> F1["Validasi Input Form Registrasi"]
        F1 -->|"Tidak valid"| F2["Tampilkan Pesan Kesalahan Validasi"]
        F2 --> U3
        F1 -->|"Valid"| F3["Kirim POST /api/auth/daftar"]

        U6 --> F4["Validasi Email & Password Tidak Kosong"]
        F4 -->|"Kosong"| F5["Tampilkan Pesan Kesalahan Form"]
        F5 --> U5
        F4 -->|"Valid"| F6["Kirim POST /api/auth/masuk"]

        U7 --> F7["Arahkan ke Halaman Admin Login (/admin/login)"]
    end

    subgraph BACKEND ["Backend API & Database"]
        F3 --> B1{"Email Sudah Terdaftar?"}
        B1 -->|"Ya (400)"| B2["Kembalikan Error: Email Sudah Digunakan"]
        B1 -->|"Tidak"| B3["Hash Password (bcrypt) & Simpan ke Tabel users"]
        B3 --> B4["Buat JWT Access Token & Kembalikan Data User"]

        F6 --> B5{"Email Ada & Password Cocok?"}
        B5 -->|"Tidak (401)"| B6["Kembalikan Error: Kredensial Salah / Belum Terdaftar"]
        B5 -->|"Ya"| B7["Perbarui terakhir_login_at & Buat JWT Token"]
    end

    B2 --> F2
    B6 --> F5
    B4 --> F8["Simpan Token & Profil di LocalStorage"]
    B7 --> F8
    F8 --> F9["Sinkronkan Daftar Favorit & Arahkan ke Beranda (/)"]
    F9 --> End((Selesai))
    F7 --> End
```

---

## 3. Activity Diagram Pencarian Kategori Berbasis Budget & Kriteria (Dual-Model ML)

Alur interaksi pada widget **Cari Kategori Mobil Sesuai Budget & Kriteria Anda** di Beranda (`/`) dan halaman Panduan Preferensi (`/preferensi`) yang mengutamakan variabel **Estimasi Harga**.

```mermaid
flowchart TD
    Start((Mulai)) --> U1["Buka Widget Pencarian Kategori di Beranda"]

    subgraph USER ["Pengguna"]
        U1 --> U2["Atur Slider Estimasi Harga (Prioritas Utama: Rp 70 Jt - Rp 550 Jt)"]
        U2 --> U3["Opsional: Atur Tahun Pembuatan, Jarak Tempuh, & Kelengkapan Fitur"]
        U3 --> D_Reset{"Klik Reset atau Lanjut?"}
        D_Reset -->|"Reset"| U4["Kembalikan ke Default (Rp 180 Jt, 2020, 40 rb km, 1 fitur)"]
        U4 --> U2
    end

    subgraph FRONTEND ["Sistem Frontend"]
        D_Reset -->|"Lanjut (Auto Debounce 150ms)"| F1["Kirim POST /api/uji-komparasi-skenario dengan prioritaskan_harga: true"]
        F1 --> F2["Tampilkan Indikator 'Mencocokkan stok...'"]
    end

    subgraph BACKEND ["Backend ML (K-Means & K-Medoids FasterPAM)"]
        F1 --> B1["Standarisasi 4 Fitur [tahun, km, harga, fitur] dengan StandardScaler"]
        B1 --> B2["Terapkan Weighted Euclidean Distance (Bobot Utama pada Estimasi Harga)"]
        B2 --> B3["Hitung Jarak ke 3 Centroid K-Means & 3 Medoid Nyata K-Medoids"]
        B3 --> B4["Tentukan Segmen Terdekat, Status Konsensus, & Unit Acuan Medoid"]
        B4 --> B5["Kembalikan Rekomendasi Kelas (Premium / Keluarga Muda / Ekonomis)"]
    end

    B5 --> F3["Render Kartu Rekomendasi Kategori, Acuan K-Medoids, & Badge Konsensus"]

    subgraph USER_ACT ["Aksi Lanjutan Pengguna"]
        F3 --> D_Apply{"Terapkan ke Katalog?"}
        D_Apply -->|"Ubah Kriteria"| U2
        D_Apply -->|"Klik 'Terapkan ke Filter' / 'Lihat Koleksi'"| U5["Navigasi ke /cari dengan Query Filter Segmen & Budget"]
    end

    U5 --> End((Selesai))
```

---

## 4. Activity Diagram Penjelajahan & Filter Katalog Mobil (`/cari`)

Alur pencarian mobil dari 609 unit terverifikasi dengan filter berlapis, pengurutan, paginasi, dan rekomendasi alternatif jika hasil kosong.

```mermaid
flowchart TD
    Start((Mulai)) --> U1["Buka Halaman Katalog (/cari)"]

    subgraph USER ["Pengguna"]
        U1 --> U2["Masukkan Kata Kunci (Merek/Model) atau Pilih Filter Sidebar"]
        U2 --> U3["Pilih Kombinasi Filter: Segmen, Merek, Tipe Bodi, Harga, Tahun, KM, Transmisi, Lokasi, Fitur"]
        U3 --> U4["Pilih Urutan: Default, Termurah, Termahal, Tahun Terbaru, KM Terendah"]
    end

    subgraph FRONTEND ["Sistem Frontend"]
        U4 --> F1["Perbarui URL SearchParams & Kirim GET /api/cari"]
        F1 --> F2["Tampilkan Skeleton Loading Kartu Mobil"]
    end

    subgraph BACKEND ["Backend API & Database"]
        F1 --> B1["Query Tabel cars (status = 'tayang') + Join car_models, brands, segments"]
        B1 --> B2["Terapkan Semua Filter & Sorting + Hitung Total Unit"]
        B2 --> D_Empty{"Jumlah Hasil > 0?"}
        D_Empty -->|"Ya"| B3["Ambil Slice Halaman (Pagination) & Kembalikan Daftar Mobil"]
        D_Empty -->|"Tidak (0 unit)"| B4["Hitung Diagnosis Filter & Ambil Unit Rekomendasi Terdekat"]
    end

    B3 --> F3["Tampilkan Grid Kartu Mobil + Info Jumlah Unit & Navigasi Halaman"]
    B4 --> F4["Tampilkan Pesan Kosong + Saran Relaksasi Filter & Mobil Alternatif"]

    subgraph USER_NEXT ["Interaksi Pada Daftar Hasil"]
        F3 --> D_Act{"Aksi Pengguna"}
        F4 -->|"Ubah / Reset Filter"| U2
        D_Act -->|"Pindah Halaman"| F1
        D_Act -->|"Klik Ikon Hati"| F5["Toggle Favorit (Cek Login)"]
        D_Act -->|"Klik Bandingkan"| F6["Tambah/Hapus ke Compare Tray"]
        D_Act -->|"Klik Kartu Mobil"| U5["Buka Halaman Detail Mobil (/mobil/:id)"]
    end

    F5 --> End((Selesai))
    F6 --> End
    U5 --> End
```

---

## 5. Activity Diagram Detail Mobil & Analisis BI Dual-Model (`/mobil/:id`)

Alur pengguna saat memeriksa satu unit mobil secara mendalam, termasuk validasi harga wajar kuartil dan validasi silang **K-Means vs K-Medoids (FasterPAM)**.

```mermaid
flowchart TD
    Start((Mulai)) --> U1["Buka Halaman Detail Mobil (/mobil/:id)"]

    subgraph FRONTEND ["Sistem Frontend"]
        U1 --> F1["Kirim Paralel: GET /api/mobil/:id & GET /api/bi/mobil/:id"]
        F1 --> F2["Catat Riwayat Lihat (jika login) & Muat Status Favorit/Banding"]
    end

    subgraph BACKEND ["Backend BI & Dual-Model ML"]
        F1 --> B1["Ambil Detail Unit, Galeri Foto, & 11 Checklist Fitur"]
        B1 --> B2["Hitung Posisi Harga terhadap Median & Kuartil (Q1, Q3) Segmen: Murah / Wajar / Mahal"]
        B2 --> B3["Hitung Jarak Centroid K-Means & Tingkat Kecocokan Segmen"]
        B3 --> B4["Hitung Jarak Medoid K-Medoids FasterPAM, Status Konsensus, & Ambil Unit Acuan Medoid"]
        B4 --> B5["Cari 4 Mobil Serupa Terdekat (Euclidean Z-Score di Segmen Sama)"]
    end

    B5 --> F3["Render Galeri Foto, Spesifikasi, 3 Kartu BI Insight, & 4 Mobil Serupa"]

    subgraph USER ["Interaksi Pengguna di Detail Mobil"]
        F3 --> D1{"Pilih Aksi"}
        D1 -->|"Ganti Foto Galeri"| U2["Tampilkan Sudut Foto Terpilih"]
        D1 -->|"Pindah Tab"| U3["Lihat Tab: Spesifikasi / 11 Fitur / Standar Inspeksi"]
        D1 -->|"Klik Unit Acuan Medoid"| U4["Buka Detail Mobil Medoid Segmen (#206 / #97 / #295)"]
        D1 -->|"Klik Simpan Favorit"| U5["Cek Login -> POST/DELETE /api/favorit"]
        D1 -->|"Klik Bandingkan"| U6["Tambahkan Unit ke Compare Tray"]
        D1 -->|"Klik Jadwalkan Test Drive"| U7["Navigasi ke /booking?mobil_id=:id"]
        D1 -->|"Klik Kembali"| U8["Kembali ke Halaman Asal (Katalog / BI / Inventori)"]
    end

    U2 --> End((Selesai))
    U3 --> End
    U4 --> End
    U5 --> End
    U6 --> End
    U7 --> End
    U8 --> End
```

---

## 6. Activity Diagram Bandingkan Mobil & Panduan Harga Pasaran (`/bandingkan` & `/segmen`)

Alur perbandingan berdampingan hingga 4 unit mobil sekaligus eksplorasi standar harga pasar per kelas kendaraan dan prototipe **Medoid K-Medoids**.

```mermaid
flowchart TD
    Start((Mulai)) --> U1["Buka Halaman Bandingkan & Harga Pasar (/bandingkan)"]

    subgraph FRONTEND ["Sistem Frontend"]
        U1 --> F1["Baca Daftar ID dari URL (?ids=...) atau Compare Tray"]
        F1 --> F2["Kirim Paralel: GET /api/segmen & GET /api/segmen/sebaran"]
        F1 --> D_HasIds{"Ada Mobil Dipilih (>= 1)?"}
        D_HasIds -->|"Ya"| F3["Ambil Detail Unit Pembanding (GET /api/bandingkan atau /api/mobil/:id)"]
        D_HasIds -->|"Tidak"| F4["Tampilkan Slot Kosong & Tombol 'Tambah Mobil' / Paket Cepat"]
    end

    subgraph BACKEND ["Backend API"]
        F2 --> B1["Kembalikan Profil 3 Segmen (Q1, Median, Q3, Top 3 Model, Unit Medoid) + 609 Titik Sebaran"]
        F3 --> B2["Hitung Sorotan Otomatis: Harga Termurah, KM Terendah, Tahun Termuda, Fitur Terlengkap"]
    end

    B1 --> F5["Render Tab Panduan Harga 3 Kelas, Kotak Unit Acuan Medoid, & Scatter Chart 609 Unit"]
    B2 --> F6["Render Ringkasan Pilihan Terbaik & Tabel Perbandingan Spesifikasi + 11 Fitur"]

    subgraph USER ["Interaksi Pengguna"]
        F5 --> D_Market{"Aksi pada Panduan Pasar"}
        D_Market -->|"Pilih Tab Kelas"| U2["Ganti Kelas (Premium / Keluarga Muda / Ekonomis)"]
        D_Market -->|"Klik '+ Bandingkan Acuan'"| U3["Tambahkan Mobil Medoid Kelas ke Meja Perbandingan"]
        D_Market -->|"Klik Titik Scatter / Model Terlaris"| U4["Tambahkan Mobil Terpilih ke Meja Perbandingan"]

        F6 --> D_Comp{"Aksi pada Meja Perbandingan"}
        D_Comp -->|"Toggle 'Hanya yang berbeda'"| U5["Saring Baris Tabel agar Hanya Menampilkan Perbedaan"]
        D_Comp -->|"Salin Tautan"| U6["Salin URL Perbandingan (?ids=...) ke Clipboard"]
        D_Comp -->|"Hapus Unit / Kosongkan"| U7["Perbarui Compare Tray & URL"]
        D_Comp -->|"Klik 'Lihat Detail Unit'"| U8["Buka Halaman Detail Mobil (/mobil/:id)"]
    end

    U3 --> D_Max{"Jumlah Unit < 4?"}
    U4 --> D_Max
    D_Max -->|"Ya"| F3
    D_Max -->|"Tidak (Maks. 4)"| F7["Tampilkan Notifikasi Toast: Maksimal 4 Mobil"]

    U5 --> End((Selesai))
    U6 --> End
    U7 --> End
    U8 --> End
    F7 --> End
```

---

## 7. Activity Diagram Manajemen Mobil Favorit / Saved Vault (`/favorit`)

Alur pengelolaan daftar mobil simpanan pribadi yang terproteksi autentikasi JWT, termasuk catatan pribadi dan rekomendasi alternatif lebih hemat.

```mermaid
flowchart TD
    Start((Mulai)) --> U1["Klik Ikon Favorit di Navbar (/favorit) atau Tombol Hati pada Mobil"]

    subgraph FRONTEND ["Sistem Frontend"]
        U1 --> D_Auth{"Pengguna Sudah Login (Ada JWT)?"}
        D_Auth -->|"Belum"| F1["Tampilkan Modal LoginPrompt / Arahkan ke /masuk"]
        D_Auth -->|"Sudah"| F2["Kirim GET /api/favorit, GET /api/favorit/ringkasan, & GET /api/favorit/rekomendasi"]
    end

    subgraph BACKEND ["Backend API & Database"]
        F2 --> B1["Verifikasi JWT Token & Ambil Favorit Milik user_id Terkait"]
        B1 --> B2["Hitung Ringkasan Anggaran, Dominasi Segmen, & Alternatif Lebih Hemat"]
        B2 --> B3["Kembalikan Daftar Mobil Favorit Beserta Catatan Pribadi"]
    end

    B3 --> F3["Tampilkan Halaman Saved Vault (Ringkasan, Daftar Unit, & Rekomendasi)"]

    subgraph USER ["Interaksi Pengguna di Saved Vault"]
        F3 --> D_Act{"Pilih Tindakan"}
        D_Act -->|"Urutkan Daftar"| U2["Kirim GET /api/favorit?urut=... (Terbaru / Termurah / Termahal)"]
        D_Act -->|"Tambah / Edit Catatan"| U3["Isi Catatan Pribadi -> Kirim PUT /api/favorit/:car_id/catatan"]
        D_Act -->|"Hapus Favorit"| U4["Klik Hapus -> Kirim DELETE /api/favorit/:car_id"]
        D_Act -->|"Bandingkan Pilihan"| U5["Kirim Unit Terpilih ke /bandingkan?ids=..."]
        D_Act -->|"Lihat Detail / Booking"| U6["Navigasi ke /mobil/:id atau /booking?mobil_id=:id"]
    end

    F1 --> End((Selesai))
    U2 --> F3
    U3 --> F3
    U4 --> F3
    U5 --> End
    U6 --> End
```

---

## 8. Activity Diagram Penjadwalan Test Drive (`/booking` -> `/booking-sukses`)

Alur pengajuan jadwal inspeksi dan uji jalan langsung di cabang showroom CekGarasi.

```mermaid
flowchart TD
    Start((Mulai)) --> U1["Klik 'Jadwalkan Test Drive Gratis' dari Detail Mobil"]

    subgraph FRONTEND ["Sistem Frontend"]
        U1 --> F1["Buka /booking?mobil_id=:id & Kirim GET /api/mobil/:id"]
        F1 --> F2["Isi Otomatis Nama & No. HP (jika sudah login) + Tampilkan Ringkasan Mobil"]
    end

    subgraph USER ["Pengguna"]
        F2 --> U2["Lengkapi Form: Nama Pemesan, No. Telepon, Cabang Showroom, Tanggal, Jam, & Catatan"]
        U2 --> U3["Klik Tombol 'Konfirmasi Jadwal Test Drive'"]
    end

    subgraph FRONTEND_VAL ["Validasi & Kirim"]
        U3 --> F3{"Semua Field Wajib Terisi?"}
        F3 -->|"Belum"| F4["Tampilkan Peringatan Form Belum Lengkap"]
        F4 --> U2
        F3 -->|"Sudah"| F5["Kirim POST /api/test-drive"]
    end

    subgraph BACKEND ["Backend API & Database"]
        F5 --> B1["Validasi Mobil Tersedia & Format Jadwal"]
        B1 -->|"Gagal (400/404)"| B2["Kembalikan Pesan Error"]
        B1 -->|"Sukses"| B3["Buat Kode Booking Unik (misal TD-...) & Simpan ke Tabel test_drives (status: menunggu)"]
        B3 --> B4["Kembalikan Detail Reservasi & Kode Booking"]
    end

    B2 --> F4
    B4 --> F6["Navigasi ke Halaman Sukses (/booking-sukses) Membawa State Reservasi"]
    F6 --> U4["Pengguna Melihat Kode Booking, Ringkasan Jadwal, & Lokasi Showroom"]
    U4 --> End((Selesai))
```

---

## Tabel Referensi Pemetaan Rute & Endpoint Pengguna

| Fitur / Aktivitas | Rute Frontend | Endpoint Backend Utama |
| :--- | :--- | :--- |
| Beranda & Statistik Pasar | `/` | `GET /api/segmen/ringkasan`, `GET /api/rekomendasi/beranda` |
| Registrasi & Login Pembeli | `/daftar`, `/masuk` | `POST /api/auth/daftar`, `POST /api/auth/masuk` |
| Pencarian Kategori Budget (Prioritas Harga) | `/` (Widget), `/preferensi` | `POST /api/uji-komparasi-skenario` (`prioritaskan_harga: true`) |
| Katalog & Filter 609 Unit | `/cari` | `GET /api/cari`, `GET /api/cari/hitung`, `GET /api/filter/opsi` |
| Detail Mobil & Insight BI Dual-Model | `/mobil/:id` | `GET /api/mobil/:id`, `GET /api/bi/mobil/:id`, `GET /api/mobil/:id/serupa` |
| Bandingkan & Panduan Harga Pasar | `/bandingkan`, `/segmen` | `GET /api/bandingkan`, `GET /api/segmen`, `GET /api/segmen/sebaran` |
| Mobil Favorit (Saved Vault) | `/favorit` | `GET/POST/DELETE /api/favorit`, `PUT /api/favorit/:id/catatan` |
| Penjadwalan Test Drive | `/booking`, `/booking-sukses` | `POST /api/test-drive`, `GET /api/mobil/:id` |
| Informasi Showroom & Kontak | `/about-us`, `/contact-us` | `GET /api/segmen` |

