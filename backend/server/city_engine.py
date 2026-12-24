
import json
from research_sources import load_city_research
import html
import re
import hashlib
from pathlib import Path
from datetime import datetime
from functools import lru_cache

import requests
import osmnx as ox

from shapely.geometry import LineString, Point
from pyproj import CRS, Transformer


# =======================================
# SETTINGS — EDITABLE RESEARCH PARAMETERS
# =======================================

MODEL_PATH = "mlx-community/Qwen3-VL-4B-Instruct-4bit"

# Provisional search distances, in metres.
MAP_PADDING_M = 150
FEATURE_DISTANCE_M = 75
PHOTO_RADIUS_M = 350

# Provisional generation settings.
TEMPERATURE = 0.7
MAX_TOKENS = 1000

TOP_P = 0.8
TOP_K = 20

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "walk_results" / "web_stories_v4"
RESULTS.mkdir(parents=True, exist_ok=True)

ox.settings.use_cache = True


# =======================================
# RETRIEVE REAL MAP INFORMATION
# =======================================

def nearby_features(points):
    latitudes = [p["lat"] for p in points]
    longitudes = [p["lon"] for p in points]

    middle_lat = sum(latitudes) / len(latitudes)
    middle_lon = sum(longitudes) / len(longitudes)

    import math

    lat_pad = MAP_PADDING_M / 111320
    lon_pad = MAP_PADDING_M / (
        111320 * math.cos(math.radians(middle_lat))
    )

    bbox = (
        min(longitudes) - lon_pad,
        min(latitudes) - lat_pad,
        max(longitudes) + lon_pad,
        max(latitudes) + lat_pad
    )

    tags = {
        "highway": True,
        "amenity": True,
        "tourism": True,
        "historic": True,
        "leisure": True,
        "natural": True,
        "waterway": True
    }

    print("Retrieving OpenStreetMap features...")

    features = ox.features_from_bbox(
        bbox,
        tags=tags
    )

    # Project into a local metric coordinate system.
    local_crs = CRS.from_proj4(
        f"+proj=aeqd "
        f"+lat_0={middle_lat} "
        f"+lon_0={middle_lon} "
        f"+datum=WGS84 +units=m"
    )

    transformer = Transformer.from_crs(
        "EPSG:4326",
        local_crs,
        always_xy=True
    )

    x, y = transformer.transform(
        longitudes,
        latitudes
    )

    route = LineString(zip(x, y))
    projected = features.to_crs(local_crs)

    collected = []
    seen = set()

    categories = [
        "highway", "amenity", "tourism",
        "historic", "leisure",
        "natural", "waterway"
    ]

    for (_, row), (_, metric_row) in zip(
        features.iterrows(),
        projected.iterrows()
    ):
        name = row.get("name")

        if not isinstance(name, str) or not name.strip():
            continue

        geometry = metric_row.geometry

        if geometry is None or geometry.is_empty:
            continue

        distance = geometry.distance(route)

        if distance > FEATURE_DISTANCE_M:
            continue

        category = "mapped feature"

        for key in categories:
            value = row.get(key)

            if isinstance(value, str) and value.strip():
                category = f"{key}: {value}"
                break

        identity = (name, category)

        if identity in seen:
            continue

        seen.add(identity)

        
        # Find which recorded route position
        # is closest to this geographical feature.

        nearest_index = min(
            range(len(points)),
            key=lambda i: geometry.distance(
                Point(x[i], y[i])
            )
        )

        progress = (
            nearest_index / (len(points) - 1)
        ) * 100

        collected.append({
            "name": name,
            "category": category,
            "distance_m": round(float(distance), 1),
            "route_index": nearest_index,
            "progress_percent": round(progress, 1)
        })

    # Select nearby features from different
    # sections of the walk, avoiding a cluster
    # of landmarks from only one area.

    collected.sort(
        key=lambda feature: feature["distance_m"]
    )

    selected = []

    # Provisional: five sections, up to four
    # mapped features in each.
    for section in range(5):

        candidates = [
            feature for feature in collected
            if min(
                4,
                int(feature["progress_percent"] / 20)
            ) == section
        ]

        selected.extend(candidates[:4])

    # Present them in walking order.
    selected.sort(
        key=lambda feature: feature["route_index"]
    )

    return selected



# =======================================
# FIND GEOLOCATED WIKIMEDIA IMAGES
# =======================================

def clean_metadata(value):
    if not isinstance(value, str):
        return ""

    text = re.sub(r"<[^>]+>", " ", value)
    return html.unescape(text).strip()


def nearby_images(points):
    api = "https://commons.wikimedia.org/w/api.php"

    # Search near three different moments of the walk.
    indexes = [
        0,
        len(points) // 2,
        len(points) - 1
    ]

    images = []
    seen = set()

    headers = {
        "User-Agent": (
            "AWalkResearchPrototype/0.1 "
            "(local student research project)"
        )
    }

    for index in indexes:
        point = points[index]

        parameters = {
            "action": "query",
            "format": "json",
            "generator": "geosearch",
            "ggsprimary": "all",
            "ggsnamespace": 6,
            "ggsradius": PHOTO_RADIUS_M,
            "ggslimit": 5,
            "ggscoord": (
                f"{point['lat']}|{point['lon']}"
            ),
            "prop": "coordinates|imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": 600
        }

        response = requests.get(
            api,
            params=parameters,
            headers=headers,
            timeout=25
        )

        response.raise_for_status()

        pages = response.json().get(
            "query", {}
        ).get("pages", {})

        for page in pages.values():
            title = page.get("title", "")

            if title in seen:
                continue

            # Keep raster images for this prototype.
            if not title.lower().endswith(
                (".jpg", ".jpeg", ".png", ".webp")
            ):
                continue

            info = page.get("imageinfo", [])

            if not info:
                continue

            image = info[0]
            thumbnail = image.get("thumburl")

            if not thumbnail:
                continue

            metadata = image.get("extmetadata", {})

            def field(key):
                return clean_metadata(
                    metadata.get(key, {}).get("value", "")
                )

            coordinates = page.get("coordinates", [])

            lat = None
            lon = None

            if coordinates:
                lat = coordinates[0].get("lat")
                lon = coordinates[0].get("lon")

            seen.add(title)

            images.append({
                "title": title.replace("File:", ""),
                "url": thumbnail,
                "page_url": image.get(
                    "descriptionurl", ""
                ),
                "artist": field("Artist"),
                "license": field("LicenseShortName"),
                "license_url": field("LicenseUrl"),
                "lat": lat,
                "lon": lon
            })

            if len(images) >= 6:
                return images

    return images


# =======================================
# PREPARE THE MOVEMENT DATA FOR THE MODEL
# =======================================

def movement_description(points):
    first_time = datetime.fromisoformat(
        points[0]["time"]
    )

    # Sample at most 30 observations for the
    # narration prompt, including first and last.
    # The complete GPX data remains available.
    count = min(30, len(points))

    indexes = sorted(set(
        round(i * (len(points) - 1) / (count - 1))
        for i in range(count)
    ))

    lines = []

    for index in indexes:
        point = points[index]

        current = datetime.fromisoformat(
            point["time"]
        )

        elapsed = (
            current - first_time
        ).total_seconds() / 60

        speed = point.get("speed_kmh")

        if speed is None:
            speed_text = "speed unavailable"
        else:
            speed_text = f"{float(speed):.2f} km/h"

        lines.append(
            f"Elapsed {elapsed:.2f} min; "
            f"latitude {point['lat']:.6f}; "
            f"longitude {point['lon']:.6f}; "
            f"{speed_text}"
        )

    return "\n".join(lines)


# =======================================
# LOAD THE LOCAL QWEN MODEL ONCE
# =======================================

@lru_cache(maxsize=1)
def get_model():
    from mlx_vlm import load
    from mlx_vlm.utils import load_config

    model, processor = load(MODEL_PATH)
    config = load_config(MODEL_PATH)

    return model, processor, config


def write_narration(prompt):
    from mlx_vlm.generate import stream_generate
    from mlx_vlm.prompt_utils import apply_chat_template

    model, processor, config = get_model()

    formatted = apply_chat_template(
        processor,
        config,
        prompt,
        num_images=0
    )

    fragments = []
    token_ids = []

    for result in stream_generate(
        model,
        processor,
        formatted,
        image=None,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
        top_p=TOP_P,
        top_k=TOP_K,
        repetition_penalty=1.12,
        repetition_context_size=256
    ):
        fragments.append(result.text)

        if result.token is not None:
            token_ids.append(int(result.token))

    return "".join(fragments).strip(), token_ids


# =======================================
# GENERATE AN INDIVIDUAL CITY STORY
# =======================================

def create_city_story(city, points):
    warnings = []

    try:
        features = nearby_features(points)
    except Exception as error:
        features = []
        warnings.append(
            f"OpenStreetMap lookup failed: {error}"
        )

    try:
        
        # Retrieve possible photographs near the route.
        candidates = nearby_images(points)

        # Generic words are not enough to establish
        # that an image depicts a particular place.
        ignored_words = {
            "sofia", "софия",
            "city", "centre", "center",
            "street", "boulevard", "park",
            "улица", "площад", "парк",
            "света", "булевард"
        }

        place_keywords = set()

        for feature in features:
            name = feature["name"].casefold()

            for word in re.findall(r"\w+", name):
                if (
                    len(word) >= 5
                    and word not in ignored_words
                ):
                    place_keywords.add(word)

        # Show only images with titles matching
        # an identifiable mapped place.
        images = [
            image for image in candidates
            if any(
                keyword in image["title"].casefold()
                for keyword in place_keywords
            )
        ][:6]

    except Exception as error:
        images = []
        warnings.append(
            f"Wikimedia image lookup failed: {error}"
        )

   
    if features:
        map_text = "\n".join(
            f"- Around {f['progress_percent']}% "
            f"of the walk: {f['name']} "
            f"({f['category']}), "
            f"approximately {f['distance_m']} m "
            f"from the virtual route"
            for f in features
        )
    else:
        map_text = (
            "No named geographical features "
            "were retrieved near this route."
        )

    if images:
        image_text = "\n".join(
            f"- {image['title']}"
            for image in images
        )
    else:
        image_text = "No geolocated images found."

 
    city_notes, research_sources = load_city_research(city)
    
    
    prompt = f"""
You are writing a literary portrait of {city}
through the experience of moving across its streets.

This is not a fictional short story.
The city itself is the subject of the narration.

Your aim is to let the reader experience a particular
part of {city}, discovering its atmosphere, architecture,
history, culture and everyday urban life.

Use the following information as your material.

MOVEMENT THROUGH THE CITY:
{movement_description(points)}

MAPPED PLACES ALONG THE ROUTE:
{map_text}

LOCAL RESEARCH AND RESIDENT PERSPECTIVES:
{city_notes}

HOW TO APPROACH THE WALK:

Follow the geographical progression of the route.

Begin with the environment around its starting point.
Allow the narration to evolve as the surroundings change,
moving through different streets and public spaces.

Pay attention to the relationship between the physical
city and the lives of the people who inhabit it.

Use the local research to understand the city's
characteristics, including its language, history,
architecture, habits, public life and cultural identity.

Give particular importance to the perspectives and
experiences of local residents contained in the research.

Make the narration specific to the actual neighborhoods,
streets and places along this route, rather than
describing the city as a whole in generic terms.

Explore what these spaces reveal about the city's
history, social life and everyday routines.

Consider how streets, buildings, transport, markets,
shops and public spaces influence everyday urban life,
but only introduce details supported by the supplied
geographical and research material.

You may interpret the surroundings and suggest
how they might be experienced.

However, do not invent historical facts, named places,
observed incidents or conversations.

Do not assume that a feature near the simulated route
was necessarily visited.

NARRATIVE APPROACH:

Write an atmospheric, reflective and observant
walking narrative.

There must be NO main character, fictional protagonist,
personal backstory, invented dialogue or dramatic plot.

The walk itself provides continuity.

Instead of narrating what happens to a person,
narrate what the city reveals as the route progresses.

Use concrete geographical and cultural details
rather than abstract descriptions.

Show relationships between past and present,
public and private space, and the ordinary
activities that give a neighborhood its character.

When appropriate, draw on documented experiences
of local residents, but do not invent quotations
or attribute imagined experiences to real people.

WRITING STYLE:

Write approximately 300 to 400 words.

Use four connected paragraphs.

Follow the spatial progression from the beginning
to the end of the walk.

Every paragraph should introduce a new aspect
of the geographical or cultural environment.

Avoid repeating scenes, descriptions or sentences.

Avoid generic phrases about the city's soul,
heartbeat, energy or rhythm.

Do not introduce invented characters or events
simply to make the text more interesting.

Do not list landmarks mechanically.
Connect places to their histories, uses and
relationships with everyday life.

Do not mention GPS, coordinates, numerical values,
datasets, artificial intelligence or the process
used to generate this text.

Do not write headings, numbered lists or explanations.

Finish with a natural, complete conclusion that
reflects the place reached at the end of the walk.

Write only the narrative.
"""


    print(f"Generating narration for {city}...")

    story, tokens = write_narration(prompt)

    result = {
        "city": city,
        "story": story,
        "tokens": tokens,
        "features": features,
        "images": images,
        "warnings": warnings,
        "model": MODEL_PATH,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "prompt": prompt
    }

    fingerprint = hashlib.sha256(
        json.dumps(
            points,
            sort_keys=True
        ).encode("utf-8")
    ).hexdigest()[:10]

    filename = (
        city.lower().replace(" ", "_")
        + "_"
        + fingerprint
        + ".json"
    )

    (RESULTS / filename).write_text(
        json.dumps(
            result,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    return result
