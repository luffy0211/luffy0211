"""测试模板应用功能 - 使用端口 8001"""
import requests
import json

BASE_URL = "http://localhost:8001"

def test_apply_template_local():
    """测试应用模板到主图 - 使用本地路径"""
    print("Testing /api/text-template/apply with local paths on port 8001...")

    payload = {
        "main_image_url": "/outputs/024bebcc_hero_1.png",
        "template_url": "/outputs/template_library/variant_07_rose_gold.png",
        "position_x": 0.5,
        "position_y": 0.15,
        "scale": 0.4
    }

    print(f"Payload: {json.dumps(payload, indent=2)}")

    resp = requests.post(
        f"{BASE_URL}/api/text-template/apply",
        json=payload,
        timeout=30
    )

    print(f"Status: {resp.status_code}")
    result = resp.json()
    print(f"Result: {json.dumps(result, indent=2)}")

    if result.get('success'):
        print(f"\nSuccess! Output: {BASE_URL}{result['url']}")
        return True
    else:
        print(f"\nFailed: {result.get('error')}")
        return False

if __name__ == "__main__":
    success = test_apply_template_local()
    exit(0 if success else 1)
