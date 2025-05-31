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
    
def get_all():
    """Fetch all evaluations from the SuperNode."""
    url = f"{SUPERNODE_API_URL}"
    print(f"Fetching all evaluations at {url} ...")
    resp = requests.get(url)
    if resp.status_code == 200:
        try:
            data = resp.json()
            return data
        except Exception:
            print("Non-JSON response:", resp.text)
    else:
        print(f"Status {resp.status_code}, response: {resp.text}")
    return None
    
def get_aggregation(evaluation_id):
    """Fetch the aggregation result once (no polling)."""
    url = f"{SUPERNODE_API_URL}/{evaluation_id}"
    print(f"Fetching SuperNode aggregation at {url} ...")
    resp = requests.get(url)
    if resp.status_code == 200:
        try:
            data = resp.json()
            if data and "project_results" in data:
                return data
        except Exception:
            print("Non-JSON response:", resp.text)
    else:
        print(f"Status {resp.status_code}, response: {resp.text}")
    return None

if __name__ == "__main__":
    eval_id = submit_zip_evaluation(ZIP_PATH)
    if eval_id:
        print(f"Evaluation submitted with ID: {eval_id}")
        time.sleep(2)
        data = get_all()
        if data:
            print("All evaluations:", data)
        else:
            print("No evaluations found (may not be ready yet).")
        time.sleep(2)
        results = get_aggregation(eval_id)
        if results:
            print("Final aggregated results:", results)
        else:
            print("No results received (aggregation may not be ready yet).")
    else:
        print("Failed to submit evaluation.")