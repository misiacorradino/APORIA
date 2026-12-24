
import csv
import math
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from PIL import Image
from mlx_vlm import load
from mlx_vlm.generate import stream_generate
from mlx_vlm.prompt_utils import apply_chat_template
from mlx_vlm.utils import load_config


# =====================================
# 1. EXPERIMENT SETTINGS
# =====================================

MODEL = "mlx-community/Qwen3-VL-4B-Instruct-4bit"

GPX_FILE = Path("route.gpx")
PHOTO_FOLDER = Path("photos")
OUTPUT_FOLDER = Path("walk_results")

LOCAL_TIMEZONE = ZoneInfo("Europe/Amsterdam")

# PROVISIONAL SETTINGS — YOU CAN CHANGE THESE
MAX_TOKENS = 220
TEMPERATURE = 1.0

# PROVISIONAL NARRATION INSTRUCTIONS
NARRATION_RULE = """
Narrate my walk
Use the photograph and the recorded movement
information as your sources.

write the sory in prose

You may interpret the observations, but do not
present invented events as recorded facts.

"""

OUTPUT_FOLDER.mkdir(exist_ok=True)


# =====================================
# 2. CALCULATE DISTANCES
# =====================================

def distance_m(lat1, lon1, lat2, lon2):
    radius = 6371000

    p1 = math.radians(lat1)
    p2 = math.radians(lat2)

    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)

    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1)
        * math.cos(p2)
        * math.sin(dl / 2) ** 2
    )

    return 2 * radius * math.asin(
        min(1, math.sqrt(a))
    )


# =====================================
# 3. READ GEO TRACKER DATA
# =====================================

def read_gpx(path):
    if not path.exists():
        raise FileNotFoundError(
            "Missing route.gpx in AI-Walk."
        )

    root = ET.parse(path).getroot()
    points = []

    for element in root.iter():
        if element.tag.split("}")[-1] != "trkpt":
            continue

        timestamp = None

        for child in element:
            if child.tag.split("}")[-1] == "time":
                timestamp = child.text
                break

        if not timestamp:
            continue

        dt = datetime.fromisoformat(
            timestamp.replace("Z", "+00:00")
        )

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        points.append({
            "time": dt.astimezone(timezone.utc),
            "latitude": float(element.attrib["lat"]),
            "longitude": float(element.attrib["lon"]),
        })

    points.sort(key=lambda p: p["time"])

    if not points:
        raise ValueError("No timed GPX points found.")

    total_distance = 0

    for i, point in enumerate(points):
        if i == 0:
            point["distance_m"] = 0
            point["speed_kmh"] = None
            continue

        previous = points[i - 1]

        step_distance = distance_m(
            previous["latitude"],
            previous["longitude"],
            point["latitude"],
            point["longitude"]
        )

        seconds = (
            point["time"] - previous["time"]
        ).total_seconds()

        total_distance += step_distance

        point["distance_m"] = total_distance

        point["speed_kmh"] = (
            step_distance / seconds * 3.6
            if seconds > 0 else None
        )

    return points


# =====================================
# 4. READ PHOTO CAPTURE TIMES
# =====================================

def get_photo_time(path):
    with Image.open(path) as image:
        exif = image.getexif()

        details = exif.get_ifd(34665)

        date = (
            details.get(36867)
            or exif.get(306)
        )

    if not date:
        raise ValueError(
            f"No capture timestamp in {path.name}"
        )

    local_time = datetime.strptime(
        str(date),
        "%Y:%m:%d %H:%M:%S"
    ).replace(tzinfo=LOCAL_TIMEZONE)

    return local_time


# =====================================
# 5. MATCH PHOTOS TO THE GPS TRACK
# =====================================

def build_observations(points):
    photographs = sorted(
        p for p in PHOTO_FOLDER.iterdir()
        if p.suffix.lower() in [".jpg", ".jpeg"]
    )

    if not photographs:
        raise ValueError("No JPEG photos found.")

    start_time = points[0]["time"]
    observations = []

    for photo in photographs:
        local_time = get_photo_time(photo)

        utc_time = local_time.astimezone(
            timezone.utc
        )

        closest = min(
            points,
            key=lambda p: abs(
                (p["time"] - utc_time).total_seconds()
            )
        )

        elapsed = (
            utc_time - start_time
        ).total_seconds()

        gap = abs(
            (closest["time"] - utc_time).total_seconds()
        )

        if gap > 60:
            print(
                f"WARNING: {photo.name} is "
                f"{gap:.1f} seconds from a GPS point."
            )

        observations.append({
            "photo": photo,
            "time": local_time,
            "elapsed_seconds": round(elapsed),
            "latitude": closest["latitude"],
            "longitude": closest["longitude"],
            "distance_m": closest["distance_m"],
            "speed_kmh": closest["speed_kmh"],
            "gps_gap_seconds": gap
        })

    observations.sort(key=lambda o: o["time"])

    return observations


# =====================================
# 6. PREPARE THE WALK
# =====================================

points = read_gpx(GPX_FILE)
observations = build_observations(points)

duration = (
    points[-1]["time"] - points[0]["time"]
).total_seconds()

print("\nWALK INFORMATION")
print("----------------------")
print("GPS points:", len(points))
print("Photographs:", len(observations))
print("Duration:", round(duration), "seconds")
print(
    "GPS path distance:",
    round(points[-1]["distance_m"]), "metres"
)

for obs in observations:
    print(
        obs["photo"].name,
        obs["time"].strftime("%H:%M:%S")
    )


# =====================================
# 7. LOAD THE LOCAL MODEL
# =====================================

print("\nLoading Qwen3-VL...")

model, processor = load(MODEL)
config = load_config(MODEL)
tokenizer = processor.tokenizer


# =====================================
# 8. GENERATE WALK NARRATION
# =====================================

with open(
    OUTPUT_FOLDER / "observations.csv",
    "w",
    newline="",
    encoding="utf-8"
) as observation_file, open(
    OUTPUT_FOLDER / "generated_tokens.csv",
    "w",
    newline="",
    encoding="utf-8"
) as token_file, open(
    OUTPUT_FOLDER / "walk_narration.txt",
    "w",
    encoding="utf-8"
) as narration_file:

    observation_writer = csv.writer(
        observation_file
    )

    token_writer = csv.writer(token_file)

    observation_writer.writerow([
        "photo",
        "time",
        "elapsed_seconds",
        "latitude",
        "longitude",
        "distance_m",
        "estimated_speed_kmh",
        "gps_gap_seconds"
    ])

    token_writer.writerow([
        "photo",
        "step",
        "token_id",
        "token_piece"
    ])

    for obs in observations:
        name = obs["photo"].name

        speed_text = (
            f"{obs['speed_kmh']:.2f} km/h"
            if obs["speed_kmh"] is not None
            else "Not available"
        )

        observation_writer.writerow([
            name,
            obs["time"].isoformat(),
            obs["elapsed_seconds"],
            obs["latitude"],
            obs["longitude"],
            round(obs["distance_m"], 2),
            speed_text,
            round(obs["gps_gap_seconds"], 2)
        ])
        observation_file.flush()

        print("\nGenerating narration for:", name)

        prompt = f"""
Recorded local time:
{obs['time'].strftime('%H:%M:%S')}

Elapsed time into the walk:
{obs['elapsed_seconds']} seconds

Recorded GPS coordinates:
{obs['latitude']:.6f}, {obs['longitude']:.6f}

Approximate distance travelled so far:
{obs['distance_m']:.1f} metres

Estimated walking speed near this photograph:
{speed_text}

Total recorded walking duration:
{duration:.0f} seconds

{NARRATION_RULE}
"""

        # Preserve the exact prompt used
        (OUTPUT_FOLDER / f"input_{obs['photo'].stem}.txt").write_text(
            prompt,
            encoding="utf-8"
        )

        formatted_prompt = apply_chat_template(
            processor,
            config,
            prompt,
            num_images=1
        )

        generated_ids = []

        for step, result in enumerate(
            stream_generate(
                model,
                processor,
                formatted_prompt,
                image=str(obs["photo"]),
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE
            ),
            start=1
        ):
            token_id = int(result.token)

            generated_ids.append(token_id)

            token_piece = (
                tokenizer.convert_ids_to_tokens(
                    token_id
                )
            )

            token_writer.writerow([
                name,
                step,
                token_id,
                token_piece
            ])

        token_file.flush()

        narration = tokenizer.decode(
            generated_ids,
            skip_special_tokens=True
        )

        minutes, seconds = divmod(
            max(0, obs["elapsed_seconds"]),
            60
        )

        narration_file.write(
            f"\n[{minutes:02d}:{seconds:02d}] {name}\n\n"
        )
        narration_file.write(narration + "\n\n")
        narration_file.flush()

        print(narration)


print("\nALL DONE!")
print("Open the walk_results folder.")
