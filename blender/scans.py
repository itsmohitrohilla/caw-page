"""Fetches the scanned objects and surfaces the film uses (polyhaven.com, CC0) into film/scans.

python3 blender/scans.py
"""
import json, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "film/scans"
MODELS = "metal_office_desk SchoolChair_01 hanging_industrial_lamp Television_01 television_02 classic_laptop office_notepads stationery_supplies binder_notebook round_spectacles desk_lamp_arm_01 dry_branches_medium_01 stone_fire_pit".split()
SURFACES = "dark_wood wood_table_worn concrete_floor_worn_001 brick_wall_006 grey_plaster_02 dry_ground_rocks".split()


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=120).read()


def save(url, to):
    if to.exists(): return
    to.parent.mkdir(parents=True, exist_ok=True)
    to.write_bytes(get(url))


jobs = []
for name in MODELS:
    file = json.loads(get(f"https://api.polyhaven.com/files/{name}"))["gltf"]["1k"]["gltf"]
    jobs += [(file["url"], OUT / name / f"{name}.gltf")] + [(f["url"], OUT / name / path) for path, f in file["include"].items()]
for name in SURFACES:
    files = json.loads(get(f"https://api.polyhaven.com/files/{name}"))
    jobs += [(files[kind]["2k"]["jpg"]["url"], OUT / name / f"{short}.jpg") for kind, short in (("Diffuse", "color"), ("Rough", "rough"))]
for _, to in jobs: assert to.resolve().is_relative_to(OUT), to
with ThreadPoolExecutor(8) as pool: list(pool.map(lambda job: save(*job), jobs))
print(len(jobs), "files in", OUT)
