"""Quick test: generate hero-side main images from 3 scene PNGs."""
import os
import sys
import random

sys.path.insert(0, os.path.dirname(__file__))

from services.image_compose import compose_hero_side_layout
from services.rembg_service import RembgService

SCENE_DIR = r"C:\Users\Administrator\Pictures\主图"
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "outputs")

scene_files = sorted([
    os.path.join(SCENE_DIR, f) for f in os.listdir(SCENE_DIR) if f.endswith(".png")
])

print(f"Found {len(scene_files)} scene images")

# Read scene bytes
scene_bytes_list = []
for f in scene_files:
    with open(f, "rb") as fp:
        scene_bytes_list.append(fp.read())

# rembg to extract persons
print("Running rembg on each scene image...")
rembg_svc = RembgService()
person_images = []
for i, sb in enumerate(scene_bytes_list):
    print(f"  rembg {i+1}/{len(scene_bytes_list)}...")
    person_images.append(rembg_svc.remove_background(sb))

# Generate 4 main images
print("Composing 4 main images...")
for i in range(4):
    hero_index = i % len(scene_bytes_list)
    mirror = random.random() > 0.5
    result = compose_hero_side_layout(
        scene_images=scene_bytes_list,
        person_images=person_images,
        size=(1600, 1600),
        hero_index=hero_index,
        mirror=mirror,
    )
    out_path = os.path.join(OUTPUT_DIR, f"test_hero_{i+1}.jpg")
    with open(out_path, "wb") as fp:
        fp.write(result)
    print(f"  Saved: {out_path} (mirror={mirror})")

print("Done!")
