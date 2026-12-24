
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET
import math

import osmnx as ox
import folium
from pyproj import Transformer
from shapely.geometry import LineString


# =====================================
# 1. SETTINGS
# =====================================

ROUTE = Path("walk_results/simulated_walk.gpx")
OUTPUT = Path("walk_results")
OUTPUT.mkdir(exist_ok=True)

# Provisional technical search distances.
# These do NOT change the simulated route.
MAX_STREET_DISTANCE_M = 35
MAX_FEATURE_DISTANCE_M = 60
MAP_QUERY_PADDING_M = 150

ox.settings.use_cache = True


# =====================================
# 2. READ SIMULATED GPS POSITIONS
# =====================================

def tag_name(element):
    return element.tag.split("}")[-1]


def clean_name(value):
    if isinstance(value, (list, tuple)):
        return ", ".join(
            v for v in value if isinstance(v, str)
        )

    return value.strip() if isinstance(value, str) else ""


if not ROUTE.exists():
    raise FileNotFoundError(
        "First create walk_results/simulated_walk.gpx"
    )

root = ET.parse(ROUTE).getroot()
points = []

for element in root.iter():
    if tag_name(element) != "trkpt":
        continue

    time_text = None

    for child in element:
        if tag_name(child) == "time":
            time_text = child.text
            break

    if not time_text:
        continue

    timestamp = datetime.fromisoformat(
        time_text.replace("Z", "+00:00")
    )

    points.append({
        "lat": float(element.attrib["lat"]),
        "lon": float(element.attrib["lon"]),
        "time": timestamp
    })

points.sort(key=lambda p: p["time"])

if len(points) < 2:
    raise ValueError(
        "The simulated GPX needs at least two timed points."
    )

print("Simulated GPS points:", len(points))


# =====================================
# 3. GET THE SURROUNDING MAP
# =====================================

latitudes = [p["lat"] for p in points]
longitudes = [p["lon"] for p in points]

middle_lat = sum(latitudes) / len(latitudes)

lat_padding = MAP_QUERY_PADDING_M / 111320
lon_padding = (
    MAP_QUERY_PADDING_M
    / (111320 * math.cos(math.radians(middle_lat)))
)

bbox = (
    min(longitudes) - lon_padding,
    min(latitudes) - lat_padding,
    max(longitudes) + lon_padding,
    max(latitudes) + lat_padding
)

print("Downloading pedestrian streets from OSM...")

graph = ox.graph_from_bbox(
    bbox,
    network_type="walk",
    retain_all=True
)

# Project into a metric coordinate system.
# This makes distance measurements meaningful.
projected_graph = ox.projection.project_graph(graph)

transformer = Transformer.from_crs(
    "EPSG:4326",
    projected_graph.graph["crs"],
    always_xy=True
)

x, y = transformer.transform(
    longitudes,
    latitudes
)


# =====================================
# 4. FIND NEARBY MAPPED STREETS
# =====================================

print("Checking nearby street names...")

edges, distances = ox.distance.nearest_edges(
    projected_graph,
    X=x,
    Y=y,
    return_dist=True
)

street_results = []
seen_streets = set()
off_network_count = 0

for point, edge, distance in zip(
    points, edges, distances
):
    u, v, k = [int(value) for value in edge]

    attributes = projected_graph[u][v][k]
    name = clean_name(attributes.get("name"))

    if distance > MAX_STREET_DISTANCE_M:
        off_network_count += 1
        continue

    if not name or name in seen_streets:
        continue

    seen_streets.add(name)

    local_time = point["time"].astimezone(
        ZoneInfo("Europe/Rome")
    ).strftime("%H:%M:%S")

    street_results.append({
        "name": name,
        "time": local_time,
        "distance": float(distance)
    })


# =====================================
# 5. FIND NAMED FEATURES NEAR ROUTE
# =====================================

print("Downloading mapped geographical features...")

feature_tags = {
    "amenity": True,
    "tourism": True,
    "historic": True,
    "leisure": True,
    "natural": True,
    "waterway": True
}

try:
    features = ox.features_from_bbox(
        bbox,
        tags=feature_tags
    )
except ox._errors.InsufficientResponseError:
    features = None

nearby_features = []

if features is not None and not features.empty:

    projected_features = features.to_crs(
        projected_graph.graph["crs"]
    )

    route_line = LineString(
        list(zip(x, y))
    )

    category_columns = [
        "amenity", "tourism", "historic",
        "leisure", "natural", "waterway"
    ]

    for index, row in features.iterrows():

        name = clean_name(row.get("name"))

        if not name:
            continue

        geometry = projected_features.loc[index].geometry

        if geometry is None or geometry.is_empty:
            continue

        distance = geometry.distance(route_line)

        if distance > MAX_FEATURE_DISTANCE_M:
            continue

        category = "mapped feature"

        for column in category_columns:
            value = clean_name(row.get(column))

            if value:
                category = f"{column}={value}"
                break

        location = row.geometry.representative_point()

        nearby_features.append({
            "name": name,
            "category": category,
            "distance": float(distance),
            "lat": location.y,
            "lon": location.x
        })

# Eliminate repeated names and categories
nearby_features.sort(key=lambda f: f["distance"])

unique_features = []
seen_features = set()

for feature in nearby_features:
    key = (feature["name"], feature["category"])

    if key in seen_features:
        continue

    seen_features.add(key)
    unique_features.append(feature)


# =====================================
# 6. SAVE FACTUAL MAP CONTEXT
# =====================================

lines = [
    "OPENSTREETMAP CONTEXT FOR SIMULATED TURIN WALK",
    "",
    "These are mapped features near a virtual route.",
    "They are NOT direct observations from a walk.",
    "The virtual route may cross inaccessible areas.",
    "",
    f"Simulated GPS observations: {len(points)}",
    f"Points more than {MAX_STREET_DISTANCE_M} m "
    f"from the closest mapped walkable segment: "
    f"{off_network_count}",
    "",
    "NEARBY MAPPED STREET NAMES:"
]

if street_results:
    for street in street_results:
        lines.append(
            f"- Around {street['time']}: "
            f"{street['name']} "
            f"(nearest mapped walkable segment "
            f"{street['distance']:.0f} m away)"
        )
else:
    lines.append(
        "- No named streets met the proximity condition."
    )

lines.extend([
    "",
    "NAMED GEOGRAPHICAL FEATURES NEAR THE VIRTUAL ROUTE:"
])

if unique_features:
    for feature in unique_features:
        lines.append(
            f"- {feature['name']}: "
            f"{feature['category']}, "
            f"approximately {feature['distance']:.0f} m "
            f"from the simulated route"
        )
else:
    lines.append(
        "- No named features met the proximity condition."
    )

lines.extend([
    "",
    "Map data may be incomplete or outdated.",
    "Proximity does not prove the virtual route passes "
    "through or provides access to a feature.",
    "No live weather, people, traffic or sound was recorded."
])

context_path = OUTPUT / "turin_map_context.txt"
context_path.write_text(
    "\n".join(lines),
    encoding="utf-8"
)


# =====================================
# 7. CREATE A MAP TO INSPECT RESULTS
# =====================================

m = folium.Map(
    location=[points[0]["lat"], points[0]["lon"]],
    zoom_start=16
)

route_positions = [
    [p["lat"], p["lon"]] for p in points
]

folium.PolyLine(
    route_positions,
    color="#BC4E4E",
    weight=4,
    tooltip="Simulated route - not confirmed walkable"
).add_to(m)

folium.Marker(
    route_positions[0],
    tooltip="Simulated start"
).add_to(m)

folium.Marker(
    route_positions[-1],
    tooltip="Simulated finish"
).add_to(m)

for feature in unique_features:

    folium.CircleMarker(
        location=[feature["lat"], feature["lon"]],
        radius=5,
        color="#287A59",
        fill=True,
        popup=(
            f"{feature['name']} "
            f"({feature['category']})"
        )
    ).add_to(m)

m.fit_bounds(route_positions)

map_path = OUTPUT / "turin_context_map.html"
m.save(str(map_path))

print("\nDone!")
print("Named streets:", len(street_results))
print("Named nearby features:", len(unique_features))
print("Map context:", context_path)
print("Interactive map:", map_path)
