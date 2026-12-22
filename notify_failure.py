from email.message import EmailMessage
import json
import os
from pathlib import Path
import smtplib
import socket
import sys
import urllib.error
import urllib.request

# Paksa sambungan IPv4 (elak ralat IPv6 pada runner ubuntu-latest)
_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    return _orig_getaddrinfo(host, port, socket.AF_INET, type, proto, flags)


socket.getaddrinfo = _ipv4_getaddrinfo

_LABEL_MAP = {
    "youtube": "YouTube",
    "yt": "YT",
    "meta": "Meta",
    "fb": "FB",
    "ig": "IG",
    "api": "API",
}


def _get_app_label() -> str:
    """Bina label mesra baca daripada ALERT_APP_NAME atau nama repo GitHub."""
    custom = (os.getenv("ALERT_APP_NAME") or "").strip()
    if custom:
        return custom

    repo_full = (os.getenv("GITHUB_REPOSITORY") or "").strip()
    repo_name = repo_full.split("/")[-1] if repo_full else ""
    if not repo_name:
        return "Autopost"

    words = [
        _LABEL_MAP.get(part.lower(), part.capitalize())
        for part in repo_name.replace("_", "-").split("-")
        if part
    ]
    return " ".join(words) or "Autopost"


def _build_context_lines() -> list[str]:
    """Paparkan butiran teknikal bagi pemboleh ubah yang benar-benar wujud sahaja."""
    details: list[str] = []
    target = (os.getenv("POST_TARGET") or "").strip()
    fb_video_mode = (os.getenv("FB_VIDEO_MODE") or "").strip()
    dry_run = (os.getenv("DRY_RUN") or "").strip()
    short_max = (os.getenv("META_SHORT_MAX_SECONDS") or "").strip()

    if target:
        details.append(f"Sasaran: {target}")
    if fb_video_mode:
        details.append(f"Mod video FB: {fb_video_mode}")
    if dry_run:
        details.append(f"dry_run: {dry_run}")
    if short_max:
        details.append(f"Had Short ke Meta: {short_max}s")

    return details


def _extract_error_snippet(log_path: Path, max_chars: int = 1800) -> str:
    if not log_path.is_file():
        return (
            "Tiada fail log skrip ditemui "
            "(ralat mungkin berlaku sebelum skrip bermula, contohnya masa pasang pakej)."
        )

    text = log_path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return "Fail log kosong."

    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    snippet = "\n".join(lines[-20:])
    if len(snippet) > max_chars:
        snippet = "...\n" + snippet[-max_chars:]
    return snippet


def _build_message(is_test: bool) -> tuple[str, str]:
    app_label = _get_app_label()
    repo = (os.getenv("GITHUB_REPOSITORY") or "autopost").strip()
    workflow = (os.getenv("GITHUB_WORKFLOW") or app_label).strip()
    run_id = (os.getenv("GITHUB_RUN_ID") or "").strip()
    server_url = (os.getenv("GITHUB_SERVER_URL") or "https://github.com").rstrip("/")
    log_file = (os.getenv("ALERT_LOG_FILE") or "autopost_run.log").strip()

    if run_id and "/" in repo:
        run_url = f"{server_url}/{repo}/actions/runs/{run_id}"
    elif "/" in repo:
        run_url = f"{server_url}/{repo}/actions"
    else:
        run_url = server_url

    if is_test:
        subject = f"[UJIAN] Notifikasi {app_label} Berfungsi"
        body = (
            f"{subject}\n\n"
            f"Repo: {repo}\n"
            f"Workflow: {workflow}\n"
            f"Saluran notifikasi berjaya disambungkan ke GitHub Actions.\n\n"
            f"Pautan larian:\n{run_url}"
        )
        return subject, body

    subject = f"[GAGAL] Larian {app_label} Perlukan Semakan"
    details = _build_context_lines()
    detail_block = f"{' | '.join(details)}\n" if details else ""
    snippet = _extract_error_snippet(Path(log_file))

    body = (
        f"{subject}\n\n"
        f"Repo: {repo}\n"
        f"Workflow: {workflow}\n"
        f"{detail_block}\n"
        f"Ringkasan log terakhir:\n{snippet}\n\n"
        f"Buka log penuh:\n{run_url}"
    )
    return subject, body


def _send_telegram(message: str) -> bool:
    bot_token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    if not bot_token or not chat_id:
        print("Langkau Telegram: TELEGRAM_BOT_TOKEN atau TELEGRAM_CHAT_ID belum diisi.")
        return False

    # Kekalkan mesej di bawah had 4096 aksara Telegram
    if len(message) > 4000:
        message = message[:3990] + "\n..."

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = json.dumps(
        {
            "chat_id": chat_id,
            "text": message,
            "disable_web_page_preview": True,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            if res.status >= 300:
                raise RuntimeError(f"Telegram HTTP {res.status}")
    except urllib.error.HTTPError as exc:
        # Elak cetak URL penuh supaya bot token tidak masuk ke log
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Telegram gagal ({exc.code}): {detail}") from None

    print("Berjaya hantar notifikasi Telegram.")
    return True


def _send_email(subject: str, message: str) -> bool:
    smtp_user = (os.getenv("ALERT_EMAIL_USER") or "").strip()
    smtp_pass = (os.getenv("ALERT_EMAIL_APP_PASSWORD") or "").replace(" ", "").strip()
    smtp_to = (os.getenv("ALERT_EMAIL_TO") or smtp_user).strip()
    smtp_host = (os.getenv("ALERT_SMTP_HOST") or "smtp.gmail.com").strip()
    smtp_port = int((os.getenv("ALERT_SMTP_PORT") or "465").strip())

    if not smtp_user or not smtp_pass or not smtp_to:
        print("Langkau emel: ALERT_EMAIL_USER atau ALERT_EMAIL_APP_PASSWORD belum diisi.")
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = smtp_to
    msg.set_content(message)

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=30) as server:
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)

    print("Berjaya hantar notifikasi emel.")
    return True


def main() -> None:
    is_test = "--test" in sys.argv
    subject, body = _build_message(is_test=is_test)

    sent_any = False
    errors: list[str] = []

    for label, sender in (
        ("Telegram", lambda: _send_telegram(body)),
        ("Emel", lambda: _send_email(subject, body)),
    ):
        try:
            if sender():
                sent_any = True
        except Exception as exc:
            err_msg = f"[{label}] {exc}"
            print(err_msg, file=sys.stderr)
            errors.append(err_msg)

    if errors:
        sys.exit(1)

    if is_test and not sent_any:
        print(
            "Ujian gagal: tiada saluran notifikasi ditetapkan. "
            "Sila isi secret Telegram atau emel di GitHub terlebih dahulu.",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
