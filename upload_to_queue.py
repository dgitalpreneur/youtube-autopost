import mimetypes
import os
import re
import sys
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# Baca nilai daripada environment variables (guna kunci sama seperti GitHub Secrets)
YT_CLIENT_ID = os.environ["YT_CLIENT_ID"].strip()
YT_CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"].strip()
GDRIVE_REFRESH_TOKEN = os.environ["GDRIVE_REFRESH_TOKEN"].strip()
QUEUE_FOLDER_ID = os.environ["GDRIVE_QUEUE_FOLDER_ID"].strip()


def get_drive_service():
    creds = Credentials(
        token=None,
        refresh_token=GDRIVE_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=YT_CLIENT_ID,
        client_secret=YT_CLIENT_SECRET,
    )
    creds.refresh(Request())
    return build("drive", "v3", credentials=creds)


def validate_pair(video_path, txt_path):
    if not os.path.isfile(video_path) or os.path.getsize(video_path) == 0:
        raise ValueError(f"Fail video tiada atau kosong: {video_path}")
    if not os.path.isfile(txt_path) or os.path.getsize(txt_path) == 0:
        raise ValueError(f"Fail metadata .txt tiada atau kosong: {txt_path}")
    if not txt_path.lower().endswith(".txt"):
        raise ValueError("Fail metadata mesti berakhir dengan .txt")

    video_base = os.path.splitext(os.path.basename(video_path))[0].strip().lower()
    txt_base = os.path.splitext(os.path.basename(txt_path))[0].strip().lower()
    if video_base != txt_base:
        raise ValueError(
            f"Nama asas tidak sama: '{video_base}' vs '{txt_base}'"
        )

    video_mime = mimetypes.guess_type(video_path)[0] or "video/mp4"
    if not video_mime.startswith("video/"):
        raise ValueError(f"Fail bukan format video yang sah ({video_mime}).")

    with open(txt_path, "r", encoding="utf-8-sig") as f:
        raw_text = f.read()
    match = re.search(r"(?im)^TITLE\s*:\s*(.*)$", raw_text)
    if not match or not match.group(1).strip():
        raise ValueError("Medan TITLE kosong atau tiada di dalam fail .txt.")

    return video_mime


def upload_file(drive_service, local_path, mime_type, resumable=False):
    meta = {
        "name": os.path.basename(local_path),
        "parents": [QUEUE_FOLDER_ID],
    }
    media = MediaFileUpload(local_path, mimetype=mime_type, resumable=resumable)
    result = drive_service.files().create(
        body=meta,
        media_body=media,
        fields="id, name",
        supportsAllDrives=True,
    ).execute()
    return result


def main():
    if len(sys.argv) != 3:
        print("Cara guna: python upload_to_queue.py <fail_video.mp4> <fail_metadata.txt>")
        sys.exit(1)

    video_path, txt_path = sys.argv[1], sys.argv[2]
    video_mime = validate_pair(video_path, txt_path)

    drive_service = get_drive_service()

    # Muat naik video dahulu, kemudian .txt supaya GitHub Actions tidak ambil fail separuh siap
    print(f"Muat naik video: {os.path.basename(video_path)}...")
    v_res = upload_file(drive_service, video_path, video_mime, resumable=True)
    print(f"Video berjaya masuk queue (ID: {v_res['id']})")

    print(f"Muat naik metadata: {os.path.basename(txt_path)}...")
    t_res = upload_file(drive_service, txt_path, "text/plain", resumable=False)
    print(f"Metadata berjaya masuk queue (ID: {t_res['id']})")


if __name__ == "__main__":
    main()
