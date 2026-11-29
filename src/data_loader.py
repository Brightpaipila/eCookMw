
from pathlib import Path
from io import FileIO

from googleapiclient.http import MediaIoBaseDownload

from src.drive_connector import get_drive_service
from config.settings import DRIVE_FOLDER_ID


RAW_DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"


def download_source_file(file_id, file_name):
    """Download an Excel file from Google Drive."""

    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)

    # Keep the download inside data/raw.
    safe_name = Path(file_name).name
    destination = RAW_DATA_DIR / safe_name

    service = get_drive_service()

    request = service.files().get_media(
        fileId=file_id,
        supportsAllDrives=True,
    )

    try:
        with FileIO(destination, "wb") as file_handle:
            downloader = MediaIoBaseDownload(file_handle, request)

            done = False
            while not done:
                status, done = downloader.next_chunk()

                if status:
                    print(
                        f"Download progress: "
                        f"{int(status.progress() * 100)}%"
                    )

        print(f"Download completed: {destination}")
        return destination

    except Exception:
        if destination.exists():
            destination.unlink()
        raise


def download_latest_source():
    """Find the source workbook and download it."""

    service = get_drive_service()

    response = service.files().list(
        q=(
            f"'{DRIVE_FOLDER_ID}' in parents "
            "and trashed = false "
            "and name = 'MW_Deal_Order_Received.xlsx'"
        ),
        pageSize=10,
        fields="files(id,name,mimeType,modifiedTime)",
        orderBy="modifiedTime desc",
        supportsAllDrives=True,
        includeItemsFromAllDrives=True,
    ).execute()

    files = response.get("files", [])

    if not files:
        raise FileNotFoundError(
            "MW_Deal_Order_Received.xlsx was not found in the source folder."
        )

    source = files[0]

    if source["mimeType"] != (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    ):
        raise ValueError("The source file is not an XLSX workbook.")

    return download_source_file(source["id"], source["name"])
