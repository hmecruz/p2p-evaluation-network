import requests

SUPERNODE_STATS_URL = "http://localhost:6000/stats"

def get_stats():
    print(f"Fetching SuperNode statistics at {SUPERNODE_STATS_URL} ...")
    resp = requests.get(SUPERNODE_STATS_URL)
    if resp.status_code == 200:
        try:
            data = resp.json()
            print("Statistics:", data)
            return data
        except Exception:
            print("Non-JSON response:", resp.text)
    else:
        print(f"Status {resp.status_code}, response: {resp.text}")
    return None

if __name__ == "__main__":
    stats = get_stats()
    if stats:
        print("Final statistics:", stats)
    else:
        print("No statistics received (may not be ready yet).")