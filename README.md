# youtube-autopost# YouTube Auto-Post (Google Drive + GitHub Actions)

Sistem automasi untuk memuat naik video dari Google Drive ke saluran YouTube secara berjadual menggunakan GitHub Actions, YouTube Data API v3, dan fail metadata `.txt`.

## Aliran Kerja Ringkas

1. Muat naik pasangan fail video dan `.txt` ke dalam folder `YouTube_Queue` di Google Drive.
2. GitHub Actions berjalan setiap hari sekitar jam 8:00 malam MYT (12:00 UTC).
3. Skrip `main.py` memilih **1 pasangan video + `.txt`** mengikut giliran nombor terkecil di depan nama fail.
4. Video dimuat naik ke YouTube menggunakan metadata daripada fail `.txt`.
5. Selepas berjaya, kedua-dua fail video dan `.txt` dipindahkan ke folder `Uploaded`.

## Struktur Fail Repositori

```text
youtube-autopost/
├── .github/
│   └── workflows/
│       └── autopost.yml    # Jadual cron & arahan GitHub Actions
├── main.py                 # Skrip utama muat naik YouTube ikut giliran nombor
├── get_token.py            # Skrip guna di PC untuk jana OAuth Refresh Token
├── requirements.txt        # Senarai library Python
├── .gitignore              # Sekat fail sensitif daripada ter-push
└── README.md               # Dokumentasi projek
```

## Peraturan Nama Fail & Giliran Nombor

Setiap video wajib mempunyai pasangan fail `.txt` dengan **nama asas yang sama** di dalam folder `YouTube_Queue`.

Contoh susunan giliran:
* `001_fakta_laut.mp4` + `001_fakta_laut.txt` (naik pertama)
* `002_rahsia_hutan.mp4` + `002_rahsia_hutan.txt` (naik kedua)
* `10_tips_jimat.mp4` + `10_tips_jimat.txt` (naik selepas nombor 9, bukan selepas nombor 1)
* `video_tanpa_nombor.mp4` + `video_tanpa_nombor.txt` (diletakkan selepas semua fail bernombor, disusun ikut abjad)

Nota:
* Sistem menyokong format nombor seperti `001_tajuk.mp4`, `01-tajuk.mp4`, `1 tajuk.mp4`, atau `10.tajuk.mp4`.
* Jika video terawal belum mempunyai padanan `.txt`, skrip akan melangkau video tersebut sementara waktu dan memproses video bernombor seterusnya yang sudah lengkap.

## Format Fail Metadata `.txt`

Simpan fail `.txt` dalam pengekodan **UTF-8** (elakkan guna Google Docs, muat naik fail `.txt` biasa). Semua baris kunci bermula rapat di tepi kiri:

```text
TITLE: 5 Fakta Menarik Tentang Laut Dalam yang Ramai Tak Tahu
TAGS: fakta menarik, laut dalam, ai faceless, youtube shorts
CATEGORY: 27
PRIVACY: private
MADE_FOR_KIDS: false
SYNTHETIC_MEDIA: true
DESCRIPTION:
Ini perenggan pertama deskripsi video anda.

Anda boleh letak banyak baris, pautan, kredit, atau CTA di sini.
#Shorts #FaktaMenarik #LautDalam
```

Penerangan setiap medan:

| Medan | Wajib | Nilai Lalai | Catatan |
| :--- | :--- | :--- | :--- |
| `TITLE` | Ya | Tiada | Dipotong kepada maksimum 100 aksara mengikut had YouTube. |
| `DESCRIPTION` | Tidak | Kosong | Menyokong banyak baris (biasanya had YouTube sehingga 5,000 aksara). |
| `TAGS` | Tidak | Kosong | Asingkan dengan koma atau baris baharu. Simbol `#` dibuang automatik, pendua diabaikan, dan jumlah dipotong sekitar 480 aksara. |
| `CATEGORY` | Tidak | `22` | `22` = People & Blogs, `24` = Entertainment, `27` = Education. |
| `PRIVACY` | Tidak | `private` | Pilihan sah: `private`, `unlisted`, atau `public`. Disyorkan uji guna `private` dahulu. |
| `MADE_FOR_KIDS` | Tidak | `false` | Pilihan: `true` atau `false`. |
| `SYNTHETIC_MEDIA` | Tidak | Tidak dihantar | Pilihan `true` atau `false` untuk penandaan kandungan diubah suai/AI. Semak hasil label di YouTube Studio pada ujian pertama. |

## Tetapan GitHub Secrets

Pergi ke **Settings > Secrets and variables > Actions** dan pastikan 5 kunci ini tersedia (tiada ruang kosong di awal atau hujung nilai):

| Nama Secret | Sumber Nilai |
| :--- | :--- |
| `YT_CLIENT_ID` | Daripada `client_secret.json` / output `get_token.py` |
| `YT_CLIENT_SECRET` | Daripada `client_secret.json` / output `get_token.py` |
| `YT_REFRESH_TOKEN` | Daripada output `get_token.py` |
| `GDRIVE_QUEUE_FOLDER_ID` | ID di hujung URL folder `YouTube_Queue` |
| `GDRIVE_UPLOADED_FOLDER_ID` | ID di hujung URL folder `Uploaded` |

Nota: Memandangkan metadata dibaca daripada `.txt`, `GEMINI_API_KEY` tidak lagi diperlukan. Jika masih ada dalam *Secrets*, membiarkannya tidak menjejaskan larian skrip.

## Jadual & Kuota

* **Jadual semasa:** Sekali sehari (`cron: '0 12 * * *'`, sekitar jam 8:00 malam waktu Malaysia). Masa mula sebenar di GitHub Actions kadangkala boleh lewat beberapa minit ketika pelayan sibuk.
* **Tambah kekerapan:** Tambah baris `cron` lain di bawah `schedule:` dalam `.github/workflows/autopost.yml` (contohnya `'0 4 * * *'` untuk sekitar 12:00 tengah hari MYT).
* **Ujian manual:** Pergi ke tab **Actions > YouTube Auto-Post > Run workflow**.
* **Anggaran kuota percuma YouTube Data API v3:** Sekitar 10,000 unit sehari (~1,600 unit bagi satu muat naik), jadi biasanya selamat sehingga sekitar 6 video sehari.

## Penyelenggaraan Penting

1. **Refresh Token tamat tempoh (mod Testing):** Bagi akaun Gmail biasa yang aplikasi OAuth kekal dalam status **Testing** di Google Cloud Console, `YT_REFRESH_TOKEN` biasanya luput selepas 7 hari. Bila muncul ralat `RefreshError`, jalankan semula `python get_token.py` di PC (pastikan emel disenaraikan di bawah **Test users**) dan kemas kini `YT_REFRESH_TOKEN` dalam GitHub Secrets.
2. **Storan Google Drive:** Video yang telah dimuat naik dipindahkan ke folder `Uploaded`. Padam video lama dari folder tersebut secara berkala supaya storan percuma 15GB tidak cepat penuh.

## Penyelesaian Masalah Biasa

* **Status `Queued` terlalu lama atau ralat pengebilan (`billing`):** Semak **Settings > Billing and licensing** pada akaun GitHub, pastikan tiada langganan tertunggak atau had perbelanjaan yang menyekat Actions.
* **Gagal dibaca sebagai YAML atau `Queued` tanpa henti:** Semak jarak (*indentation*) dalam `.github/workflows/autopost.yml`, khususnya `runs-on: ubuntu-latest`, `- cron:`, dan `- name:`.
* **Log memaparkan `Langkau ... fail .txt belum dijumpai`:** Pastikan nama asas video dan `.txt` sepadan (huruf besar atau kecil tidak memberi kesan) dan fail tersebut ialah `.txt` biasa, bukan Google Docs.
* **`KeyError` semasa skrip berjalan:** Semak semula ejaan tepat kelima-lima nama kunci dalam GitHub Secrets.
* **Ralat `403` atau `404` daripada Google API:** Pastikan **YouTube Data API v3** dan **Google Drive API** diaktifkan dalam Google Cloud Console serta ID folder Google Drive tepat.
