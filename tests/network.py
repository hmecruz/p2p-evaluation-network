import requests

API_URL = "http://localhost:6000/network"

def get_network():
    print(f"Fetching network topology from {API_URL} ...")
    resp = requests.get(API_URL)
    print(f"Status Code: {resp.status_code}")
    try:
        data = resp.json()
        print("Network Topology:", data)
        return data
    except Exception:
        print("Raw Response:", resp.text)
        return None

if __name__ == "__main__":
    network = get_network()
    if network:
        print("Network endpoint test successful.")
    else:
        print("Failed to fetch network topology.")