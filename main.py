import io
import json
import os
from google import genai
from google.genai import types
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

# Ambil semua pemboleh ubah dari GitHub Secrets
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
YT_CLIENT_ID = os.environ["YT_CLIENT_ID"]
YT_CLIENT_SECRET = os.environ["YT_CLIENT_SECRET"]
YT_REFRESH_TOKEN = os.environ["YT_REFRESH_TOKEN"]
QUEUE_FOLDER_ID = os.environ["GDRIVE_QUEUE_FOLDER_ID"]
UPLOADED_FOLDER_ID = os.environ["GDRIVE_UPLOADED_FOLDER_ID"]

TEMP_VIDEO_PATH = "temp_video.mp4"


def get_google_credentials():
    creds = Credentials(
        token=None,
        refresh_token=YT_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=YT_CLIENT_ID,
        client_secret=YT_CLIENT_SECRET,
    )
    creds.refresh(Request())
    return creds


def get_oldest_video(drive_service):
    query = (
        f"'{QUEUE_FOLDER_ID}' in parents "
        "and mimeType contains 'video/' "
        "and trashed = false"
    )
    results = drive_service.files().list(
        q=query,
        orderBy="createdTime asc",
        pageSize=1,
        fields="files(id, name)"
    ).execute()
    files = results.get("files", [])
    return files[0] if files else None


def download_video(drive_service, file_id, destination):
    request = drive_service.files().get_media(fileId=file_id)
    with io.FileIO(destination, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            status, done = downloader.next_chunk()
            if status:
                print(f"Muat turun: {int(status.progress() * 100)}%")


def generate_seo_metadata(filename):
    client = genai.Client(api_key=GEMINI_API_KEY)
    topic = os.path.splitext(filename)[0].replace("_", " ").replace("-", " ")

    prompt = f"""
    Jana metadata YouTube SEO dalam Bahasa Melayu (Malaysia) untuk video bertajuk asas: "{topic}".
    Pulangkan dalam format JSON sah dengan 3 kunci ini sahaja:
    - "title": Tajuk menarik klik (maksimum 90 aksara)
    - "description": Deskripsi ringkas, padat, dengan panggilan tindakan (CTA) dan 3 hingga 5 tanda pagar di hujung
    - "tags": Senarai (array) 8 hingga 12 kata kunci relevan
    """

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json"
        ),
    )
    return json.loads(response.text)


def upload_to_youtube(youtube_service, video_path, metadata):
    body = {
        "snippet": {
            "title": metadata["title"][:100],
            "description": metadata["description"],
            "tags": metadata.get("tags", []),
            "categoryId": "22",  # 22 = People & Blogs (27 = Education)
        },
        "status": {
            "privacyStatus": "private",  # Tukar ke 'private' atau 'unlisted' jika mahu semak dulu
            "selfDeclaredMadeForKids": False,
        },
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
    creds = get_google_credentials()
    drive_service = build("drive", "v3", credentials=creds)
    youtube_service = build("youtube", "v3", credentials=creds)

    video = get_oldest_video(drive_service)
    if not video:
        print("Tiada video baharu dalam folder YouTube_Queue. Proses tamat.")
        return

    print(f"Memproses video: {video['name']} (ID: {video['id']})")

    try:
        download_video(drive_service, video["id"], TEMP_VIDEO_PATH)
        metadata = generate_seo_metadata(video["name"])
        print(f"Tajuk dijana: {metadata['title']}")

        video_id = upload_to_youtube(youtube_service, TEMP_VIDEO_PATH, metadata)
        print(f"Berjaya dimuat naik! Pautan: https://youtu.be/{video_id}")

        move_file_to_uploaded(drive_service, video["id"])
        print("Fail berjaya dipindahkan ke folder Uploaded.")
    finally:
        if os.path.exists(TEMP_VIDEO_PATH):
            os.remove(TEMP_VIDEO_PATH)


if __name__ == "__main__":
    main()
