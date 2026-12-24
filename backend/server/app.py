from fastapi.staticfiles import StaticFiles
from pathlib import Path
from datetime import datetime
from math import radians, sin, cos, asin, sqrt

from defusedxml.ElementTree import fromstring
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse

app = FastAPI()

BASE = Path(__file__).resolve().parent
# Preserve existing browser URLs while grouping the source files physically.
PUBLIC = BASE.parents[1] / "website" / "pages"

class ResearchStaticFiles(StaticFiles):
    aliases = {'hurricane.html': 'experiments/hurricane-01/hurricane.html', 'hurricane_02.html': 'experiments/hurricane-02/hurricane_02.html', 'hurricane_walk': 'physical-walks/hurricane_walk', 'hurricane_live_v1.html': 'live/hurricane_live_v1.html', 'hurricane_live.html': 'live/hurricane_live.html', 'hurricane_live_v3.html': 'live/hurricane_live_v3.html', 'hurricane_live_v4.html': 'live/hurricane_live_v4.html', 'navigation.js': 'shared/navigation.js', 'navigation.css': 'shared/navigation.css', 'live-model-refresh.js': 'shared/live-model-refresh.js', 'cities.js': 'shared/cities.js', 'storage.js': 'shared/storage.js', 'fonts': 'shared/fonts'}

    async def get_response(self, path, scope):
        first, sep, rest = path.partition("/")
        if first in self.aliases:
            path = self.aliases[first] + (sep + rest if sep else "")
        return await super().get_response(path, scope)

app.mount(
    "/static",
    ResearchStaticFiles(directory=PUBLIC),
    name="static"
)

@app.get("/")
def homepage():
    return FileResponse(PUBLIC / "index.html")


def tag_name(element):
    return element.tag.split("}")[-1]


def distance_m(a, b):
    lat1, lon1 = radians(a["lat"]), radians(a["lon"])
    lat2, lon2 = radians(b["lat"]), radians(b["lon"])

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    value = (
        sin(dlat / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    )

    return 2 * 6371000 * asin(min(1, sqrt(value)))


@app.post("/api/walk")
async def upload_walk(file: UploadFile = File(...)):

    if not (file.filename or "").lower().endswith(".gpx"):
        raise HTTPException(400, "Please upload a GPX file.")

    content = await file.read(10_000_001)

    if len(content) > 10_000_000:
        raise HTTPException(413, "GPX exceeds 10 MB.")

    try:
        root = fromstring(content)
        points = []

        for element in root.iter():
            if tag_name(element) != "trkpt":
                continue

            timestamp = None
            speed = None

            for child in element.iter():
                name = tag_name(child)

                if name == "time" and timestamp is None:
                    timestamp = child.text

                if name == "meta" and "s" in child.attrib:
                    speed = float(child.attrib["s"]) * 3.6

            if not timestamp:
                continue

            moment = datetime.fromisoformat(
                timestamp.replace("Z", "+00:00")
            )

            points.append({
                "lat": float(element.attrib["lat"]),
                "lon": float(element.attrib["lon"]),
                "time": moment.isoformat(),
                "speed_kmh": speed
            })

        points.sort(key=lambda p: p["time"])

        if len(points) < 2:
            raise ValueError("Not enough timed track points.")

        total_distance = sum(
            distance_m(points[i - 1], points[i])
            for i in range(1, len(points))
        )

        start = datetime.fromisoformat(points[0]["time"])
        end = datetime.fromisoformat(points[-1]["time"])

        duration = (end - start).total_seconds()

    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(
            400, f"Could not read GPX: {error}"
        )
    except Exception:
        raise HTTPException(
            400, "The GPX file could not be parsed."
        )

    return {
        "point_count": len(points),
        "distance_km": round(total_distance / 1000, 2),
        "duration_minutes": round(duration / 60, 2),
        "points": points
    }


# =======================================
# CITY STORY GENERATION ENDPOINT
# =======================================

from math import isfinite
from fastapi import Body
from city_engine import create_city_story

CITY_NAMES = {
    "Torino", "Paris", "Berlin", "London",
    "Dublin", "Bilbao", "Oslo", "Porto",
    "Sofia", "Istanbul"
}


@app.post("/api/city-story")
def generate_city_story(payload: dict = Body(...)):

    city = payload.get("city")
    points = payload.get("points", [])

    if city not in CITY_NAMES:
        raise HTTPException(
            status_code=400,
            detail="Unknown city."
        )

    if not isinstance(points, list) or not (
        2 <= len(points) <= 5000
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid route points."
        )

    try:
        for point in points:
            lat = float(point["lat"])
            lon = float(point["lon"])
            datetime.fromisoformat(point["time"])

            if (
                not isfinite(lat)
                or not isfinite(lon)
                or not -90 <= lat <= 90
                or not -180 <= lon <= 180
            ):
                raise ValueError("Invalid coordinates.")

    except (ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid coordinates or timestamps."
        )

    try:
        return create_city_story(city, points)

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=(
                f"{type(error).__name__}: {error}"
            )
        )



# =====================================
# EXPERIMENT A — HURRICANE
# =====================================

from fastapi import Body
from hurricane_engine import (
    create_route,
    generate_instructions
)


@app.post("/api/hurricane/route")
def hurricane_route(payload: dict = Body(...)):
    try:
        return create_route(
            payload["start"],
            payload["end"]
        )

    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=f"Map retrieval failed: {error}"
        )


@app.post("/api/hurricane/instructions")
def hurricane_instructions(payload: dict = Body(...)):
    try:
        return generate_instructions(
            payload["route_id"],
            payload["rule"],
            payload.get("observation", "")
        )

    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Generation failed: {error}"
        )


# =====================================
# EXPERIMENT 02 — HURRICANE
# =====================================

from hurricane_02_engine import generate_language
import osmnx as ox
from threading import Lock

hurricane02_lock = Lock()


@app.post("/api/hurricane02/location")
def hurricane02_location(payload: dict = Body(...)):

    try:
        location = payload["location"].strip()

        if not location:
            raise ValueError("Enter a location.")

        lat, lon = ox.geocode(location)

        return {
            "location": location,
            "lat": lat,
            "lon": lon
        }

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


@app.post("/api/hurricane02/generate")
def hurricane02_generate(payload: dict = Body(...)):

    try:
        location = payload["location"].strip()
        linguistic_input = payload.get(
            "linguistic_input", ""
        )

        radius = int(payload.get("radius_m", 300))
        temperature = float(
            payload.get("temperature", 0.9)
        )
        max_tokens = int(payload.get("max_tokens", 200))

        if not location:
            raise ValueError("Enter a location.")

        if not 50 <= radius <= 2000:
            raise ValueError("Invalid geographical radius.")

        if not 0 <= temperature <= 2:
            raise ValueError("Invalid temperature.")

        if not 1 <= max_tokens <= 1000:
            raise ValueError("Invalid token limit.")

        with hurricane02_lock:
            return generate_language(
                location=location,
                linguistic_input=linguistic_input,
                radius_m=radius,
                temperature=temperature,
                max_tokens=max_tokens
            )

    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Generation failed: {error}"
        )



    # =====================================
# HURRICANE — LIVE GEOGRAPHY
# =====================================

from hurricane_02_engine import get_live_context


@app.post("/api/hurricane-live/geography")
def hurricane_live_geography(payload: dict = Body(...)):

    try:

        lat = float(payload["lat"])
        lon = float(payload["lon"])

        radius = int(payload.get("radius_m", 300))

        if not (
            isfinite(lat)
            and isfinite(lon)
            and -85 <= lat <= 85
            and -180 <= lon <= 180
        ):
            raise ValueError("Invalid GPS coordinates.")

        if not 50 <= radius <= 2000:
            raise ValueError("Invalid geographical radius.")

        return get_live_context(
            lat=lat,
            lon=lon,
            radius_m=radius
        )

    except (ValueError, KeyError, TypeError) as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:

        raise HTTPException(
            status_code=503,
            detail=f"Geography retrieval failed: {error}"
        )



    # =====================================
# HURRICANE — LIVE DIALOGUE
# =====================================

from hurricane_02_engine import (
    get_available_models,
    generate_live_language
)


@app.get("/api/hurricane-live/models")
def hurricane_live_models():

    return {
        "models": get_available_models()
    }


@app.post("/api/hurricane-live/generate")
def hurricane_live_generate(payload: dict = Body(...)):

    try:

        lat = float(payload["lat"])
        lon = float(payload["lon"])

        radius = int(payload.get("radius_m", 300))
        temperature = float(payload.get("temperature", 0.9))
        max_tokens = int(payload.get("max_tokens", 200))

        if not (
            isfinite(lat)
            and isfinite(lon)
            and -85 <= lat <= 85
            and -180 <= lon <= 180
        ):
            raise ValueError("Invalid coordinates.")

        if not 50 <= radius <= 2000:
            raise ValueError("Invalid radius.")

        if not 0 <= temperature <= 2:
            raise ValueError("Invalid temperature.")

        if not 1 <= max_tokens <= 1000:
            raise ValueError("Invalid token limit.")

        with hurricane02_lock:

            return generate_live_language(
                lat=lat,
                lon=lon,
                model_name=payload.get("model", "Original"),
                radius_m=radius,
                temperature=temperature,
                max_tokens=max_tokens,
                opening=str(payload.get("opening", ""))[:1000],
                human_response=str(
                    payload.get("human_response", "")
                )[:2000],
                previous_generation=str(
                    payload.get("previous_generation", "")
                )[:8000]
            )

    except (ValueError, KeyError, TypeError) as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Live generation failed: {error}"
        )

from hurricane_live_v2 import make_router

app.include_router(make_router(hurricane02_lock))

# Hurricane Live V3 (additive)
from hurricane_live_v3 import make_router as make_hurricane_v3_router
app.include_router(make_hurricane_v3_router(hurricane02_lock))

from hurricane_live_v4 import make_router as make_hurricane_v4_router
app.include_router(make_hurricane_v4_router(hurricane02_lock))


# Connected AI-Walk laboratories
from ai_walk_connections import router as ai_walk_connections_router
app.include_router(ai_walk_connections_router)
