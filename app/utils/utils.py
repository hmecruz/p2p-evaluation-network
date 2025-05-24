import zipfile
import os
import tempfile

def validate_zip_members(zip_ref: zipfile.ZipFile):
    for member in zip_ref.namelist():
        if ".." in member or member.startswith("/"):
            raise ValueError("ZIP file contains unsafe paths")
        
def zip_directory(source_dir):
    """Create a temporary zip file from a directory and return its path."""
    temp_zip = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    with zipfile.ZipFile(temp_zip, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, _, files in os.walk(source_dir):
            for file in files:
                abs_path = os.path.join(root, file)
                rel_path = os.path.relpath(abs_path, start=source_dir)
                zipf.write(abs_path, arcname=rel_path)
    temp_zip.close()
    return temp_zip.name