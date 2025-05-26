import zipfile
import os
import tempfile

def validate_zip_members(zip_ref: zipfile.ZipFile):
    for member in zip_ref.namelist():
        if ".." in member or member.startswith("/"):
            raise ValueError("ZIP file contains unsafe paths")
        
def zip_directory(project_path: str) -> str:
    """
    Create a zip archive of the given project directory including the root directory name.
    Returns the path to the created zip file.
    """
    base_dir = os.path.basename(project_path.rstrip("/"))
    temp_zip_path = f"/tmp/{base_dir}.zip"

    with zipfile.ZipFile(temp_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(project_path):
            # archive_root is the relative path inside the zip (including the root folder)
            archive_root = os.path.relpath(root, os.path.dirname(project_path))
            for file in files:
                full_path = os.path.join(root, file)
                archive_name = os.path.join(archive_root, file)
                zipf.write(full_path, arcname=archive_name)
    
    return temp_zip_path