"""One-time setup: sign in to Google and print a Gmail refresh token.

Usage: python get_token.py <credentials.json>

The token is printed to the screen only. It is never written to disk.
Copy it into the GitHub secret GMAIL_REFRESH_TOKEN.
"""
import json
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python get_token.py <credentials.json>")
    path = sys.argv[1]
    try:
        with open(path) as f:
            config = json.load(f)
    except (OSError, ValueError) as err:
        sys.exit(f"Could not read {path}: {err}")
    if "installed" not in config:
        sys.exit("This is not a Desktop app credentials file. In Google Cloud, "
                 "create an OAuth client of type 'Desktop app' and download it.")

    flow = InstalledAppFlow.from_client_config(config, SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent")
    if not creds.refresh_token:
        sys.exit("Google did not return a refresh token. Run this again.")
    print("\nGMAIL_REFRESH_TOKEN (copy the line below, then close this window):\n")
    print(creds.refresh_token)


if __name__ == "__main__":
    main()
