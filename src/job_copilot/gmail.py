"""Gmail, for one purpose: creating a draft. This module has no code that sends mail."""

from __future__ import annotations

import base64
import os
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path
from typing import Protocol

from .config import Settings
from .errors import CopilotError

# The narrowest scope that allows drafts.create. Google offers no drafts-only scope.
SCOPES = ["https://www.googleapis.com/auth/gmail.compose"]


class DraftBox(Protocol):
    def create(self, message: EmailMessage) -> str:
        """Save a draft and return its id."""


def build_message(to: str | None, subject: str, body: str) -> EmailMessage:
    message = EmailMessage()
    if to:
        address = parseaddr(to)[1]
        if address != to.strip() or address.count("@") != 1 or any(c in to for c in "\r\n,;"):
            raise CopilotError(f"'{to}' is not a single email address.")
        message["To"] = address
    message["Subject"] = " ".join(subject.split())
    message.set_content(body)
    return message


class GmailDraftBox:
    def __init__(self, settings: Settings, interactive: bool):
        self.settings, self.interactive = settings, interactive

    def create(self, message: EmailMessage) -> str:
        from google.auth.exceptions import TransportError
        from googleapiclient.discovery import build
        from googleapiclient.errors import HttpError

        creds = credentials(self.settings, self.interactive)
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        try:
            service = build("gmail", "v1", credentials=creds, cache_discovery=False)
            draft = (
                service.users()
                .drafts()
                .create(userId="me", body={"message": {"raw": raw}})
                .execute()
            )
        except HttpError as err:
            raise CopilotError(f"Gmail refused the draft: {err.reason}") from err
        except (TransportError, OSError) as err:
            raise CopilotError(f"Could not reach Gmail: {err}") from err
        return draft["id"]


def credentials(settings: Settings, interactive: bool):
    """Saved token, refreshed if needed; otherwise a browser sign-in when that is possible."""
    from google.auth.exceptions import RefreshError, TransportError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if settings.token_path.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(settings.token_path), SCOPES)
        except ValueError:
            creds = None  # damaged file: sign in again
    if creds and creds.valid:
        return creds
    if creds and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save(settings.token_path, creds.to_json())
            return creds
        except RefreshError:
            pass  # revoked or expired: sign in again
        except TransportError as err:
            raise CopilotError(f"Could not reach Google: {err}") from err
    if not interactive:
        raise CopilotError("Gmail is not connected. Run `copilot gmail-login` in a terminal.")
    if not settings.client_secret_path.exists():
        raise CopilotError(
            f"No Google OAuth client file in {settings.home}. "
            "The README section 'Connect Gmail' shows how to get client_secret.json."
        )
    flow = InstalledAppFlow.from_client_secrets_file(str(settings.client_secret_path), SCOPES)
    creds = flow.run_local_server(port=0)
    _save(settings.token_path, creds.to_json())
    return creds


def _save(path: Path, text: str) -> None:
    """The token grants mailbox access, so only the user may read the file."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(text)
