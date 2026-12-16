import base64
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from backend.core.config import ROOT

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]

CREDENTIALS_FILE = ROOT / "credentials.json"
TOKEN_FILE = ROOT / "token.json"


def get_credentials(interactive=False):
    creds = None

    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(
            str(TOKEN_FILE), SCOPES
        )

    if creds and creds.valid:
        return creds

    if creds and creds.refresh_token:
        try:
            creds.refresh(Request())
            TOKEN_FILE.write_text(creds.to_json())
            return creds
        except Exception:
            if not interactive:
                raise

    if not interactive:
        raise RuntimeError("Gmail authorization required")

    flow = InstalledAppFlow.from_client_secrets_file(
        str(CREDENTIALS_FILE), SCOPES
    )

    creds = flow.run_local_server(port=0)

    TOKEN_FILE.write_text(creds.to_json())

    return creds



from contextlib import contextmanager
import socket
import urllib3.util.connection
from google.auth.transport.requests import AuthorizedSession


@contextmanager
def ipv4_only():
    original = urllib3.util.connection.allowed_gai_family

    urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET

    try:
        yield
    finally:
        urllib3.util.connection.allowed_gai_family = original


def get_gmail_service():
    with ipv4_only():
        return AuthorizedSession(get_credentials())


def send_email(service, message):
    raw_message = base64.urlsafe_b64encode(
        message.as_bytes()
    ).decode("utf-8")

    with ipv4_only():
        response = service.post(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            json={"raw": raw_message},
            timeout=30
        )

        response.raise_for_status()

        return response.json()


if __name__ == "__main__":
    get_credentials(interactive=True)
    print("Gmail OAuth authentication successful.")