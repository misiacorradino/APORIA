
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import folium


# =====================================
# 1. ORIGINAL WALK
# =====================================

SOURCE = Path("route.gpx")
OUTPUT = Path("walk_results")
OUTPUT.mkdir(exist_ok=True)

if not SOURCE.exists():
    raise FileNotFoundError(
        "Put route.gpx in the AI-Walk folder."
    )

tree = ET.parse(SOURCE)
root = tree.getroot()

def tag_name(element):
    return element.tag.split("}")[-1]

points = [
    element for element in root.iter()
    if tag_name(element) == "trkpt"
]

if not points:
    raise ValueError("No GPX track points found.")

first_lat = float(points[0].get("lat"))
first_lon = float(points[0].get("lon"))


# =====================================
# 2. NEW CITY — YOUR PARAMETERS
# =====================================

print("Enter your chosen starting position.")

new_lat = float(input("Latitude: "))
new_lon = float(input("Longitude: "))

print("Rotation of the transferred route:")
print("0 = keep original compass orientation")
print("90 = rotate clockwise by 90 degrees")

rotation = float(
    input("Rotation in degrees: ")
)

angle = math.radians(rotation)

if not (-90 < new_lat < 90):
    raise ValueError("Invalid starting latitude.")

if not (-180 <= new_lon <= 180):
    raise ValueError("Invalid starting longitude.")


# =====================================
# 3. TRANSFER THE MOVEMENT
# =====================================

R = 6371000
new_positions = []

for point in points:

    lat = float(point.get("lat"))
    lon = float(point.get("lon"))

    # Distance from original start
    # in metres, east and north

    mean_lat = math.radians(
        (lat + first_lat) / 2
    )

    east = (
        math.radians(lon - first_lon)
        * R * math.cos(mean_lat)
    )

    north = (
        math.radians(lat - first_lat) * R
    )

    # Rotate the movement around
    # the new starting point

    rotated_east = (
        east * math.cos(angle)
        + north * math.sin(angle)
    )

    rotated_north = (
        -east * math.sin(angle)
        + north * math.cos(angle)
    )

    # Convert metre offsets back
    # to latitude and longitude

    translated_lat = (
        new_lat
        + math.degrees(rotated_north / R)
    )

    mean_new_lat = math.radians(
        (new_lat + translated_lat) / 2
    )

    translated_lon = (
        new_lon
        + math.degrees(
            rotated_east
            / (R * math.cos(mean_new_lat))
        )
    )

    # Change only the geographical position.
    # Original timestamps and GPX extensions
    # remain untouched.

    point.set("lat", f"{translated_lat:.8f}")
    point.set("lon", f"{translated_lon:.8f}")

    new_positions.append([
        translated_lat,
        translated_lon
    ])


# =====================================
# 4. LABEL AS SIMULATED
# =====================================

for element in root.iter():
    if tag_name(element) == "trk":
        for child in element:
            if tag_name(child) == "name":
                child.text = (
                    "[SIMULATED] "
                    + (child.text or "Walk")
                )
                break


# =====================================
# 5. EXPORT NEW GPX
# =====================================

gpx_output = (
    OUTPUT / "simulated_walk.gpx"
)

tree.write(
    gpx_output,
    encoding="utf-8",
    xml_declaration=True
)


# =====================================
# 6. MAKE AN INTERACTIVE MAP
# =====================================

m = folium.Map(
    location=[new_lat, new_lon],
    zoom_start=15
)

folium.PolyLine(
    new_positions,
    color="#B14949",
    weight=4,
    tooltip="Simulated route"
).add_to(m)

folium.Marker(
    new_positions[0],
    popup="Simulated starting point",
    tooltip="Start"
).add_to(m)

folium.Marker(
    new_positions[-1],
    popup="Simulated end point",
    tooltip="End"
).add_to(m)

m.fit_bounds(new_positions)

map_output = OUTPUT / "simulated_walk.html"
m.save(str(map_output))

print("\nFinished!")
print("GPX:", gpx_output)
print("Map:", map_output)
print("Original GPS times have been preserved.")
