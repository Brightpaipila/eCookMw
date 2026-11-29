
from pathlib import Path

import streamlit as st
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

from config.settings import (
    SERVICE_ACCOUNT_PATH,
    GOOGLE_SCOPES,
    DRIVE_FOLDER_ID,
)


def get_drive_service():
    """
    Create an authenticated, read-only Google Drive connection.

    Supports:
    1. Local development using config/service_account.json
    2. Streamlit Cloud using st.secrets
    """

    credentials = None

    # Option 1: Streamlit secrets (Streamlit Cloud or local secrets.toml)
    try:
        if "gcp_service_account" in st.secrets:
            service_account_info = dict(
                st.secrets["gcp_service_account"]
            )

            credentials = Credentials.from_service_account_info(
                service_account_info,
                scopes=GOOGLE_SCOPES,
            )
    except Exception:
        credentials = None

    # Option 2: Local JSON credentials
    if credentials is None:
        credentials_path = Path(SERVICE_ACCOUNT_PATH)

        if credentials_path.exists():
            credentials = Credentials.from_service_account_file(
                str(credentials_path),
                scopes=GOOGLE_SCOPES,
            )

    if credentials is None:
        raise FileNotFoundError(
            "Google Drive credentials are not configured. "
            "Add [gcp_service_account] to .streamlit/secrets.toml "
            "or provide config/service_account.json."
        )

    service = build(
        "drive",
        "v3",
        credentials=credentials,
        cache_discovery=False,
    )

    return service


def list_source_files():
    """List supported Excel files and Google Sheets in the source folder."""

    service = get_drive_service()

    supported_mime_types = [
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel.sheet.macroEnabled.12",
        "application/vnd.google-apps.spreadsheet",
    ]

    mime_query = " or ".join(
        [f"mimeType='{mime}'" for mime in supported_mime_types]
    )

    query = (
        f"'{DRIVE_FOLDER_ID}' in parents "
        f"and trashed = false "
        f"and ({mime_query})"
    )

    files = []
    page_token = None

    while True:
        response = service.files().list(
            q=query,
            pageSize=100,
            pageToken=page_token,
            fields=(
                "nextPageToken,"
                "files(id,name,mimeType,modifiedTime,size,webViewLink)"
            ),
            orderBy="modifiedTime desc",
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        ).execute()

        files.extend(response.get("files", []))
        page_token = response.get("nextPageToken")

        if not page_token:
            break

    return files
