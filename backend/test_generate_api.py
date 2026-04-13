"""测试生成接口返回的 URL"""
import requests
import json

url = "http://localhost:8000/api/text-template/generate"
payload = {
    "template_id": "07_rose_gold",
    "text_lines": ["测试文字"]
}

print("发送请求...")
print(f"URL: {url}")
print(f"Payload: {json.dumps(payload, indent=2, ensure_ascii=False)}")

try:
    print("\n等待响应（最多120秒）...")
    response = requests.post(url, json=payload, timeout=120)
    print(f"\n状态码: {response.status_code}")
    print(f"响应: {json.dumps(response.json(), indent=2, ensure_ascii=False)}")
except Exception as e:
    print(f"错误: {e}")
