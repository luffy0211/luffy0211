#!/usr/bin/env python3
import json
import urllib.request
import urllib.error

api_key = "sk-yn3wTAHzJ1vlAMG2L1ofhMkRtsVWr9jAiKeo06R5ua3zdcPJ"
model = "[官逆C]Nano banana pro(大香蕉)"
url = "https://new.apipudding.com/v1/chat/completions"

payload = {
    "model": model,
    "messages": [{"role": "user", "content": "hello"}],
    "max_tokens": 10
}

data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
req = urllib.request.Request(url, data=data, method="POST")
req.add_header("Authorization", f"Bearer {api_key}")
req.add_header("Content-Type", "application/json; charset=utf-8")

try:
    with urllib.request.urlopen(req, timeout=10) as resp:
        result = json.loads(resp.read().decode('utf-8'))
        print("[OK] API Connection successful")
        print(json.dumps(result, indent=2, ensure_ascii=False))
except urllib.error.HTTPError as e:
    print(f"[ERROR] HTTP {e.code}")
    resp_text = e.read().decode('utf-8')
    print(resp_text)
except Exception as e:
    print(f"[ERROR] {type(e).__name__}: {e}")
