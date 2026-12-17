from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive"]
YT_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def run_flow(label, scopes):
    print(f"\n>>> {label}")
    flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", scopes)
    return flow.run_local_server(port=0, access_type="offline", prompt="consent")


def main():
    print("Pilih token yang mahu dijana:")
    print("1 - Google Drive sahaja (guna akaun Gmail utama)")
    print("2 - YouTube sahaja (pilih channel atau Brand Account sasaran)")
    pilihan = input("Masukkan 1 atau 2: ").strip()

    if pilihan == "1":
        creds = run_flow(
            "Log masuk dengan AKAUN GMAIL UTAMA untuk Google Drive",
            DRIVE_SCOPES,
        )
        print("\n=== SALIN KE GITHUB SECRETS ===")
        print(f"GDRIVE_REFRESH_TOKEN : {creds.refresh_token}")
        print(f"YT_CLIENT_ID         : {creds.client_id}")
        print(f"YT_CLIENT_SECRET     : {creds.client_secret}")
        print("===============================\n")

    elif pilihan == "2":
        creds = run_flow(
            "Log masuk dan pilih CHANNEL YOUTUBE / BRAND ACCOUNT yang betul",
            YT_SCOPES,
        )
        try:
            yt = build("youtube", "v3", credentials=creds)
            res = yt.channels().list(part="snippet", mine=True).execute()
            items = res.get("items", [])
            if items:
                print(f"\nChannel disahkan: {items[0]['snippet']['title']}")
        except Exception as e:
            print(f"\nNota: Tidak dapat semak nama channel ({e})")

        print("\n=== SALIN KE GITHUB SECRETS ===")
        print(f"YT_REFRESH_TOKEN     : {creds.refresh_token}")
        print(f"YT_CLIENT_ID         : {creds.client_id}")
        print(f"YT_CLIENT_SECRET     : {creds.client_secret}")
        print("===============================\n")

    else:
        print("Pilihan tidak sah. Jalankan semula dan masukkan 1 atau 2.")


if __name__ == "__main__":
    main()
