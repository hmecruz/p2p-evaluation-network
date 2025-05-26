import requests

# === CONFIG ===
#API_URL = "http://localhost:5001/evaluation"  # Adjust if different
#API_URL = "http://localhost:6000/evaluation" # SuperNode URL for evaluation submission
API_URL = "http://localhost:6001/evaluation" # Regular Node URL for evaluation submission

ZIP_PATH = "../cd_test_project.zip"     # Replace this with your actual ZIP file path

# === SEND ZIP FILE ===
def submit_zip_evaluation(zip_path):
    with open(zip_path, 'rb') as file:
        files = {'file': ('test_project.zip', file, 'application/zip')}
        response = requests.post(API_URL, files=files)

    print(f"Status Code: {response.status_code}")
    try:
        print("Response JSON:", response.json())
    except Exception:
        print("Raw Response:", response.text)

if __name__ == "__main__":
    submit_zip_evaluation(ZIP_PATH)