
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from config.settings import (
    SERVICE_ACCOUNT_PATH,
    GOOGLE_SCOPES,
    DRIVE_FOLDER_ID,
)


def get_drive_service():
    """Create an authenticated, read-only Google Drive connection."""

    credentials = Credentials.from_service_account_file(
        str(SERVICE_ACCOUNT_PATH),
        scopes=GOOGLE_SCOPES,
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
