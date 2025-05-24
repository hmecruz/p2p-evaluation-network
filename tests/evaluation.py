import requests
import time

API_URL = "http://localhost:5001/evaluation"
RESULT_URL = "http://localhost:5001/evaluation/{}"
ZIP_PATH = "./testing_folder/cd2025-guiao-3-103592-1.zip"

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