
import csv
import math
import xml.etree.ElementTree as ET

from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from mlx_vlm import load
from mlx_vlm.generate import stream_generate
from mlx_vlm.prompt_utils import apply_chat_template
from mlx_vlm.utils import load_config


# =====================================
# 1. SETTINGS
# =====================================

MODEL = "mlx-community/Qwen3-VL-4B-Instruct-4bit"

GPX_FILE = Path("walk_results/simulated_walk.gpx")
OUTPUT = Path("walk_results/turin")
OUTPUT.mkdir(exist_ok=True)

LOCAL_TIMEZONE = ZoneInfo("Europe/Amsterdam")

# Provisional experimental settings
MAX_TOKENS = 900
TEMPERATURE = 10

# YOUR NARRATION INSTRUCTIONS
# This is an example, not a final rule.

NARRATION_RULE = """
Tell me story. take in account where you are, the city and psoitions.

"""


# =====================================
# 2. DISTANCE BETWEEN TWO GPS POINTS
# =====================================

def distance_m(lat1, lon1, lat2, lon2):
    radius = 6371000

    p1 = math.radians(lat1)
    p2 = math.radians(lat2)

    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)

    a = (
        math.sin(dp / 2) ** 2
        + math.cos(p1) * math.cos(p2)
        * math.sin(dl / 2) ** 2
    )

    return 2 * radius * math.asin(
        min(1, math.sqrt(a))
    )


# =====================================
# 3. READ GEO TRACKER FILE
# =====================================

def tag_name(element):
    return element.tag.split("}")[-1]


def read_gpx(path):
    if not path.exists():
        raise FileNotFoundError(
            "route.gpx was not found in AI-Walk."
        )

    root = ET.parse(path).getroot()
    points = []

    for element in root.iter():

        if tag_name(element) != "trkpt":
            continue

        values = {}

        for child in element.iter():

            name = tag_name(child)

            if name == "time":
                values["time"] = child.text

            elif name == "ele":
                values["elevation"] = float(
                    child.text
                )

            elif name == "meta":
                # Geo Tracker extended values
                if "s" in child.attrib:
                    values["speed_kmh"] = (
                        float(child.attrib["s"]) * 3.6
                    )

                if "c" in child.attrib:
                    values["heading_deg"] = (
                        math.degrees(
                            float(child.attrib["c"])
                        ) % 360
                    )

        if "time" not in values:
            continue

        dt = datetime.fromisoformat(
            values["time"].replace("Z", "+00:00")
        )

        points.append({
            "time": dt,
            "latitude": float(
                element.attrib["lat"]
            ),
            "longitude": float(
                element.attrib["lon"]
            ),
            "elevation": values.get("elevation"),
            "speed_kmh": values.get("speed_kmh"),
            "heading_deg": values.get("heading_deg")
        })

    points.sort(key=lambda p: p["time"])

    if not points:
        raise ValueError("No GPS observations found.")

    # Add elapsed time and cumulative distance
    start = points[0]["time"]
    total_distance = 0

    for index, point in enumerate(points):

        point["elapsed_seconds"] = round(
            (point["time"] - start).total_seconds()
        )

        if index > 0:
            previous = points[index - 1]

            total_distance += distance_m(
                previous["latitude"],
                previous["longitude"],
                point["latitude"],
                point["longitude"]
            )

        point["distance_m"] = total_distance

    return points


# =====================================
# 4. PREPARE ALL WALK VALUES
# =====================================

points = read_gpx(GPX_FILE)

start = points[0]["time"]
end = points[-1]["time"]

duration = (
    end - start
).total_seconds()

print("GPS observations:", len(points))
print("Recorded point span:", round(duration), "seconds")
print(
    "Calculated GPS distance:",
    round(points[-1]["distance_m"]), "metres"
)


# Save original numerical data as a CSV

with open(
    OUTPUT / "values_only_track.csv",
    "w",
    newline="",
    encoding="utf-8"
) as file:

    writer = csv.writer(file)

    writer.writerow([
        "elapsed_seconds",
        "local_time",
        "latitude",
        "longitude",
        "elevation_m",
        "speed_kmh",
        "heading_degrees",
        "cumulative_distance_m"
    ])

    for point in points:
        writer.writerow([
            point["elapsed_seconds"],
            point["time"].astimezone(
                LOCAL_TIMEZONE
            ).strftime("%H:%M:%S"),
            point["latitude"],
            point["longitude"],
            point["elevation"],
            point["speed_kmh"],
            point["heading_deg"],
            round(point["distance_m"], 2)
        ])


# =====================================
# 5. CREATE THE NUMERICAL INPUT
# =====================================

lines = []

for point in points:

    local_time = point["time"].astimezone(
        LOCAL_TIMEZONE
    ).strftime("%H:%M:%S")

    speed = (
        f"{point['speed_kmh']:.2f}"
        if point["speed_kmh"] is not None
        else "not recorded"
    )

    heading = (
        f"{point['heading_deg']:.1f}"
        if point["heading_deg"] is not None
        else "not recorded"
    )

    elevation = (
        f"{point['elevation']:.1f}"
        if point["elevation"] is not None
        else "not recorded"
    )

    lines.append(
        f"Elapsed: {point['elapsed_seconds']}s | "
        f"Time: {local_time} | "
        f"Latitude: {point['latitude']:.7f} | "
        f"Longitude: {point['longitude']:.7f} | "
        f"Speed: {speed} km/h | "
        f"Heading: {heading} degrees | "
        f"Elevation: {elevation} m | "
        f"Distance: {point['distance_m']:.1f} m"
    )


prompt = f"""
{NARRATION_RULE}

WALK DATA

Total GPS observations: {len(points)}
Recorded GPS duration: {duration:.0f} seconds
Calculated total distance: {points[-1]['distance_m']:.1f} metres

The following observations are chronological:

""" + "\n".join(lines)


# Save exactly what the AI receives

# Add actual geographical map information

map_context_path = Path(
    "walk_results/turin_map_context.txt"
)

if not map_context_path.exists():
    raise FileNotFoundError(
        "Run turin_map_context.py first."
    )

map_context = map_context_path.read_text(
    encoding="utf-8"
)

prompt += (
    "\n\nADDITIONAL CARTOGRAPHIC INFORMATION:\n\n"
    + map_context
)

(OUTPUT / "values_only_input.txt").write_text(
    prompt,
    encoding="utf-8"
)


# =====================================
# 6. LOAD LOCAL AI MODEL
# =====================================

print("\nLoading Qwen3-VL...")

model, processor = load(MODEL)
config = load_config(MODEL)

tokenizer = processor.tokenizer

# Zero images: numerical text input only

formatted_prompt = apply_chat_template(
    processor,
    config,
    prompt,
    num_images=0
)


# =====================================
# 7. GENERATE ONE NARRATION
# =====================================

print("\nGenerating narration from GPS values...")

generated_ids = []

with open(
    OUTPUT / "values_only_tokens.csv",
    "w",
    newline="",
    encoding="utf-8"
) as file:

    writer = csv.writer(file)

    writer.writerow([
        "step",
        "token_id",
        "token_piece"
    ])

    for step, result in enumerate(
        stream_generate(
            model,
            processor,
            formatted_prompt,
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

        writer.writerow([
            step,
            token_id,
            token_piece
        ])


# =====================================
# 8. SAVE THE RESULT
# =====================================

narration = tokenizer.decode(
    generated_ids,
    skip_special_tokens=True
)

(OUTPUT / "values_only_narration.txt").write_text(
    narration,
    encoding="utf-8"
)

print("\nGENERATED NARRATION:\n")
print(narration)

print("\nFinished!")
print("Results saved inside walk_results/")
