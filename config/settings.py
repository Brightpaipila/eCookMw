
from pathlib import Path

# --------------------------------------------------
# PROJECT DIRECTORIES
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]

CONFIG_DIR = BASE_DIR / "config"
OUTPUTS_DIR = BASE_DIR / "outputs"

SERVICE_ACCOUNT_PATH = CONFIG_DIR / "service_account.json"

MASTER_DATA_PATH = OUTPUTS_DIR / "MASTER_E_STOVE.xlsx"
CLEAN_DATA_PATH = OUTPUTS_DIR / "eStove_clean_data.xlsx"
KPI_REPORT_PATH = OUTPUTS_DIR / "eStove_kpi_report.xlsx"

# --------------------------------------------------
# GOOGLE DRIVE CONFIGURATION
# --------------------------------------------------

GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
]

# Your Google Drive folder
DRIVE_FOLDER_ID = "1FXBcmVuIxQGhmlKY8sZaPRk4pk3hu8rC"

# Existing source spreadsheet
SOURCE_SPREADSHEET_ID = "1742BFzkm9exJrZnlWKNr80PPSWrgBL8F"

# Supported file extensions
SUPPORTED_EXTENSIONS = [".xlsx", ".xlsm"]

# --------------------------------------------------
# OUTPUT DIRECTORIES
# --------------------------------------------------

def ensure_output_dir() -> None:
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
