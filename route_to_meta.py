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
    r"CATEGORY|VISIBILITY|PRIVACY|PLAYLIST|SCHEDULE)\s*:\s*(.*)$",
    re.IGNORECASE,
)


def _probe_video(video_path: Path) -> tuple[int, int, float] | None:
    """Pulangkan (width, height, duration_sec) selepas ambil kira tag rotation."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        print("[MetaRoute] Amaran: ffprobe tidak ditemui. Semakan dimensi/durasi dilangkau.")
        return None

    cmd = [
        ffprobe,
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        print(f"[MetaRoute] Amaran: ffprobe gagal: {res.stderr.strip()}")
        return None

    data = json.loads(res.stdout or "{}")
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
        max_seconds = float((os.getenv("META_SHORT_MAX_SECONDS") or "180").strip())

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


def _extract_meta_caption(raw_text: str) -> tuple[str, bool]:
    """
    Jika teks mempunyai label rasmi DESCRIPTION/DESKRIPSI/PENERANGAN,
    bina kapsyen bersih untuk FB/IG dan pulangkan (caption, True).
    Jika teks biasa tanpa label itu, pulangkan teks asal (raw_text, False).
    """
    lines = raw_text.splitlines()
    title_lines: list[str] = []
    desc_lines: list[str] = []
    has_desc_header = False
    section = None

    for line in lines:
        match = _HEADER_RE.match(line)
        if match:
            key = match.group(1).upper()
            val = match.group(2).strip()
            if key in ("TITLE", "TAJUK"):
                section = "title"
                if val:
                    title_lines.append(val)
            elif key in ("DESCRIPTION", "DESKRIPSI", "PENERANGAN"):
                section = "description"
                has_desc_header = True
                if val:
                    desc_lines.append(val)
            else:
                section = "other"
            continue

        if section == "title":
            title_lines.append(line)
        elif section == "description":
            desc_lines.append(line)

    if not has_desc_header:
        return raw_text.strip(), False

    title_text = "\n".join(title_lines).strip()
    desc_text = "\n".join(desc_lines).strip()

    if title_text and desc_text and desc_text.lower().startswith(title_text.lower()):
        return desc_text, True

    parts = [p for p in (title_text, desc_text) if p]
    return "\n\n".join(parts).strip(), True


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
    meta_queue_folder_id: str | None = None,
    add_date_prefix: bool = True,
) -> dict:
    """
    Semak sama ada video yang baru naik ke YouTube ialah Short.
    Jika Short dan META_QUEUE_FOLDER_ID diisi, pindahkan .mp4 (serta .txt) ke Meta-Queue.
    Pulangkan dict dengan kekunci 'routed_to_meta' (bool) dan 'reason' (str).
    """
    target_meta_id = (meta_queue_folder_id or os.getenv("META_QUEUE_FOLDER_ID") or "").strip()
    if not target_meta_id:
        return {
            "routed_to_meta": False,
            "reason": "META_QUEUE_FOLDER_ID belum ditetapkan (kekal aliran YouTube biasa)",
        }

    is_short, reason = is_youtube_short(Path(local_video_path))
    if not is_short:
        return {"routed_to_meta": False, "reason": reason}

    media_path = Path(media_name)
    txt_ext = Path(txt_name).suffix or ".txt"
    if add_date_prefix:
        stamp = datetime.now(MYT).strftime("%Y%m%d_%H%M")
        new_stem = f"yt_{stamp}_{media_path.stem}"
    else:
        new_stem = media_path.stem

    new_media_name = f"{new_stem}{media_path.suffix}"
    new_txt_name = f"{new_stem}{txt_ext}"

    # 1. Pindahkan fail video (.mp4) ke Meta-Queue (tiada penduaan storan video)
    _move_drive_file(
        drive_service,
        media_file_id,
        yt_queue_folder_id,
        target_meta_id,
        new_name=new_media_name,
    )
    print(f"[MetaRoute] Video Short dipindahkan ke Meta-Queue: {new_media_name} ({reason})")

    # 2. Uruskan fail kapsyen (.txt)
    clean_caption, was_cleaned = _extract_meta_caption(raw_txt_content)
    if was_cleaned and clean_caption:
        media = MediaInMemoryUpload(
            clean_caption.encode("utf-8"),
            mimetype="text/plain",
            resumable=False,
        )
        drive_service.files().create(
            body={
                "name": new_txt_name,
                "parents": [target_meta_id],
                "mimeType": "text/plain",
            },
            media_body=media,
            fields="id, name",
            supportsAllDrives=True,
        ).execute()
        print(f"[MetaRoute] Kapsyen bersih disimpan di Meta-Queue: {new_txt_name}")

        if yt_posted_folder_id and yt_posted_folder_id != yt_queue_folder_id:
            _move_drive_file(
                drive_service,
                txt_file_id,
                yt_queue_folder_id,
                yt_posted_folder_id,
            )
            print(f"[MetaRoute] Fail metadata YouTube asal disimpan di YT-Posted: {txt_name}")
    else:
        _move_drive_file(
            drive_service,
            txt_file_id,
            yt_queue_folder_id,
            target_meta_id,
            new_name=new_txt_name,
        )
        print(f"[MetaRoute] Fail .txt dipindahkan terus ke Meta-Queue: {new_txt_name}")

    return {
        "routed_to_meta": True,
        "reason": reason,
        "media_name": new_media_name,
        "txt_name": new_txt_name,
        "caption_cleaned": was_cleaned,
    }
