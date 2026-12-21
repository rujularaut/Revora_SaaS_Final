import urllib.request
import json

def test_endpoints():
    endpoints = ["/health", "/auth/signup-status"]
    base_url = "http://127.0.0.1:8000/api/v1"

    for ep in endpoints:
        url = f"{base_url}{ep}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Revora-Verifier"})
            with urllib.request.urlopen(req, timeout=5) as response:
                status = response.getcode()
                body = json.loads(response.read().decode("utf-8"))
                print(f"[SUCCESS] {ep} => Status {status} | Result count: {len(body) if isinstance(body, list) else 'OK'}")
        except Exception as e:
            print(f"[ERROR] {ep} => {e}")

if __name__ == "__main__":
    test_endpoints()
