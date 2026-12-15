# Riwayat debugging photobooth

Entri terbaru di atas. Catatan ini menjelaskan perubahan kode, bukan log transaksi.
Periksa `git status --short` dan `git diff` untuk mengetahui keadaan workspace terkini.

## 2026-12-15 — Pemeriksaan sebelum push ke GitHub

- Basis awal `3376014c` pada `main`. Perubahan Trigger by Hand yang sudah ada di workspace dipisahkan dari perbaikan pembayaran dan editor. Deteksi tangan memakai MediaPipe dari CDN dan model eksternal saat diaktifkan. Perilaku kamera fisik belum diuji.
- Pengujian ulang empat berkas pytest di bawah menghasilkan 18 tes lulus dalam 58,75 detik. Setelah itu 15 escape sequence di `routers/static.py` diperbaiki untuk menghilangkan tiga SyntaxWarning. Struktur AST Python sebelum dan sesudah identik.
- Node memeriksa sintaks dua berkas JS, skrip inline empat halaman dan tiga skrip hasil render Python. Ruff lulus untuk modul pembayaran, sesi, voucher, processing, dan tes baru. Pemeriksaan ini tidak mencakup seluruh suite.
- Status lokal di entri lama berlaku pada waktu pemeriksaan masing-masing. Lihat `git log` untuk riwayat commit. Push kode tidak memperbarui instalasi booth secara otomatis.

## 2026-12-15 — Layout Editor untuk PC

Perubahan di `src/web/layout-editor/index.html`. Fokus pada PC sesuai arahan pengguna.

- Lebar tombol Simpan mengikuti aturan tombol login sehingga menghabiskan lebih dari separuh header 1280×720. Kini lebarnya 104 px dan header tetap satu baris. Ctrl+S menyimpan lewat fungsi yang sama.
- Panel kanan dibagi menjadi Layout, Slot, Frame, dan Printer. Pemilihan slot membuka propertinya. Zoom, ukuran asli dan Fit hanya mengubah tampilan. Petunjuk dipindahkan ke luar area cetak.
- Perbaikan meliputi hitungan foto setelah edit (QR tidak dihitung), warna latar saat berganti layout, titik resize terpotong, serta riwayat Undo/Redo yang sebelumnya kehilangan hasil terakhir. Selama drag, hanya posisi dan ukuran elemen aktif yang diperbarui.
- Playwright dengan HTML dan JS asli, konfigurasi contoh serta API simulasi. Tidak ditemukan overflow horizontal di header, sidebar, panel, toolbar zoom atau viewport saat Fit pada 1024×576, 1093×614, 1280×720, 1366×768, 1536×864 dan 1920×1080. Uji 10 slot dan 20 langkah resize menghasilkan 0 panggilan renderSlots selama gerakan dan 1 ketika dilepas. Undo/Redo memulihkan lebar. Ctrl+S mengirim satu PATCH simulasi berisi 10 slot. Pergantian layout memulihkan warna dan penambahan QR tidak menambah hitungan foto.
- Belum menguji penyimpanan ke server aktif, cetak fisik, atau konfigurasi booth produksi. Perubahan lokal, tanpa deploy. Periksa lagi dengan koleksi frame asli saat pengujian lapangan.

## 2026-12-15 — Tampilan layar kecil dan tombol cetak ulang

- Pada lebar 320 px, galeri sebelumnya melebar ke 358 px karena filter konsen, dan General Settings ke 333 px karena header serta pilihan pose. Perbaikan di `src/web/gallery/index.html` dan `src/web/general-settings/index.html` membungkus kontrol, menata pilihan pose secara vertikal dan membatasi ukuran dialog.
- `src/web/gate/index.html` kini mengizinkan scroll vertikal, menyesuaikan lebar QR serta input voucher, dan menggulir ke QR setelah kode dibuat. Dialog cetak di `src/photobooth/routers/static.py` bisa digulir pada layar pendek.
- Handler klik global sebelumnya menangkap teks “Coba cetak lagi” sebagai permintaan cetak baru. Handler kini mengabaikan klik di dalam dialog pembayaran.
- Playwright memeriksa HTML lokal dengan skrip halaman dinonaktifkan dan kondisi QR, login serta pembayaran ditampilkan secara simulasi. Lebar konten tidak melebihi lebar halaman atau dialog pada 320×568, 360×640, 390×844, 667×320, 768×1024, 1024×600 dan 1366×768.
- Uji terpisah pada 568×320 memakai skrip cetak hasil render dan `paid-print.js` asli dengan API simulasi. Setelah kegagalan dan klik coba lagi, hanya satu QR dibuat, dengan dua pengiriman untuk pembayaran yang sama (attempt 0 dan 1). Belum diuji pada booth fisik atau dengan API produksi. Periksa kembali keyboard virtual dan isi dinamis aktual saat uji perangkat.

## 2026-12-15 — Voucher dan cetak berbayar

Basis Git `3376014c`. Perubahan masih lokal saat dicatat. Belum ada deploy atau restart booth.

| Gejala | Penyebab dan perbaikan | Lokasi |
| --- | --- | --- |
| Kuota voucher habis saat QR dibatalkan | Pemotongan dipindahkan dari pembuatan QR ke konfirmasi pertama lewat webhook atau polling. Pembaruan database bersyarat menjaga batas kuota. | `routers/payment.py`, `services/session_service.py`, `services/voucher_service.py` |
| Jumlah salinan galeri salah | Galeri memakai aksi 0. Kedua tampilan kini memakai server untuk menjalankan aksi 1 dengan parameter `copies` dari transaksi. Konfigurasi aksi dan keberadaan foto diperiksa sebelum membuat QR. | `routers/payment.py`, `routers/static.py`, `src/web/gallery/index.html` |
| Status hilang setelah dibaca | GET `/payment/print/status/{payment_id}` tidak lagi menghapus pembayaran. POST `/payment/print/submit/{payment_id}?attempt=0` mengambil hak eksekusi di bawah lock, lalu menjalankan perintah di luar lock. | `routers/payment.py` |
| Gagal cetak tidak terlihat | Kedua tampilan menggunakan `src/web/frontend/paid-print.js`. Jika respons hilang, cek status lagi. Jika gagal, tampilkan ID dan tombol untuk mencoba lagi dengan nomor percobaan berikutnya. | `routers/static.py`, `src/web/gallery/index.html`, `src/web/frontend/paid-print.js` |

Path Python relatif terhadap `src/photobooth/`. Status cetak berubah dari `ready` ke `printing`, lalu `submitted` atau `failed`. Jangan menyamakan `submitted` dengan bukti keluarnya kertas. Cek hasil fisik sebelum mengulangi perintah yang gagal atau timeout.

### Verifikasi

- Hasil akhir **18 tes lulus dalam 59,45 detik** pada Python 3.14.3, Windows, database sementara dan kamera virtual. Ini mencakup empat berkas di perintah berikut, belum seluruh suite.
- Dua pengujian gabungan awal memunculkan `RuntimeError: Service already stopped` setelah 18 tes lulus. Perbaikan di `src/tests/tests/router/api/test_share.py` menyerahkan penghentian layanan kepada fixture sesi di `conftest.py`. Pengujian ulang selesai dengan exit code 0.
- Ruff lulus untuk modul pembayaran, sesi, voucher, dan tes terkait. Masih ada 112 temuan di seluruh backend, termasuk peringatan escape pada JavaScript yang disisipkan di `static.py`.
- Tes baru di `src/tests/tests/router/test_payment.py` dan `src/tests/tests/services/test_session_service.py` menggunakan Xendit dan printer simulasi. Cakupan meliputi webhook ganda, polling, voucher, sesi berakhir, cetak sebelum bayar, printer gagal, pengulangan, dan 32 permintaan paralel.
- Tes awal polling voucher gagal karena log debug membaca badan respons simulasi. Log sekarang hanya membaca kode HTTP.
- Node memeriksa sintaks galeri, skrip cetak hasil render Python, dan JS bersama. Simulasi respons hilang lalu gagal dan dicoba ulang lulus untuk tiga lembar. Belum ada uji browser atau perangkat nyata.
- Jalankan tes dari folder sementara agar fixture aplikasi tidak menggunakan database, konfigurasi, atau media booth. Contoh PowerShell dari root repo dengan virtual environment yang tersedia saat ini.

```powershell
$root = (Get-Location).Path
$work = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
$oldPath = $env:PYTHONPATH
Push-Location $work.FullName
try {
    $env:PYTHONPATH = "$root\src"
    $tests = "$root\src\tests\tests"
    & "$root\.venv\Scripts\python.exe" -m pytest -p no:cacheprovider -o log_cli=false -q --tb=short "$tests\services\test_session_service.py" "$tests\router\test_payment.py" "$tests\router\test_static.py" "$tests\router\api\test_share.py"
} finally {
    Pop-Location
    $env:PYTHONPATH = $oldPath
}
```

### Batasan dan tindak lanjut

1. Sesi dan status cetak tersimpan di RAM satu proses. Restart menghilangkan data. Penutupan dialog menghentikan polling. Belum ada pemulihan otomatis setelah reload, penyimpanan SQLite untuk status tersebut, atau pembersihan berkala.
2. Beberapa QR diskon bisa dibuat sebelum kuota terakhir terpakai. Sistem menghormati pembayaran yang sudah berhasil dan memberi peringatan bila kuota tidak tersedia saat konfirmasi. Pertimbangkan reservasi kuota yang dilepas saat QR kedaluwarsa.
3. Verifikasi di booth dengan printer sebenarnya dan mode uji pembayaran. Cek jumlah salinan, printer offline, putus koneksi dan pengulangan. Jangan gunakan transaksi produksi untuk tes otomatis.
4. Perubahan lokal sebelumnya ada di `routers/static.py`, `services/config/groups/common.py`, `src/web/general-settings/index.html`, dan `src/web/frontend/hand-trigger.js`. Perubahan cetak hanya menyentuh bagian skrip pembayaran di `static.py`. Jangan menimpa pekerjaan lain.

## 2026-12-15 — Sesi Xendit dan optimasi awal

- `services/session_service.py` menggunakan lock per proses. Pembayaran yang sama mengembalikan token aktif dan sisa waktu, tanpa membuat sesi atau membersihkan media berulang. Perpanjangan diterapkan sekali.
- `routers/payment.py` menangani webhook perpanjangan QRIS, mengembalikan HTTP 410 untuk sesi yang telah berakhir, dan menghilangkan kueri pembayaran ganda saat unduhan ditolak.
- `services/processing.py` memperbaiki anotasi Mediaitem, impor, dan perilaku zip eksplisit.
- Delapan tes awal lulus. Temuan Ruff backend saat itu turun dari 128 menjadi 114. Angka ini merupakan hasil tahap awal, bukan hasil pemeriksaan seluruh proyek setelah perubahan berikutnya.
