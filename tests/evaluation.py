import requests
import time

# === CONFIG ===
#API_URL = "http://localhost:5001/evaluation"  # Adjust if different
#API_URL = "http://localhost:6000/evaluation" # SuperNode URL for evaluation submission
API_URL = "http://localhost:6001/evaluation" # Regular Node URL for evaluation submission
SUPERNODE_API_URL = "http://localhost:6000/evaluation"
ZIP_PATH = "./testing_folder/cd_test_project.zip"     # Replace this with your actual ZIP file path

def submit_zip_evaluation(zip_path):
    with open(zip_path, 'rb') as file:
        files = {'file': ('test_project.zip', file, 'application/zip')}
        response = requests.post(API_URL, files=files)
    print(f"Status Code: {response.status_code}")
    try:
        data = response.json()
        print("Response JSON:", data)
        return data.get("evaluation_id")
    except Exception:
        print("Raw Response:", response.text)
        return None


if __name__ == "__main__":
    eval_id = submit_zip_evaluation(ZIP_PATH)
