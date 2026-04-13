"""Generate a single hero-side main image for review."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from services.image_compose import compose_hero_side_layout
from services.rembg_service import RembgService

SCENE_DIR = r"C:\Users\Administrator\Pictures\主图"
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")

scene_files = sorted([
    os.path.join(SCENE_DIR, f) for f in os.listdir(SCENE_DIR) if f.endswith(".png")
])

print(f"Found {len(scene_files)} scene images")

# Read all scene bytes
scene_bytes_list = []
for f in scene_files:
    with open(f, "rb") as fp:
        scene_bytes_list.append(fp.read())

# rembg
print("Running rembg...")
rembg_svc = RembgService()
person_images = []
for i, sb in enumerate(scene_bytes_list):
    print(f"  rembg {i+1}/{len(scene_bytes_list)}...")
    person_images.append(rembg_svc.remove_background(sb))

# Generate 1 image: hero=0, mirror=False
print("Composing 1 main image (hero=0, mirror=False)...")
result = compose_hero_side_layout(
    scene_images=scene_bytes_list,
    person_images=person_images,
    size=(1600, 1600),
    hero_index=0,
    mirror=False,
)
out_path = os.path.join(OUTPUT_DIR, "review_hero.jpg")
with open(out_path, "wb") as fp:
    fp.write(result)
print(f"Saved: {out_path}")
print("Done! Please review this image.")
