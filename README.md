# YouTube Auto-Post (Google Drive + GitHub Actions)

Sistem automasi untuk memuat naik video dari Google Drive ke saluran YouTube secara berjadual menggunakan GitHub Actions, YouTube Data API v3, dan fail metadata `.txt`.

Seni bina terkini menggunakan **dua refresh token berasingan** (Google Drive dan YouTube) supaya kekal berfungsi walaupun satu akaun Gmail mempunyai lebih daripada satu channel YouTube atau menggunakan *Brand Account*. Selepas muat naik YouTube berjaya, sistem turut menyemak sama ada video tersebut ialah **YouTube Short berformat `.mp4`** (had masa semasa `90` saat) untuk dipindahkan secara automatik ke folder `Meta-Queue` bagi penerbitan di Facebook dan Instagram (`meta-autopost`).

## Aliran Kerja Ringkas

1. Muat naik pasangan fail video dan `.txt` terus ke dalam folder `YouTube_Queue` di Google Drive (bukan dalam subfolder).
2. Google Apps Script menghantar isyarat `workflow_dispatch` ke GitHub Actions pada hari giliran (selang hari daripada `meta-autopost`, sekitar jam 8:00 malam MYT).
3. Skrip `main.py` log masuk ke Google Drive menggunakan `GDRIVE_REFRESH_TOKEN` dan ke YouTube menggunakan `YT_REFRESH_TOKEN`.
4. Skrip memilih **1 pasangan video + `.txt`** mengikut giliran nombor terkecil di depan nama fail.
5. Video dimuat naik ke channel YouTube sasaran menggunakan metadata daripada fail `.txt`.
6. Selepas muat naik YouTube berjaya, `route_to_meta.py` memeriksa dimensi (termasuk tag *rotation*), format fail, dan durasi melalui `ffprobe`:
   * **Jika Short `.mp4` menegak/petak dalam had masa (`META_SHORT_MAX_SECONDS`, lalai YAML `'90'`):** kapsyen bersih (`TITLE` + `DESCRIPTION` sahaja) dicipta di `Meta-Queue`, fail `.mp4` dipindahkan ke `Meta-Queue` dengan awalan `yt_YYYYMMDD_HHMM_`, dan fail `.txt` metadata asal disimpan di folder `Uploaded`.
   * **Jika video panjang, melintang, `.mov`, atau gagal dipindahkan ke `Meta-Queue`:** kedua-dua fail asal dipindahkan terus ke folder `Uploaded` (elak muat naik YouTube berganda).
7. **Jika larian benar-benar gagal** (ralat auth, metadata, pemasangan pakej, atau gagal muat naik YouTube): `notify_failure.py` menghantar ringkasan 20 baris terakhir daripada `autopost_run.log` berserta pautan log penuh ke Telegram.

## Struktur Fail Repositori

```text
youtube-autopost/
├── .github/
│   └── workflows/
├── ai/
│   └── AGENTS.md           # Video Automation Guideline
├── docs/
│   └── index.html          # Pengenalan Autopost
│   └── privacy.html        # Privacy dari segi data dan maklumat
│   └── terms.html          # Terma & Syarat penggunaan Autopost
├── googleappscript/
│   └── Code.gs             # Trigger autopost.yml, jika autopost tidak set scheduler, masa scheduler datang dari google script
├── autopostsample.yml      # Sample autopost asal
├── main.py                 # Skrip utama (2 token, giliran nombor, metadata .txt, panggil route_to_meta)
├── route_to_meta.py        # Pengesan Short (ffprobe), pembersih kapsyen, & pemindah ke Meta-Queue
├── notify_failure.py       # Skrip amaran Telegram dinamik (stdlib sahaja, paksaan IPv4)
├── get_token.py            # Skrip di PC untuk jana token Drive & YouTube secara berasingan
├── requirements.txt        # Senarai library Python untuk muat naik YouTube & Drive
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
* Apabila Short dipindahkan ke `Meta-Queue`, namanya ditambah awalan `yt_YYYYMMDD_HHMM_` (waktu Malaysia) supaya tidak bertembung dengan fail manual sedia ada di `Meta-Queue`.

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
* Format `.mp4` atau `.mov` boleh terus dimuat naik ke YouTube tanpa ubah logik kod. Namun, hanya Short berformat **`.mp4`** akan dipindahkan ke `Meta-Queue` kerana `meta-autopost` hanya memproses `.jpg`, `.jpeg`, dan `.mp4`.
* YouTube lazimnya mengesan YouTube Shorts secara automatik berdasarkan nisbah aspek menegak/segi empat sama dan tempoh video.
* Medan `TAGS:` **tidak** disalin ke kapsyen Facebook/Instagram kerana formatnya berbentuk kata kunci SEO berpisah koma. Letak *hashtag* yang mahu digunakan bersama di hujung `DESCRIPTION:`.

## Auto-Routing YouTube Short ke `Meta-Queue` (`route_to_meta.py`)

Selepas video berjaya dimuat naik ke YouTube, `main.py` memanggil `route_short_to_meta_queue(...)`:

* **Syarat pemindahan:**
  * Secret `META_QUEUE_FOLDER_ID` diisi dan tidak sama dengan `GDRIVE_QUEUE_FOLDER_ID` atau `GDRIVE_UPLOADED_FOLDER_ID`.
  * Sambungan fail video ialah `.mp4`.
  * `ffprobe` mengesahkan nisbah menegak atau petak (`tinggi >= lebar`, selepas mengambil kira tag *rotation* 90/-90 pada video telefon).
  * Durasi tidak melebihi `META_SHORT_MAX_SECONDS`. Di dalam `.github/workflows/autopost.yml`, nilai semasa ditetapkan kepada **`'90'`** (nilai lalai dalam skrip jika tidak diset ialah `180` saat). Video menegak 91 hingga 180 saat tetap naik sebagai Short di YouTube, cuma terus dipindahkan ke folder `Uploaded`.
  * *Amaran:* Jangan set `META_SHORT_MAX_SECONDS` kepada `'0'` pada versi skrip semasa kerana syarat `duration > max_seconds` akan menolak semua video.
* **Pembersihan kapsyen:** menggunakan objek `metadata` daripada `parse_metadata_txt`, kapsyen `.txt` baharu di `Meta-Queue` hanya mengandungi `TITLE` dan `DESCRIPTION` (tanpa label `TAGS`, `CATEGORY`, `PRIVACY`, `MADE_FOR_KIDS`, atau `SYNTHETIC_MEDIA`). Jika permulaan `DESCRIPTION` sudah mengulang `TITLE`, tajuk tidak diulang dua kali.
* **Urutan transaksi selamat:**
  1. Fail `.txt` kapsyen bersih dicipta di `Meta-Queue` terlebih dahulu.
  2. Fail `.mp4` dipindahkan dari `YouTube_Queue` ke `Meta-Queue` (`yt_YYYYMMDD_HHMM_<nama>.mp4`). Jika langkah ini gagal, fail `.txt` yang baru dicipta akan cuba dipadam semula (*rollback*).
  3. Fail `.txt` metadata asal dipindahkan ke folder `Uploaded`.
  4. Jika mana-mana langkah gagal selepas muat naik YouTube selesai, `main.py` akan beralih ke `move_file_to_uploaded` supaya fail tidak tersangkut di `YouTube_Queue` dan tidak dimuat naik semula ke YouTube.
* **Akses folder:** Jika akaun Google bagi `GDRIVE_REFRESH_TOKEN` berbeza daripada pemilik `Meta-Queue`, kongsikan folder `Meta-Queue` kepada akaun tersebut sebagai **Editor**.

## Notifikasi Gagal Telegram (`notify_failure.py` Dinamik)

Skrip `notify_failure.py` hanya menggunakan pustaka standard Python (tidak memerlukan `pip install`), memaksa sambungan IPv4 melalui `socket.getaddrinfo`, dan boleh dikongsi terus antara repo **`youtube-autopost`** dan **`meta-autopost`**:

* **Tajuk & butiran dinamik:** dibina automatik daripada `GITHUB_REPOSITORY` (atau `ALERT_APP_NAME` jika mahu label tersuai). Untuk repo ini, mesej bertajuk **`[GAGAL] Larian YouTube Autopost Perlukan Semakan`** berserta baris `Had Short ke Meta: 90s`.
* **Rakaman log tepat:** `autopost.yml` menetapkan `PYTHONUNBUFFERED: '1'` dan menjalankan `set -o pipefail` bersama `python main.py 2>&1 | tee autopost_run.log`. Apabila gagal, `notify_failure.py` menghantar sehingga 20 baris terakhir (maksimum 1800 aksara) dalam format teks biasa (tanpa `parse_mode` supaya aksara khas seperti `_` atau `*` tidak ditolak API Telegram) bersama pautan log penuh.
* **Perlindungan mesej & token:** mesej dipotong selamat di bawah had 4000 aksara Telegram, dan pengendalian `HTTPError` tidak mencetak URL penuh supaya token bot tidak terdedah di log.
* **Saluran emel (opsyenal):** dilangkau secara automatik jika secret `ALERT_EMAIL_*` tidak diisi.

## Tetapan GitHub Secrets

Pergi ke **Settings > Secrets and variables > Actions** dan pastikan kesemua kunci wajib tersedia (tiada ruang kosong di awal atau hujung nilai):

| Nama Secret | Status | Sumber Nilai |
| :--- | :--- | :--- |
| `YT_CLIENT_ID` | Wajib | Daripada `client_secret.json` / output `get_token.py` |
| `YT_CLIENT_SECRET` | Wajib | Daripada `client_secret.json` / output `get_token.py` |
| `YT_REFRESH_TOKEN` | Wajib | Daripada `get_token.py` pilihan `2` (channel YouTube / Brand Account sasaran) |
| `GDRIVE_REFRESH_TOKEN` | Wajib | Daripada `get_token.py` pilihan `1` (akaun Gmail utama untuk Google Drive) |
| `GDRIVE_QUEUE_FOLDER_ID` | Wajib | ID sahaja di hujung URL folder `YouTube_Queue` (selepas `/folders/`, sebelum `?`) |
| `GDRIVE_UPLOADED_FOLDER_ID` | Wajib | ID sahaja di hujung URL folder `Uploaded` (selepas `/folders/`, sebelum `?`) |
| `META_QUEUE_FOLDER_ID` | Wajib (auto-route) | ID folder `Meta-Queue` (sama nilai dengan `GDRIVE_QUEUE_FOLDER_ID` dalam `meta-autopost`) |
| `TELEGRAM_BOT_TOKEN` | Wajib (alert) | Token bot dari `@BotFather` (boleh guna semula bot `meta-autopost`) |
| `TELEGRAM_CHAT_ID` | Wajib (alert) | Nilai `"id"` di bawah `"chat"` dari `getUpdates` (boleh guna semula ID `meta-autopost`) |
| `ALERT_EMAIL_USER` | Opsyenal | Alamat Gmail penghantar (dilangkau jika tidak diisi) |
| `ALERT_EMAIL_APP_PASSWORD` | Opsyenal | App Password 16 aksara Google (bukan kata laluan login Gmail) |
| `ALERT_EMAIL_TO` | Opsyenal | Alamat emel penerima jika berbeza daripada `ALERT_EMAIL_USER` |

Nota:
* Pastikan fail `.github/workflows/autopost.yml` menyenaraikan `GDRIVE_REFRESH_TOKEN`, `META_QUEUE_FOLDER_ID`, `TELEGRAM_BOT_TOKEN`, dan `TELEGRAM_CHAT_ID` di bahagian `env:` yang berkaitan.
* Jika `GDRIVE_REFRESH_TOKEN` dikosongkan, `main.py` akan memberi amaran dan cuba guna `YT_REFRESH_TOKEN` sebagai ganti (tetapi ini berisiko gagal `404` bagi channel Brand Account).
* `GEMINI_API_KEY` tidak lagi diperlukan. Jika masih tersimpan dalam *Secrets*, membiarkannya tidak menjejaskan larian skrip.

## Jadual, Ujian Manual & Kuota

* **Jadual semasa (disyorkan):** Dicetuskan oleh **Google Apps Script** melalui `workflow_dispatch` pada hari yang berselang dengan `meta-autopost` (contohnya Isnin, Rabu, Jumaat sekitar jam **8:00 malam MYT**). Memandangkan *Time-driven trigger* Apps Script berjalan dalam julat 1 jam, letak trigger sedikit awal (sekitar **7:00 hingga 8:00 malam** untuk Shorts, atau **6:00 hingga 7:00 malam** untuk video panjang) supaya video siap diproses menjelang waktu puncak 8:00 malam.
* **Alternatif *cron* GitHub Actions:** Jika tidak menggunakan Apps Script, blok `schedule:` boleh ditambah semula dalam `.github/workflows/autopost.yml` (contohnya `cron: '0 12 * * *'` untuk sekitar 8:00 malam MYT; masa mula sebenar kadangkala lewat beberapa minit ketika pelayan sibuk).
* **Ujian manual:** Pergi ke tab **Actions > YouTube Auto-Post > Run workflow**.
  * Biarkan `test_alert: false` untuk muat naik sebenar pasangan video terawal.
  * Tukar **`test_alert: true`** untuk menguji notifikasi Telegram sahaja (melangkau `pip install`, `ffprobe`, Google Drive, dan YouTube). Input ini ditanda `required: false` jadi ia tidak mengganggu Apps Script sedia ada.
* **Anggaran kuota percuma YouTube Data API v3:** Sekitar 10,000 unit sehari (~1,600 unit bagi satu muat naik), jadi biasanya selamat sehingga sekitar 6 video sehari.

## Penyelenggaraan Penting

1. **Refresh Token tamat tempoh (mod Testing):** Bagi akaun Gmail biasa yang aplikasi OAuth kekal dalam status **Testing** di Google Cloud Console, **kedua-dua token** (`GDRIVE_REFRESH_TOKEN` dan `YT_REFRESH_TOKEN`) biasanya luput selepas ~7 hari. Apabila muncul ralat `RefreshError`, jalankan semula `python get_token.py` untuk pilihan `1` dan `2` di PC, kemudian kemas kini kedua-dua secret tersebut di GitHub.
2. **Storan Google Drive:** Video panjang dan bukan `.mp4` dipindahkan ke folder `Uploaded`, manakala Short `.mp4` dipindahkan ke `Meta-Queue` dan kemudian `Meta-Posted`. Padam video lama daripada folder `Uploaded` (dan `Meta-Posted`) secara berkala supaya storan percuma 15GB tidak cepat penuh.
3. **Semakan log bersih:** Baris semakan `Channel YouTube sasaran:` dalam `main.py` elok dikekalkan untuk pengesahan setiap larian. Jika anda sebelum ini menambah blok debug sementara dalam `list_queue_files` (cetakan senarai folder dan emel terselindung), ia boleh dibuang semula selepas kedua-dua folder ID disahkan tepat.
4. **Jadual peringatan disyorkan:** Tetapkan peringatan setiap 6 hari untuk jalankan semula `python get_token.py` (pilihan `1` dan `2`) sebelum token luput supaya larian harian tidak terganggu.
5. **Semakan pasca-ujian pertama:** Selepas video ujian berjaya naik dalam mod `private`, semak tajuk, deskripsi, tag, dan label AI di YouTube Studio sebelum menukar ke `public`. Sahkan juga sama ada Short muncul di `Meta-Queue` bersama kapsyen bersih (tanpa label YouTube) dan fail metadata asal berpindah ke folder `Uploaded`. Versi penuh `main.py` turut menyokong *Shared Drive* (`supportsAllDrives=True`) dan mencetak log `Folder dibaca:` serta `Jumlah item ditemui dalam folder queue:`.

## Keselamatan

* Jangan commit `client_secret.json`, token refresh, token bot Telegram, atau kata laluan ke dalam repo.
* Tutup tab pelayar `getUpdates` selepas menyalin `TELEGRAM_CHAT_ID` dan jangan kongsikan URL tersebut kerana mengandungi token bot.

## Penyelesaian Masalah Biasa

* **`Access blocked: ... has not completed the Google verification process`:** Jangan guna mod *In Production* tanpa pengesahan rasmi Google. Kekalkan status **Testing** di Google Cloud Console (**Audience**) dan daftarkan Gmail anda di bawah **Test users**.
* **`HttpError 404 File not found` pada folder Google Drive:**
  * Paling kerap berlaku apabila satu token digunakan untuk *Brand Account* dan Google Drive sekali gus. Pastikan `GDRIVE_REFRESH_TOKEN` dijana dengan pilihan `1` (akaun Gmail utama) dan `YT_REFRESH_TOKEN` dengan pilihan `2` (channel sasaran).
  * Pastikan kedua-dua `GDRIVE_QUEUE_FOLDER_ID` dan `GDRIVE_UPLOADED_FOLDER_ID` (serta `META_QUEUE_FOLDER_ID`) hanya mengandungi kod ID sahaja (tanpa `folders/`, `?usp=...`, atau ruang kosong).
  * Jika folder berada dalam akaun Gmail berbeza, kongsikan folder berkaitan kepada akaun Gmail token sebagai **Editor**.
  * Pastikan skop Google Drive dalam `get_token.py` ialah `https://www.googleapis.com/auth/drive` (bukan `drive.file`).
* **Log keluar `Tiada pasangan video + .txt sedia untuk dimuat naik` (tanpa baris `Langkau`):** Pastikan fail video duduk terus di tahap utama folder `YouTube_Queue` (bukan dalam subfolder), folder ID tidak tertukar dengan folder kosong, dan `mimeType` fail bermula dengan `video/`.
* **Log keluar `Langkau ... fail .txt belum dijumpai`:** Pastikan nama asas video dan `.txt` sepadan (huruf besar atau kecil tidak memberi kesan) dan fail tersebut ialah `.txt` biasa, bukan Google Docs.
* **Short masuk ke `Uploaded` dan bukan `Meta-Queue`:** Semak baris `[MetaRoute] Keputusan:` dalam log. Punca lazim ialah `META_QUEUE_FOLDER_ID` belum dimasukkan ke `env:` atau Secrets, format bukan `.mp4`, durasi melebihi `90` saat (`META_SHORT_MAX_SECONDS`), `ffprobe` tidak ditemui, atau ralat kebenaran folder `Meta-Queue`.
* **`python: can't open file '.../notify_failure.py': [Errno 2] No such file or directory` atau `ModuleNotFoundError: No module named 'route_to_meta'`:** Pastikan fail `notify_failure.py` dan `route_to_meta.py` berada di folder utama (root) repo, sebaris dengan `main.py` pada branch yang dijalankan (huruf kecil tepat).
* **Telegram `getUpdates` kosong / `400 chat not found` / `401 Unauthorized` / `409 Conflict`:** Hantar mesej pertama (`hai`) kepada bot baharu (bukan `@BotFather`), semak semula `chat.id` di `getUpdates`, pastikan token tanpa ruang kosong, atau panggil `/deleteWebhook` jika `409`.
* **Status `Queued` terlalu lama, `Failed to cancel workflow`, atau ralat `billing`:** Semak **Settings > Billing and licensing** pada akaun GitHub untuk memastikan tiada langganan tertunggak atau had perbelanjaan yang menyekat Actions. Semak juga jarak (*indentation*) dalam `.github/workflows/autopost.yml` (`runs-on: ubuntu-latest`, `- name:` dengan 6 ruang kosong, pemboleh ubah `env:` dengan 10 ruang kosong).
* **`KeyError` semasa skrip berjalan:** Semak semula ejaan tepat kesemua kunci wajib dalam GitHub Secrets (`YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`, `GDRIVE_QUEUE_FOLDER_ID`, `GDRIVE_UPLOADED_FOLDER_ID`, dan `GDRIVE_REFRESH_TOKEN`).
* **Ralat `HttpError 403` atau `RefreshError`:** Pastikan **YouTube Data API v3** dan **Google Drive API** diaktifkan di Google Cloud Console. Jika `RefreshError`, jana semula kedua-dua token dengan `get_token.py` dan kemas kini GitHub Secrets.
* **`TypeError: get_google_credentials() missing 1 required positional argument: 'refresh_token'`:** Berlaku apabila potongan kod `main.py` dicantum secara separa sehingga panggilan lama `get_google_credentials()` tertinggal dalam `main()`. Gantikan keseluruhan fail dengan versi penuh `main.py` terkini yang menggunakan `GDRIVE_REFRESH_TOKEN` dan `YT_REFRESH_TOKEN` secara berasingan.
