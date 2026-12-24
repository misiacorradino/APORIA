from mlx_lm import load, stream_generate
from mlx_lm.sample_utils import make_sampler
from shapely.geometry import LineString
from shapely.ops import substring
from pyproj import Geod

MODEL_NAME = "Xylolabs/Qwen3-4B-Base-MLX-4bit"

model = None
tokenizer = None


def get_base_model():

    global model, tokenizer

    if model is None:
        model, tokenizer = load(MODEL_NAME)

    return model, tokenizer
import osmnx as ox
import math
import json
import subprocess
import tempfile
import sys
from pathlib import Path

ox.settings.use_cache = True


def get_geography(location, radius_m=300):

    # Accept GPS coordinates or a written location
    if isinstance(location, (tuple, list)):
        lat, lon = map(float, location)
    else:
        lat, lon = ox.geocode(location)

    # Calculate geographical boundaries
    lat_offset = radius_m / 111320
    lon_offset = radius_m / (
        111320 * math.cos(math.radians(lat))
    )

    west = lon - lon_offset
    east = lon + lon_offset
    south = lat - lat_offset
    north = lat + lat_offset

    bbox = f"{west},{south},{east},{north}"

    # Automatically retrieve geographical data
    with tempfile.TemporaryDirectory() as folder:

        output = Path(folder) / "geography.geojson"

        executable = (
            Path(sys.executable).parent / "overturemaps"
        )

        subprocess.run(
            [
                str(executable),
                "download",
                f"--bbox={bbox}",
                "--type=segment",
                "-f", "geojson",
                "-o", str(output)
            ],
            check=True
        )

        data = json.loads(output.read_text())

    return lat, lon, data["features"]


def get_spatial_context(location, radius_m=300):

    lat, lon, features = get_geography(
        location, radius_m
    )

    geod = Geod(ellps="WGS84")

    nodes = {}
    connections = {}

    directions = [
        "North", "North-East", "East",
        "South-East", "South", "South-West",
        "West", "North-West"
    ]

    allowed_classes = [
        "footway",
        "pedestrian",
        "residential",
        "living_street",
        "path",
        "steps"
    ]

    for feature in features:

        p = feature["properties"]

        if p.get("subtype") != "road":
            continue

        if p.get("class") not in allowed_classes:
            continue

        # Provisionally exclude segments with access rules
        if p.get("access_restrictions"):
            continue

        name = (
            (p.get("names") or {}).get("primary")
            or "Unnamed path"
        )

        geometry = feature["geometry"]

        if geometry["type"] != "LineString":
            continue

        line = LineString(geometry["coordinates"])

        connectors = sorted(
            p.get("connectors") or [],
            key=lambda c: c["at"]
        )

        # Extract actual connector positions

        for connector in connectors:

            point = line.interpolate(
                connector["at"],
                normalized=True
            )

            cid = connector["connector_id"]

            nodes[cid] = (point.y, point.x)

            connections.setdefault(cid, [])

        # Calculate relationships between connectors

        for a, b in zip(connectors, connectors[1:]):

            id_a = a["connector_id"]
            id_b = b["connector_id"]

            if id_a == id_b or a["at"] == b["at"]:
                continue

            section = substring(
                line,
                a["at"],
                b["at"],
                normalized=True
            )

            if section.geom_type != "LineString":
                continue

            length = abs(
                geod.geometry_length(section)
            )

            lat_a, lon_a = nodes[id_a]
            lat_b, lon_b = nodes[id_b]

            forward, backward, _ = geod.inv(
                lon_a, lat_a,
                lon_b, lat_b
            )

            for origin, target, bearing in [
                (id_a, id_b, forward),
                (id_b, id_a, backward)
            ]:

                direction = directions[
                    int(
                        ((bearing % 360) + 22.5) / 45
                    ) % 8
                ]

                connections[origin].append({
                    "name": name,
                    "distance": round(length, 1),
                    "direction": direction,
                    "target": target
                })

    if not any(connections.values()):
        raise ValueError(
            "No suitable spatial connections found."
        )

    # Find nearest connected geographical node

    def distance_from_start(node):

        node_lat, node_lon = nodes[node]

        return geod.inv(
            lon, lat,
            node_lon, node_lat
        )[2]

    start = min(
        (n for n in nodes if connections[n]),
        key=distance_from_start
    )

    node_labels = {start: "A"}

    def get_label(node):

        if node not in node_labels:
            node_labels[node] = str(len(node_labels) + 1)

        return node_labels[node]

    lines = [
        f"{location}.",
        f"Position: {lat}, {lon}.",
        f"Nearest mapped connection: A.",
        f"Distance to A: {distance_from_start(start):.1f} metres.",
        ""
    ]

    # First level of spatial relationships

    for edge in connections[start]:

        target = edge["target"]
        label = get_label(target)

        lines.append(
            f"From A to {label}: "
            f"{edge['name']}. "
            f"{edge['direction']}. "
            f"{edge['distance']} metres."
        )

        # Second level of spatial relationships

        for next_edge in connections[target]:

            next_target = next_edge["target"]

            if next_target == start:
                continue

            next_label = get_label(next_target)

            lines.append(
                f"  From {label} to {next_label}: "
                f"{next_edge['name']}. "
                f"{next_edge['direction']}. "
                f"{next_edge['distance']} metres."
            )

    
    return "\n".join(dict.fromkeys(lines))

def get_minimal_context(
    location,
    radius_m=300,
    number_of_streets=3
):

    lat, lon, features = get_geography(
        location, radius_m
    )

    from shapely.geometry import Point
    from shapely.ops import nearest_points

    origin = Point(lon, lat)
    geod = Geod(ellps="WGS84")

    streets = {}

    for feature in features:

        p = feature["properties"]

        if p.get("subtype") != "road":
            continue

        name = (p.get("names") or {}).get("primary")

        if not name:
            continue

        if feature["geometry"]["type"] != "LineString":
            continue

        line = LineString(
            feature["geometry"]["coordinates"]
        )

        nearest = nearest_points(origin, line)[1]

        distance = geod.inv(
            lon, lat,
            nearest.x, nearest.y
        )[2]

        if name not in streets or distance < streets[name]:
            streets[name] = distance

    closest = sorted(streets, key=streets.get)

    selected = closest[:number_of_streets]

    city = location.split(",")[0]

    return ". ".join([city] + selected) + "."


def generate_language(
    location,
    linguistic_input="",
    radius_m=300,
    temperature=0.9,
    max_tokens=200
):

    geography = get_minimal_context(
        location, radius_m
    )

    prompt = geography + " " + linguistic_input

    model, tokenizer = get_base_model()

    output = ""
    extra_tokens = 100
    token_count = 0

    stream = stream_generate(
        model,
        tokenizer,
        prompt=prompt,
        max_tokens=max_tokens + extra_tokens,
        sampler=make_sampler(temp=temperature)
    )

    try:
        for response in stream:

            output += response.text
            token_count = response.generation_tokens

            if token_count >= max_tokens:
                if output.rstrip().endswith("."):
                    break
    finally:
        stream.close()

    output = output.rstrip()

    print("TARGET TOKENS:", max_tokens)
    print("GENERATED TOKENS:", token_count)
    print("TEMPERATURE:", temperature)
    print("OUTPUT:", output)

    return {
        "location": location,
        "geography": geography,
        "prompt": prompt,
        "generated": output,
        "generated_tokens": token_count,
        "ends_with_period": output.endswith(".")
    }

def get_live_context(lat, lon, radius_m=300, number_of_streets=3):

    lat, lon, features = get_geography(
        (lat, lon), radius_m
    )

    from shapely.geometry import Point
    from shapely.ops import nearest_points

    origin = Point(lon, lat)
    geod = Geod(ellps="WGS84")

    streets = {}

    for feature in features:

        p = feature["properties"]

        if p.get("subtype") != "road":
            continue

        name = (p.get("names") or {}).get("primary")

        if not name:
            continue

        geometry = feature.get("geometry")

        if not geometry or geometry["type"] != "LineString":
            continue

        line = LineString(geometry["coordinates"])

        nearest = nearest_points(origin, line)[1]

        distance = geod.inv(
            lon, lat,
            nearest.x, nearest.y
        )[2]

        if distance > radius_m:
            continue

        if name not in streets or distance < streets[name]:
            streets[name] = distance

    closest = sorted(streets, key=streets.get)
    selected = closest[:number_of_streets]

    geography = ". ".join(selected)

    if geography:
        geography += "."

    return {
        "lat": lat,
        "lon": lon,
        "radius_m": radius_m,
        "source": "Overture Maps",
        "streets": [
            {
                "name": name,
                "distance_m": round(streets[name], 1)
            }
            for name in selected
        ],
        "geography": geography
    }


# =====================================
# HURRICANE — LIVE LANGUAGE GENERATION
# =====================================

ADAPTERS_DIR = (
    Path(__file__).resolve().parents[2]
    / "riddle_training"
    / "adapters"
)

live_model = None
live_tokenizer = None
live_model_name = None


def get_available_models():

    models = ["Original"]

    if ADAPTERS_DIR.exists():

        for folder in sorted(ADAPTERS_DIR.iterdir()):

            if (
                folder.is_dir()
                and (folder / "adapters.safetensors").exists()
                and (folder / "adapter_config.json").exists()
            ):
                models.append(folder.name)

    return models


def get_live_model(model_name):

    global live_model
    global live_tokenizer
    global live_model_name

    if model_name not in get_available_models():
        raise ValueError("Unknown model.")

    if live_model_name != model_name:

        import gc
        import mlx.core as mx

        live_model = None
        live_tokenizer = None
        live_model_name = None

        gc.collect()
        mx.clear_cache()

        adapter = None

        if model_name != "Original":
            adapter = str(ADAPTERS_DIR / model_name)

        live_model, live_tokenizer = load(
            MODEL_NAME,
            adapter_path=adapter
        )

        live_model_name = model_name

    return live_model, live_tokenizer


def generate_live_language(
    lat,
    lon,
    model_name="Original",
    radius_m=300,
    temperature=0.9,
    max_tokens=200,
    opening="Riddles to solve during a walk:\n1.",
    human_response="",
    previous_generation=""
):

    context = get_live_context(
        lat,
        lon,
        radius_m
    )

    geography = context["geography"]

    if not geography:
        raise ValueError("No named streets found.")

    parts = [geography]

    if previous_generation:
        parts.append(
            "Previous riddle:\n" + previous_generation
        )

    if human_response:
        parts.append(
            "Response:\n" + human_response
        )

    parts.append(opening)

    prompt = "\n\n".join(parts)

    model, tokenizer = get_live_model(model_name)

    output = ""
    token_count = 0

    stream = stream_generate(
        model,
        tokenizer,
        prompt=prompt,
        max_tokens=max_tokens,
        sampler=make_sampler(temp=temperature)
    )

    try:
        for response in stream:
            output += response.text
            token_count = response.generation_tokens
    finally:
        stream.close()

    return {
        "model": model_name,
        "context": context,
        "prompt": prompt,
        "generated": output.strip(),
        "generated_tokens": token_count
    }