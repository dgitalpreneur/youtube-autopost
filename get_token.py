from google_auth_oauthlib.flow import InstalledAppFlow

# Skop untuk muat naik YouTube dan urus fail Google Drive
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/drive"
]

def main():
    flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
    # prompt='consent' memastikan Google sentiasa memulangkan Refresh Token
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")

    print("\n=== SALIN NILAI DI BAWAH KE GITHUB SECRETS ===")
    print(f"YT_CLIENT_ID     : {creds.client_id}")
    print(f"YT_CLIENT_SECRET : {creds.client_secret}")
    print(f"YT_REFRESH_TOKEN : {creds.refresh_token}")
    print("==============================================\n")

if __name__ == "__main__":
    main()
