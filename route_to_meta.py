from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from googleapiclient.http import MediaInMemoryUpload

MYT = timezone(timedelta(hours=8))

_HEADER_RE = re.compile(
    r"^\s*(TITLE|TAJUK|DESCRIPTION|DESKRIPSI|PENERANGAN|TAGS|TAG|HASHTAG|"
    r"CATEGORY|VISIBILITY|PRIVACY|PLAYLIST|SCHEDULE|"
    r"MADE_FOR_KIDS|SYNTHETIC_MEDIA)\s*:\s*(.*)$",
    re.IGNORECASE,
)


def _probe_video(video_path: Path) -> tuple[int, int, float] | None:
    """Pulangkan (width, height, duration_sec) selepas ambil kira tag rotation."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        print("[MetaRoute] Amaran: ffprobe tidak ditemui. Semakan Short dilangkau.")
        return None

    cmd = [
        ffprobe,
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (subprocess.SubprocessError, OSError) as exc:
        print(f"[MetaRoute] Amaran: gagal jalankan ffprobe ({exc}).")
        return None

    if res.returncode != 0:
        print(f"[MetaRoute] Amaran: ffprobe gagal: {res.stderr.strip()}")
        return None

    try:
        data = json.loads(res.stdout or "{}")
    except json.JSONDecodeError as exc:
        print(f"[MetaRoute] Amaran: output ffprobe bukan JSON sah ({exc}).")
        return None

    streams = data.get("streams") or []
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not vstream:
        print("[MetaRoute] Amaran: tiada video stream ditemui dalam fail.")
        return None

    width = int(vstream.get("width") or 0)
    height = int(vstream.get("height") or 0)

    # Semak tag rotation (video telefon kadang simpan 1920x1080 dengan rotation 90/-90)
    rotation = (vstream.get("tags") or {}).get("rotate")
    if rotation is None:
        for side in vstream.get("side_data_list") or []:
            if "rotation" in side:
                rotation = side["rotation"]
                break
    try:
        if rotation is not None and abs(int(float(rotation))) % 180 == 90:
            width, height = height, width
    except (TypeError, ValueError):
        pass

    raw_dur = vstream.get("duration") or (data.get("format") or {}).get("duration") or 0
    try:
        duration = float(raw_dur)
    except (TypeError, ValueError):
        duration = 0.0

    return width, height, duration


def is_youtube_short(
    video_path: Path,
    max_seconds: float | None = None,
    allow_square: bool = True,
) -> tuple[bool, str]:
    """Kesan sama ada video ialah YouTube Short berdasarkan dimensi dan durasi."""
    if max_seconds is None:
        raw_limit = (os.getenv("META_SHORT_MAX_SECONDS") or "180").strip()
        try:
            max_seconds = float(raw_limit)
        except ValueError:
            print(
                f"[MetaRoute] Amaran: META_SHORT_MAX_SECONDS='{raw_limit}' tidak sah, "
                "guna nilai lalai 180 saat."
            )
            max_seconds = 180.0

    info = _probe_video(video_path)
    if info is None:
        return False, "ffprobe tidak tersedia atau gagal membaca metadata video"

    width, height, duration = info
    if width <= 0 or height <= 0 or duration <= 0:
        return False, f"metadata video tidak lengkap ({width}x{height}, {duration:.1f}s)"

    is_orientation_ok = (height >= width) if allow_square else (height > width)
    if not is_orientation_ok:
        return False, f"video melintang {width}x{height} (bukan Short)"

    if duration > max_seconds:
        return False, f"durasi {duration:.1f}s melebihi had {max_seconds:.0f}s"

    return True, f"Short disahkan ({width}x{height}, {duration:.1f}s)"


def _build_caption_from_metadata(metadata: dict) -> str:
    """Gabungkan TITLE + DESCRIPTION dari parse_metadata_txt tanpa label YouTube."""
    title_text = (metadata.get("title") or "").strip()
    desc_text = (metadata.get("description") or "").strip()

    if title_text and desc_text and desc_text.lower().startswith(title_text.lower()):
        return desc_text

    parts = [p for p in (title_text, desc_text) if p]
    return "\n\n".join(parts).strip()


def _extract_meta_caption(raw_text: str) -> tuple[str, bool]:
    """Sandaran parser jika fungsi dipanggil tanpa dict metadata."""
    lines = raw_text.splitlines()
    title_lines: list[str] = []
    desc_lines: list[str] = []
    has_header = False
    section = None

    for line in lines:
        match = _HEADER_RE.match(line)
        if match:
            has_header = True
            key = match.group(1).upper()
            val = match.group(2).strip()
            if key in ("TITLE", "TAJUK"):
                section = "title"
                if val:
                    title_lines.append(val)
            elif key in ("DESCRIPTION", "DESKRIPSI", "PENERANGAN"):
                section = "description"
                if val:
                    desc_lines.append(val)
            else:
                section = "other"
            continue

        if section == "title":
            title_lines.append(line)
        elif section == "description":
            desc_lines.append(line)

    if not has_header:
        return raw_text.strip(), False

    caption = _build_caption_from_metadata(
        {
            "title": "\n".join(title_lines),
            "description": "\n".join(desc_lines),
        }
    )
    return caption, True


def _move_drive_file(
    service,
    file_id: str,
    source_folder_id: str,
    dest_folder_id: str,
    new_name: str | None = None,
) -> None:
    body = {"name": new_name} if new_name else {}
    service.files().update(
        fileId=file_id,
        body=body,
        addParents=dest_folder_id,
        removeParents=source_folder_id,
        fields="id, name, parents",
        supportsAllDrives=True,
    ).execute()


def route_short_to_meta_queue(
    drive_service,
    local_video_path: str | Path,
    media_file_id: str,
    media_name: str,
    txt_file_id: str,
    txt_name: str,
    raw_txt_content: str,
    yt_queue_folder_id: str,
    yt_posted_folder_id: str | None = None,
    metadata: dict | None = None,
    meta_queue_folder_id: str | None = None,
    add_date_prefix: bool = True,
) -> dict:
    """
    Semak sama ada video yang baru naik ke YouTube ialah Short berformat .mp4.
    Jika ya, cipta kapsyen .txt bersih di Meta-Queue terlebih dahulu, pindahkan .mp4
    ke Meta-Queue, dan pindahkan .txt metadata asal ke folder Uploaded YouTube.
    """
    target_meta_id = (
        meta_queue_folder_id or os.getenv("META_QUEUE_FOLDER_ID") or ""
    ).strip()
    if not target_meta_id:
        return {
            "routed_to_meta": False,
            "video_moved": False,
            "txt_moved": False,
            "reason": "META_QUEUE_FOLDER_ID belum ditetapkan (kekal aliran YouTube biasa)",
        }

    if target_meta_id in (yt_queue_folder_id, yt_posted_folder_id):
        return {
            "routed_to_meta": False,
            "video_moved": False,
            "txt_moved": False,
            "reason": "META_QUEUE_FOLDER_ID sama dengan folder YouTube (dilangkau untuk elak gelung)",
        }

    media_path = Path(media_name)
    if media_path.suffix.lower() != ".mp4":
        return {
            "routed_to_meta": False,
            "video_moved": False,
            "txt_moved": False,
            "reason": f"format '{media_path.suffix}' belum disokong oleh meta-autopost (hanya .mp4)",
        }

    is_short, reason = is_youtube_short(Path(local_video_path))
    if not is_short:
        return {
            "routed_to_meta": False,
            "video_moved": False,
            "txt_moved": False,
            "reason": reason,
        }

    if metadata is not None:
        clean_caption = _build_caption_from_metadata(metadata)
        use_cleaned_copy = True
    else:
        clean_caption, use_cleaned_copy = _extract_meta_caption(raw_txt_content)

    if not clean_caption:
        return {
            "routed_to_meta": False,
            "video_moved": False,
            "txt_moved": False,
            "reason": "kapsyen bersih kosong (kekal di folder Uploaded YouTube)",
        }

    if add_date_prefix:
        stamp = datetime.now(MYT).strftime("%Y%m%d_%H%M")
        new_stem = f"yt_{stamp}_{media_path.stem}"
    else:
        new_stem = media_path.stem

    new_media_name = f"{new_stem}.mp4"
    new_txt_name = f"{new_stem}.txt"

    created_txt_id = None
    video_moved = False
    txt_moved = False

    if use_cleaned_copy:
        # 1. Cipta kapsyen bersih di Meta-Queue dulu (selamat kalau akses gagal)
        media = MediaInMemoryUpload(
            clean_caption.encode("utf-8"),
            mimetype="text/plain",
            resumable=False,
        )
        created_txt = (
            drive_service.files()
            .create(
                body={
                    "name": new_txt_name,
                    "parents": [target_meta_id],
                    "mimeType": "text/plain",
                },
                media_body=media,
                fields="id, name",
                supportsAllDrives=True,
            )
            .execute()
        )
        created_txt_id = created_txt["id"]
        print(f"[MetaRoute] Kapsyen bersih dicipta di Meta-Queue: {new_txt_name}")

        # 2. Pindahkan .mp4 ke Meta-Queue (jika gagal, padam semula .txt tadi)
        try:
            _move_drive_file(
                drive_service,
                media_file_id,
                yt_queue_folder_id,
                target_meta_id,
                new_name=new_media_name,
            )
            video_moved = True
            print(
                f"[MetaRoute] Video Short dipindahkan ke Meta-Queue: "
                f"{new_media_name} ({reason})"
            )
        except Exception:
            if created_txt_id:
                try:
                    drive_service.files().delete(
                        fileId=created_txt_id,
                        supportsAllDrives=True,
                    ).execute()
                    print(f"[MetaRoute] Rollback: padam {new_txt_name} dari Meta-Queue.")
                except Exception as del_exc:
                    print(
                        f"[MetaRoute] Amaran: gagal padam {new_txt_name} masa rollback ({del_exc})."
                    )
            raise

        # 3. Simpan fail metadata YouTube asal ke folder Uploaded YouTube
        if yt_posted_folder_id and yt_posted_folder_id != yt_queue_folder_id:
            try:
                _move_drive_file(
                    drive_service,
                    txt_file_id,
                    yt_queue_folder_id,
                    yt_posted_folder_id,
                )
                txt_moved = True
                print(
                    f"[MetaRoute] Fail metadata asal dipindahkan ke Uploaded: {txt_name}"
                )
            except Exception as move_exc:
                print(
                    f"[MetaRoute] Amaran: gagal pindah {txt_name} ke Uploaded ({move_exc})."
                )
    else:
        _move_drive_file(
            drive_service,
            media_file_id,
            yt_queue_folder_id,
            target_meta_id,
            new_name=new_media_name,
        )
        video_moved = True
        try:
            _move_drive_file(
                drive_service,
                txt_file_id,
                yt_queue_folder_id,
                target_meta_id,
                new_name=new_txt_name,
            )
            txt_moved = True
            print(
                f"[MetaRoute] Fail Short + .txt dipindahkan terus ke Meta-Queue: "
                f"{new_media_name}"
            )
        except Exception as move_exc:
            print(
                f"[MetaRoute] Amaran: video sudah di Meta-Queue tetapi gagal pindah "
                f"{txt_name} ({move_exc})."
            )

    return {
        "routed_to_meta": True,
        "video_moved": video_moved,
        "txt_moved": txt_moved,
        "reason": reason,
        "media_name": new_media_name,
        "txt_name": new_txt_name,
        "caption_cleaned": use_cleaned_copy,
    }
