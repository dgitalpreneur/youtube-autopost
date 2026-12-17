import io
import os
import re
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

# Pemboleh ubah daripada GitHub Secrets
YT_CLIENT_ID = os.environ["YT_CLIENT_ID"]
YT_CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"]
YT_REFRESH_TOKEN = os.environ["YT_REFRESH_TOKEN"]
GDRIVE_REFRESH_TOKEN = os.environ.get("GDRIVE_REFRESH_TOKEN", "").strip()
QUEUE_FOLDER_ID = os.environ["GDRIVE_QUEUE_FOLDER_ID"]
UPLOADED_FOLDER_ID = os.environ["GDRIVE_UPLOADED_FOLDER_ID"]

HEADER_PATTERN = re.compile(
    r"^(TITLE|DESCRIPTION|TAGS|CATEGORY|PRIVACY|MADE_FOR_KIDS|SYNTHETIC_MEDIA)\s*:\s*(.*)$",
    re.IGNORECASE,
)


def get_google_credentials(refresh_token):
    creds = Credentials(
        token=None,
        refresh_token=refresh_token.strip(),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=YT_CLIENT_ID,
        client_secret=YT_CLIENT_SECRET,
    )
    creds.refresh(Request())
    return creds


def sort_key_by_number(file_obj):
    name = file_obj["name"].strip()
    match = re.match(r"^(\d+)", name)
    if match:
        # Fail bernombor disusun ikut nilai nombor (cth: 1, 2, ..., 10)
        return (0, int(match.group(1)), name.lower())
    # Fail tanpa nombor di depan diletakkan selepas fail bernombor
    return (1, 0, name.lower())


def list_queue_files(drive_service):
    folder_id = QUEUE_FOLDER_ID.strip()
    uploaded_id = UPLOADED_FOLDER_ID.strip()

    try:
        about = drive_service.about().get(fields="user(emailAddress)").execute()
        email = about.get("user", {}).get("emailAddress", "")
        if "@" in email:
            name_part, domain = email.split("@", 1)
            masked = f"{name_part[:2]}***@{domain}"
        else:
            masked = "tidak diketahui"
        print(f"Akaun token aktif: {masked}")
    except Exception as e:
        print(f"Gagal semak akaun token: {e}")

    try:
        sample = drive_service.files().list(
            q="mimeType = 'application/vnd.google-apps.folder' and trashed = false",
            pageSize=50,
            fields="files(id, name)",
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        ).execute()
        print("Folder yang token ini boleh nampak:")
        for fld in sample.get("files", []):
            tanda = ""
            if fld["id"] == folder_id:
                tanda = " <-- SEPADAN QUEUE"
            elif fld["id"] == uploaded_id:
                tanda = " <-- SEPADAN UPLOADED"
            print(f" - {fld['name']}{tanda}")
    except Exception as e:
        print(f"Gagal senarai folder: {e}")

    try:
        folder = drive_service.files().get(
            fileId=folder_id,
            fields="id, name, mimeType",
            supportsAllDrives=True,
        ).execute()
        print(f"Folder dibaca: '{folder.get('name')}' ({folder.get('mimeType')})")
    except Exception as e:
        print(f"Gagal baca info folder queue: {e}")

    query = f"'{folder_id}' in parents and trashed = false"
    files = []
    page_token = None

    while True:
        results = drive_service.files().list(
            q=query,
            orderBy="name asc",
            pageSize=1000,
            fields="nextPageToken, files(id, name, mimeType)",
            pageToken=page_token,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        ).execute()
        files.extend(results.get("files", []))
        page_token = results.get("nextPageToken")
        if not page_token:
            break

    return files


def get_next_video_pair(drive_service):
    files = list_queue_files(drive_service)
    print(f"Jumlah item ditemui dalam folder queue: {len(files)}")
    for f in files:
        print(f" - {f['name']} ({f.get('mimeType')})")

    videos = [f for f in files if f.get("mimeType", "").startswith("video/")]
    videos.sort(key=sort_key_by_number)

    txt_map = {
        os.path.splitext(f["name"])[0].strip().lower(): f
        for f in files
        if f["name"].lower().endswith(".txt")
        and f.get("mimeType") != "application/vnd.google-apps.folder"
    }

    if not videos:
        print("Tiada fail bermimeType 'video/' dijumpai.")
        return None, None

    for video in videos:
        base_name = os.path.splitext(video["name"])[0].strip().lower()
        txt_file = txt_map.get(base_name)
        if txt_file:
            return video, txt_file
        print(
            f"Langkau '{video['name']}': fail "
            f"'{os.path.splitext(video['name'])[0]}.txt' belum dijumpai."
        )

    return None, None


def read_txt_file(drive_service, file_id):
    request = drive_service.files().get_media(fileId=file_id)
    buffer = io.BytesIO()
    downloader = MediaIoBaseDownload(buffer, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buffer.getvalue().decode("utf-8-sig")


def parse_bool(value, default=False):
    val = value.strip().lower()
    if val in {"true", "yes", "ya", "1"}:
        return True
    if val in {"false", "no", "tidak", "0"}:
        return False
    return default


def parse_tags(raw_tags):
    parts = re.split(r"[,\n]+", raw_tags)
    tags = []
    seen = set()
    total_len = 0

    for part in parts:
        tag = part.strip().lstrip("#")
        if not tag:
            continue
        tag_key = tag.lower()
        if tag_key in seen:
            continue
        # YouTube mengenakan had sekitar 500 aksara bagi jumlah keseluruhan tag
        effective_len = len(tag) + (2 if " " in tag else 0) + (1 if tags else 0)
        if total_len + effective_len > 480:
            break
        tags.append(tag)
        seen.add(tag_key)
        total_len += effective_len

    return tags


def parse_metadata_txt(raw_text):
    sections = {}
    current_key = None

    for line in raw_text.splitlines():
        match = HEADER_PATTERN.match(line)
        if match:
            current_key = match.group(1).upper()
            first_val = match.group(2)
            sections.setdefault(current_key, [])
            if first_val != "":
                sections[current_key].append(first_val)
        elif current_key is not None:
            sections[current_key].append(line)

    raw_title = " ".join(s.strip() for s in sections.get("TITLE", []) if s.strip())
    if not raw_title:
        raise ValueError("Medan TITLE kosong atau tiada dalam fail .txt.")

    description = "\n".join(sections.get("DESCRIPTION", [])).strip()
    tags = parse_tags("\n".join(sections.get("TAGS", [])))
    category_id = " ".join(
        s.strip() for s in sections.get("CATEGORY", []) if s.strip()
    ) or "22"

    privacy = " ".join(
        s.strip() for s in sections.get("PRIVACY", []) if s.strip()
    ).lower()
    if privacy not in {"public", "private", "unlisted"}:
        privacy = "private"

    made_for_kids = parse_bool(
        " ".join(sections.get("MADE_FOR_KIDS", [])), default=False
    )
    synthetic_raw = " ".join(sections.get("SYNTHETIC_MEDIA", [])).strip()
    contains_synthetic = (
        parse_bool(synthetic_raw, default=False) if synthetic_raw else None
    )

    return {
        "title": raw_title[:100],
        "description": description,
        "tags": tags,
        "category_id": category_id,
        "privacy_status": privacy,
        "made_for_kids": made_for_kids,
        "contains_synthetic": contains_synthetic,
    }


def download_video(drive_service, file_id, destination):
    request = drive_service.files().get_media(fileId=file_id)
    with io.FileIO(destination, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            status, done = downloader.next_chunk()
            if status:
                print(f"Muat turun: {int(status.progress() * 100)}%")


def upload_to_youtube(youtube_service, video_path, metadata):
    status_body = {
        "privacyStatus": metadata["privacy_status"],
        "selfDeclaredMadeForKids": metadata["made_for_kids"],
    }
    if metadata.get("contains_synthetic") is not None:
        status_body["containsSyntheticMedia"] = metadata["contains_synthetic"]

    body = {
        "snippet": {
            "title": metadata["title"],
            "description": metadata["description"],
            "tags": metadata["tags"],
            "categoryId": metadata["category_id"],
        },
        "status": status_body,
    }

    media = MediaFileUpload(video_path, chunksize=-1, resumable=True)
    request = youtube_service.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"Muat naik ke YouTube: {int(status.progress() * 100)}%")

    return response["id"]


def move_file_to_uploaded(drive_service, file_id):
    drive_service.files().update(
        fileId=file_id,
        addParents=UPLOADED_FOLDER_ID,
        removeParents=QUEUE_FOLDER_ID,
        fields="id, parents",
    ).execute()


def main():
    if not GDRIVE_REFRESH_TOKEN:
        print("Amaran: GDRIVE_REFRESH_TOKEN tiada, guna YT_REFRESH_TOKEN sebagai ganti.")
        drive_creds = get_google_credentials(GDRIVE_REFRESH_TOKEN or YT_REFRESH_TOKEN)
        yt_creds = get_google_credentials(YT_REFRESH_TOKEN)
    
        drive_service = build("drive", "v3", credentials=drive_creds)
        youtube_service = build("youtube", "v3", credentials=yt_creds)

        try:
            ch = youtube_service.channels().list(part="snippet", mine=True).execute()
            items = ch.get("items", [])
            if items:
                print(f"Channel YouTube sasaran: {items[0]['snippet']['title']}")
        except Exception as e:
            print(f"Nota: Tidak dapat semak nama channel ({e})")
    
    creds = get_google_credentials()
    drive_service = build("drive", "v3", credentials=creds)
    youtube_service = build("youtube", "v3", credentials=creds)

    video, txt_file = get_next_video_pair(drive_service)
    if not video:
        print("Tiada pasangan video + .txt sedia untuk dimuat naik. Proses tamat.")
        return

    print(f"Pasangan ditemui: {video['name']} + {txt_file['name']}")

    raw_text = read_txt_file(drive_service, txt_file["id"])
    metadata = parse_metadata_txt(raw_text)
    print(
        f"Metadata dibaca | Tajuk: {metadata['title']} | "
        f"Status: {metadata['privacy_status']} | "
        f"Jumlah tag: {len(metadata['tags'])}"
    )

    ext = os.path.splitext(video["name"])[1] or ".mp4"
    temp_video_path = f"temp_video{ext}"

    try:
        download_video(drive_service, video["id"], temp_video_path)
        video_id = upload_to_youtube(youtube_service, temp_video_path, metadata)
        print(f"Berjaya dimuat naik! Pautan: https://youtu.be/{video_id}")

        move_file_to_uploaded(drive_service, video["id"])
        move_file_to_uploaded(drive_service, txt_file["id"])
        print("Video dan fail .txt berjaya dipindahkan ke folder Uploaded.")
    finally:
        if os.path.exists(temp_video_path):
            os.remove(temp_video_path)


if __name__ == "__main__":
    main()
