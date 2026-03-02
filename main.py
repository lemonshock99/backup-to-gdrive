import io
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
import os.path
import pickle
from datetime import datetime, timedelta, timezone
import os
import zipfile
from datetime import date

# Define the scope (read/write access to Google Drive)
# use full Drive API scope; service accounts also need this
SCOPES = ['https://www.googleapis.com/auth/drive']

def authenticate_google_drive():
    """Authenticates with the Google Drive API.

    This helper can handle two credential types:

    * OAuth client credentials ("installed app") – the usual flow that
      launches a browser and stores a token.pickle file.
    * Service account credentials – if your credentials.json contains
      "type": "service_account" it will create a service account
      credential directly without user interaction.
    """
    creds = None

    # service account check
    if os.path.exists('credentials.json'):
        with open('credentials.json', 'r', encoding='utf-8') as f:
            content = f.read()
        if '"type": "service_account"' in content:
            # use service account credentials
            from google.oauth2 import service_account
            creds = service_account.Credentials.from_service_account_file(
                'credentials.json', scopes=SCOPES)
            return build('drive', 'v3', credentials=creds)

    # The file token.pickle stores the user's access and refresh tokens
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)

    # If there are no valid credentials available, let the user log in.
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(
                'credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        # Save the credentials for the next run
        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)
    return build('drive', 'v3', credentials=creds)

def upload_file_to_drive(service, file_path, folder_id=None, drive_id=None):
    """Uploads a file to Google Drive.

    If `drive_id` is provided, the request will be sent with
    `supportsAllDrives=True` so that the file can be placed in a shared
    drive (formerly Team Drive). Service accounts have no personal storage
    quota, so for automated scripts you either need to:

    * use OAuth credentials for a normal account, or
    * upload into a shared drive and make sure that drive/folder is
      shared with the service account email.

    ``folder_id`` should refer to a folder inside the appropriate drive.
    """
    file_name = os.path.basename(file_path)
    file_metadata = {'name': file_name}
    if folder_id:
        file_metadata['parents'] = [folder_id]  # parent folder ID

    media = MediaFileUpload(file_path, resumable=True)

    request_kwargs = {}
    if drive_id:
        # enable shared-drive support
        request_kwargs['supportsAllDrives'] = True
        request_kwargs['driveId'] = drive_id

    file = service.files().create(
        body=file_metadata,
        media_body=media,
        fields='id',
        **request_kwargs
    ).execute()
    print(f'File "{file_name}" (ID: {file.get("id")}) uploaded.')

def delete_files_older_than(service, days, folder_id):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    cutoff_str = cutoff.isoformat()

    query = (
        f"'{folder_id}' in parents "
        f"and createdTime < '{cutoff_str}' "
        f"and trashed = false"
    )

    results = service.files().list(
        q=query,
        fields="files(id, name, createdTime)",
        supportsAllDrives=True,
        includeItemsFromAllDrives=True
    ).execute()

    for f in results.get('files', []):
        service.files().delete(
            fileId=f['id'],
            supportsAllDrives=True
        ).execute()
        print(f"Deleted: {f['name']}")

def zip_folder(src_folder, output_dir):
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    zip_name = f"{timestamp}.zip"
    # today = date.today().isoformat()  # 2026-03-01
    zip_path = os.path.join(output_dir, f"{zip_name}.zip")

    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(src_folder):
            for file in files:
                full_path = os.path.join(root, file)

                # เก็บ path ภายใน zip ให้สวย
                arcname = os.path.relpath(full_path, src_folder)
                zipf.write(full_path, arcname)

    return zip_path

if __name__ == '__main__':

    source_folder = "test"
    temp_dir = "tmp"

    os.makedirs(temp_dir, exist_ok=True)

    zip_file = zip_folder(source_folder, temp_dir)
    print("Created zip:", zip_file)

    # 1. Authenticate and get the service object
    service = authenticate_google_drive()
    
    # 2. Specify the file to upload and the optional Google Drive folder ID
    local_file_path = zip_file # Replace with your file path
    drive_folder_id = 'FOLDER_ID' # Replace with your folder ID (optional, uploads to root if none)
    
    # 3. Upload the file
    upload_file_to_drive(service, local_file_path, drive_folder_id)
    delete_files_older_than(service, days=30, folder_id=drive_folder_id)

