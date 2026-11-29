
from src.drive_connector import list_source_files


def main():
    try:
        files = list_source_files()

        if not files:
            print("Connection successful, but no supported files were found.")
            return

        print(f"\nFound {len(files)} supported file(s):\n")

        for file in files:
            print(f"Name: {file['name']}")
            print(f"File ID: {file['id']}")
            print(f"Type: {file['mimeType']}")
            print(f"Last modified: {file.get('modifiedTime', 'Unknown')}")
            print("-" * 50)

    except Exception as error:
        print("\nGoogle Drive connection failed.")
        print(f"Error: {error}")


if __name__ == "__main__":
    main()
