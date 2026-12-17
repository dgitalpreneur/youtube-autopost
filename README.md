# YouTube Auto-Post (Google Drive + GitHub Actions)

Sistem automasi untuk memuat naik video dari Google Drive ke saluran YouTube secara berjadual menggunakan GitHub Actions, YouTube Data API v3, dan fail metadata `.txt`.

Seni bina terkini menggunakan **dua refresh token berasingan** (Google Drive dan YouTube) supaya kekal berfungsi walaupun satu akaun Gmail mempunyai lebih daripada satu channel YouTube atau menggunakan *Brand Account*.

## Aliran Kerja Ringkas

1. Muat naik pasangan fail video dan `.txt` terus ke dalam folder `YouTube_Queue` di Google Drive (bukan dalam subfolder).
2. GitHub Actions berjalan setiap hari sekitar jam 8:00 malam MYT (12:00 UTC).
3. Skrip `main.py` log masuk ke Google Drive menggunakan `GDRIVE_REFRESH_TOKEN` dan ke YouTube menggunakan `YT_REFRESH_TOKEN`.
4. Skrip memilih **1 pasangan video + `.txt`** mengikut giliran nombor terkecil di depan nama fail.
5. Video dimuat naik ke channel YouTube sasaran menggunakan metadata daripada fail `.txt`.
6. Selepas berjaya, kedua-dua fail video dan `.txt` dipindahkan ke folder `Uploaded`.

## Struktur Fail Repositori

```text
youtube-autopost/
├── .github/
│   └── workflows/
│       └── autopost.yml    # Jadual cron & arahan GitHub Actions
├── main.py                 # Skrip utama (2 token berasingan, giliran nombor, metadata .txt)
├── get_token.py            # Skrip di PC untuk jana token Drive & YouTube secara berasingan
├── requirements.txt        # Senarai library Python
├── .gitignore              # Sekat fail sensitif daripada ter-push
└── README.md               # Dokumentasi projek
```

## Persediaan Awal Google Cloud & Penjanaan Token (`get_token.py`)

### 1. Tetapan Google Cloud Console
* Aktifkan **YouTube Data API v3** dan **Google Drive API**.
* Pada bahagian **OAuth consent screen / Audience**, kekalkan status dalam mod **Testing** untuk kegunaan peribadi dan tambah alamat Gmail anda di bawah **Test users**.
* Cipta **OAuth client ID** jenis **Desktop app**, muat turun fail JSON, dan namakan semula sebagai `client_secret.json` (jangan muat naik fail ini ke GitHub).

### 2. Jana 2 Refresh Token Berasingan di PC
Pastikan `client_secret.json` dan `get_token.py` berada dalam folder yang sama di PC, kemudian jalankan `python get_token.py` **dua kali**:

1. **Pilihan `1` (Google Drive sahaja):** Log masuk menggunakan **akaun Gmail utama** yang memiliki folder `YouTube_Queue` dan `Uploaded`. Salin nilai `GDRIVE_REFRESH_TOKEN`.
   * Skop digunakan: `https://www.googleapis.com/auth/drive`
2. **Pilihan `2` (YouTube sahaja):** Log masuk dan pilih **channel YouTube atau Brand Account** sasaran. Sahkan nama yang terpapar pada baris `Channel disahkan:` di terminal, kemudian salin nilai `YT_REFRESH_TOKEN`.
   * Skop digunakan: `https://www.googleapis.com/auth/youtube.upload` dan `https://www.googleapis.com/auth/youtube.readonly`

Nota: `YT_CLIENT_ID` dan `YT_CLIENT_SECRET` adalah sama bagi kedua-dua token kerana menggunakan `client_secret.json` yang sama.

## Peraturan Nama Fail & Giliran Nombor

Setiap video wajib mempunyai pasangan fail `.txt` dengan **nama asas yang sama** di tahap utama folder `YouTube_Queue`.

Contoh susunan giliran:
* `001_fakta_laut.mp4` + `001_fakta_laut.txt` (naik pertama)
* `002_rahsia_hutan.mp4` + `002_rahsia_hutan.txt` (naik kedua)
* `10_tips_jimat.mp4` + `10_tips_jimat.txt` (naik selepas nombor 9, bukan selepas nombor 1)
* `video_tanpa_nombor.mp4` + `video_tanpa_nombor.txt` (diletakkan selepas semua fail bernombor, disusun ikut abjad)

Nota:
* Sistem menyokong format nombor seperti `001_tajuk.mp4`, `01-tajuk.mp4`, `1 tajuk.mp4`, atau `10.tajuk.mp4`.
* Jika video terawal belum mempunyai padanan `.txt`, skrip akan melangkau video tersebut sementara waktu dan memproses video bernombor seterusnya yang sudah lengkap.

## Format Fail Metadata `.txt`

Simpan fail `.txt` dalam pengekodan **UTF-8** (muat naik fail `.txt` biasa, elakkan guna Google Docs). Semua baris kunci mesti bermula rapat di tepi kiri:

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
| `DESCRIPTION` | Tidak | Kosong | Menyokong banyak baris (lazimnya had YouTube sehingga 5,000 aksara). |
| `TAGS` | Tidak | Kosong | Asingkan dengan koma atau baris baharu. Simbol `#` dibuang automatik, pendua diabaikan, dan jumlah dipotong sekitar 480 aksara. |
| `CATEGORY` | Tidak | `22` | `22` = People & Blogs, `24` = Entertainment, `27` = Education. |
| `PRIVACY` | Tidak | `private` | Pilihan sah: `private`, `unlisted`, atau `public`. Disyorkan uji guna `private` dahulu. |
| `MADE_FOR_KIDS` | Tidak | `false` | Pilihan: `true` atau `false`. |
| `SYNTHETIC_MEDIA` | Tidak | Tidak dihantar | Pilihan `true` atau `false` untuk label kandungan diubah suai/AI. Sesuai ditetapkan `true` jika visual realistik atau suara AI mudah disangka manusia sebenar; semak hasil di YouTube Studio pada ujian pertama. |

Nota untuk video AI faceless & Shorts:
* Format `.mp4` atau `.mov` boleh terus dimuat naik tanpa perlu ubah logik kod.
* YouTube lazimnya mengesan YouTube Shorts secara automatik berdasarkan nisbah aspek menegak/segi empat sama dan tempoh video.

## Tetapan GitHub Secrets (6 Kunci)

Pergi ke **Settings > Secrets and variables > Actions** dan pastikan kesemua 6 kunci ini tersedia (tiada ruang kosong di awal atau hujung nilai):

| Nama Secret | Sumber Nilai |
| :--- | :--- |
| `YT_CLIENT_ID` | Daripada `client_secret.json` / output `get_token.py` |
| `YT_CLIENT_SECRET` | Daripada `client_secret.json` / output `get_token.py` |
| `YT_REFRESH_TOKEN` | Daripada `get_token.py` pilihan `2` (channel YouTube / Brand Account sasaran) |
| `GDRIVE_REFRESH_TOKEN` | Daripada `get_token.py` pilihan `1` (akaun Gmail utama untuk Google Drive) |
| `GDRIVE_QUEUE_FOLDER_ID` | ID sahaja di hujung URL folder `YouTube_Queue` (selepas `/folders/`, sebelum `?`) |
| `GDRIVE_UPLOADED_FOLDER_ID` | ID sahaja di hujung URL folder `Uploaded` (selepas `/folders/`, sebelum `?`) |

Nota:
* Pastikan fail `.github/workflows/autopost.yml` turut menyenaraikan `GDRIVE_REFRESH_TOKEN: ${{ secrets.GDRIVE_REFRESH_TOKEN }}` di bawah bahagian `env:`.
* Jika `GDRIVE_REFRESH_TOKEN` dikosongkan, `main.py` akan memberi amaran dan cuba guna `YT_REFRESH_TOKEN` sebagai ganti (tetapi ini berisiko gagal `404` bagi channel Brand Account).
* `GEMINI_API_KEY` tidak lagi diperlukan. Jika masih tersimpan dalam *Secrets*, membiarkannya tidak menjejaskan larian skrip.

## Jadual & Kuota

* **Jadual semasa:** Sekali sehari (`cron: '0 12 * * *'`, sekitar jam 8:00 malam waktu Malaysia). Masa mula sebenar di GitHub Actions kadangkala boleh lewat beberapa minit ketika pelayan sibuk.
* **Tambah kekerapan:** Tambah baris `cron` lain di bawah `schedule:` dalam `.github/workflows/autopost.yml` (contohnya `'0 4 * * *'` untuk sekitar 12:00 tengah hari MYT).
* **Ujian manual:** Pergi ke tab **Actions > YouTube Auto-Post > Run workflow**.
* **Anggaran kuota percuma YouTube Data API v3:** Sekitar 10,000 unit sehari (~1,600 unit bagi satu muat naik), jadi biasanya selamat sehingga sekitar 6 video sehari.

## Penyelenggaraan Penting

1. **Refresh Token tamat tempoh (mod Testing):** Bagi akaun Gmail biasa yang aplikasi OAuth kekal dalam status **Testing** di Google Cloud Console, **kedua-dua token** (`GDRIVE_REFRESH_TOKEN` dan `YT_REFRESH_TOKEN`) biasanya luput selepas ~7 hari. Apabila muncul ralat `RefreshError`, jalankan semula `python get_token.py` untuk pilihan `1` dan `2` di PC, kemudian kemas kini kedua-dua secret tersebut di GitHub.
2. **Storan Google Drive:** Video yang telah dimuat naik dipindahkan ke folder `Uploaded`. Padam video lama daripada folder tersebut secara berkala supaya storan percuma 15GB tidak cepat penuh.
3. **Semakan log bersih:** Baris semakan `Channel YouTube sasaran:` dalam `main.py` elok dikekalkan untuk pengesahan setiap larian. Jika anda sebelum ini menambah blok debug sementara dalam `list_queue_files` (cetakan senarai folder dan emel terselindung), ia boleh dibuang semula selepas kedua-dua folder ID disahkan tepat.
4. * **Jadual peringatan disyorkan:** Tetapkan peringatan setiap 6 hari untuk jalankan semula `python get_token.py` (pilihan `1` dan `2`) sebelum token luput supaya larian harian tidak terganggu.
5. **Semakan pasca-ujian pertama:** Selepas video ujian berjaya naik dalam mod `private`, semak tajuk, deskripsi, tag, dan label AI di YouTube Studio sebelum menukar ke `public`, serta pastikan kedua-dua fail sudah berpindah ke folder `Uploaded`. Versi penuh `main.py` terkini turut menyokong *Shared Drive* (`supportsAllDrives=True`) dan mencetak log `Folder dibaca:` serta `Jumlah item ditemui dalam folder queue:` untuk memudahkan semakan.

## Penyelesaian Masalah Biasa

* **`Access blocked: ... has not completed the Google verification process`:** Jangan guna mod *In Production* tanpa pengesahan rasmi Google. Kekalkan status **Testing** di Google Cloud Console (**Audience**) dan daftarkan Gmail anda di bawah **Test users**.
* **`HttpError 404 File not found` pada folder Google Drive:**
  * Paling kerap berlaku apabila satu token digunakan untuk *Brand Account* dan Google Drive sekali gus. Pastikan `GDRIVE_REFRESH_TOKEN` dijana dengan pilihan `1` (akaun Gmail utama) dan `YT_REFRESH_TOKEN` dengan pilihan `2` (channel sasaran).
  * Pastikan kedua-dua `GDRIVE_QUEUE_FOLDER_ID` dan `GDRIVE_UPLOADED_FOLDER_ID` hanya mengandungi kod ID sahaja (tanpa `folders/`, `?usp=...`, atau ruang kosong).
  * Jika folder berada dalam akaun Gmail berbeza, kongsikan kedua-dua folder (`YouTube_Queue` dan `Uploaded`) kepada akaun Gmail token sebagai **Editor**.
  * Pastikan skop Google Drive dalam `get_token.py` ialah `https://www.googleapis.com/auth/drive` (bukan `drive.file`).
* **Log keluar `Tiada pasangan video + .txt sedia untuk dimuat naik` (tanpa baris `Langkau`):** Pastikan fail video duduk terus di tahap utama folder `YouTube_Queue` (bukan dalam subfolder), folder ID tidak tertukar dengan folder kosong, dan `mimeType` fail bermula dengan `video/`.
* **Log keluar `Langkau ... fail .txt belum dijumpai`:** Pastikan nama asas video dan `.txt` sepadan (huruf besar atau kecil tidak memberi kesan) dan fail tersebut ialah `.txt` biasa, bukan Google Docs.
* **Status `Queued` terlalu lama, `Failed to cancel workflow`, atau ralat `billing`:** Semak **Settings > Billing and licensing** pada akaun GitHub untuk memastikan tiada langganan tertunggak atau had perbelanjaan yang menyekat Actions. Semak juga jarak (*indentation*) dalam `.github/workflows/autopost.yml` (`runs-on: ubuntu-latest`, `- cron:` dengan 4 ruang kosong, `- name:` dengan 6 ruang kosong).
* **`KeyError` semasa skrip berjalan:** Semak semula ejaan tepat kesemua kunci wajib dalam GitHub Secrets (`YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`, `GDRIVE_QUEUE_FOLDER_ID`, `GDRIVE_UPLOADED_FOLDER_ID`, dan `GDRIVE_REFRESH_TOKEN`).
* **Ralat `HttpError 403` atau `RefreshError`:** Pastikan **YouTube Data API v3** dan **Google Drive API** diaktifkan di Google Cloud Console. Jika `RefreshError`, jana semula kedua-dua token dengan `get_token.py` dan kemas kini GitHub Secrets.
* **`TypeError: get_google_credentials() missing 1 required positional argument: 'refresh_token'`:** Berlaku apabila potongan kod `main.py` dicantum secara separa sehingga panggilan lama `get_google_credentials()` tertinggal dalam `main()`. Gantikan keseluruhan fail dengan versi penuh `main.py` terkini yang menggunakan `GDRIVE_REFRESH_TOKEN` dan `YT_REFRESH_TOKEN` secara berasingan.
