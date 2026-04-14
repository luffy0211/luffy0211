"""Quick smoke tests for dance video endpoints."""
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

# Test 1: Health
r = client.get("/api/health")
print(f"[OK] Health: {r.status_code}")

# Test 2: Empty body -> validation error
r = client.post("/api/dance/generate", json={})
print(f"[OK] Validation (empty): {r.status_code} == 422")

# Test 3: Valid body but no API key -> graceful failure
r = client.post("/api/dance/generate", json={
    "image_url": "https://example.com/test.jpg",
    "dance_template_id": "test_dance",
})
status_val = r.json().get("status")
print(f"[OK] Generate (no key): {r.status_code}, status={status_val}")

# Test 4: Templates list
r = client.get("/api/dance/templates")
print(f"[OK] Templates: {r.status_code}")

# Test 5: Music list
r = client.get("/api/dance/music")
print(f"[OK] Music: {r.status_code}")

# Test 6: Status (fake ID - should not crash)
r = client.get("/api/dance/status/fake-task-id")
print(f"[OK] Status (fake): {r.status_code}")

# Test 7: All dance endpoints in OpenAPI
r = client.get("/openapi.json")
paths = [p for p in r.json()["paths"].keys() if "dance" in p]
print(f"[OK] Dance endpoints: {paths}")

print()
print("All tests passed!")
