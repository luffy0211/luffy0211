"""测试模板应用功能"""
import requests
import json

BASE_URL = "http://localhost:8000"

def test_list_templates():
    """测试获取模板列表"""
    print("Testing /api/text-template/list...")
    resp = requests.get(f"{BASE_URL}/api/text-template/list")
    print(f"Status: {resp.status_code}")
    data = resp.json()
    print(f"Found {len(data.get('templates', []))} templates")
    if data.get('templates'):
        print(f"First template: {data['templates'][0]}")
    return data.get('templates', [])

def test_apply_template(templates):
    """测试应用模板到主图"""
    if not templates:
        print("No templates available for testing")
        return

    print("\nTesting /api/text-template/apply...")

    # 使用第一个模板
    template = templates[0]
    template_url = f"{BASE_URL}{template['url']}"

    # 使用一个测试主图（需要确保这个文件存在）
    main_image_url = f"{BASE_URL}/outputs/024bebcc_hero_1.png"

    payload = {
        "main_image_url": main_image_url,
        "template_url": template_url,
        "position_x": 0.5,
        "position_y": 0.15,
        "scale": 0.4
    }

    print(f"Payload: {json.dumps(payload, indent=2)}")

    resp = requests.post(
        f"{BASE_URL}/api/text-template/apply",
        json=payload
    )

    print(f"Status: {resp.status_code}")
    result = resp.json()
    print(f"Result: {json.dumps(result, indent=2)}")

    if result.get('success'):
        print(f"\n✓ Success! Output: {BASE_URL}{result['url']}")
    else:
        print(f"\n✗ Failed: {result.get('error')}")

if __name__ == "__main__":
    templates = test_list_templates()
    test_apply_template(templates)
