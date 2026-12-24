"""Additive live-walk prototype. Existing Hurricane endpoints remain unchanged."""
import json
import math
import re
import tempfile
import time
from collections import OrderedDict
from pathlib import Path
from threading import Lock
from uuid import uuid4

from fastapi import APIRouter, Body, HTTPException
from mlx_lm import stream_generate
from mlx_lm.sample_utils import make_sampler
from pyproj import Geod
from shapely.geometry import LineString, Point
from shapely.ops import nearest_points
import hurricane_02_engine as engine

ARCHIVE_DIR = Path(__file__).resolve().parents[2] / "walk_results" / "hurricane_live"
WALK_LIMIT = 800
CACHE_MARGIN = 50
GEOD = Geod(ellps="WGS84")


def coordinates(payload):
    lat, lon = float(payload["lat"]), float(payload["lon"])
    if not (math.isfinite(lat) and math.isfinite(lon) and -85 <= lat <= 85 and -180 <= lon <= 180):
        raise ValueError("Invalid GPS coordinates.")
    return lat, lon


def radius_value(payload):
    radius = int(payload.get("radius_m", 300))
    if not 50 <= radius <= 2000:
        raise ValueError("Radius must be between 50 and 2000 metres.")
    return radius


def distance_between(lat1, lon1, lat2, lon2):
    return GEOD.inv(lon1, lat1, lon2, lat2)[2]


def context_from_features(lat, lon, radius, features):
    # Same nearest named road methodology as the current live endpoint.
    origin = Point(lon, lat)
    streets = {}
    for feature in features:
        p = feature.get("properties") or {}
        geom = feature.get("geometry") or {}
        name = (p.get("names") or {}).get("primary")
        if p.get("subtype") != "road" or not name or geom.get("type") != "LineString":
            continue
        coords = geom.get("coordinates") or []
        if len(coords) < 2:
            continue
        nearest = nearest_points(origin, LineString(coords))[1]
        distance = GEOD.inv(lon, lat, nearest.x, nearest.y)[2]
        if distance <= radius and (name not in streets or distance < streets[name]):
            streets[name] = distance
    selected = sorted(streets, key=streets.get)[:3]
    return {
        "lat": lat, "lon": lon, "radius_m": radius, "source": "Overture Maps",
        "streets": [{"name": name, "distance_m": round(streets[name], 1)} for name in selected],
        "geography": ". ".join(selected) + ("." if selected else ""),
    }


def make_router(model_lock):
    router = APIRouter(prefix="/api/hurricane-live-v2")
    prepared = OrderedDict()
    archive_lock = Lock()

    @router.get("/models")
    def models():
        return {"models": engine.get_available_models()}

    @router.post("/prepare")
    def prepare(payload: dict = Body(...)):
        try:
            lat, lon = coordinates(payload)
            radius = radius_value(payload)
            model_name = str(payload.get("model", "Original"))
            if model_name not in engine.get_available_models():
                raise ValueError("Unknown model.")
            session_id = str(uuid4())
            with model_lock:
                # Download an area covering the permitted walk plus the search
                # radius. Only the nearest three streets within the original
                # radius are selected at each encounter, not the larger area.
                started = time.perf_counter()
                coverage = radius + WALK_LIMIT + CACHE_MARGIN
                _, _, features = engine.get_geography((lat, lon), coverage)
                map_seconds = time.perf_counter() - started
                context = context_from_features(lat, lon, radius, features)
                if not context["geography"]:
                    raise ValueError("No named roads found within the selected radius.")
                started = time.perf_counter()
                engine.get_live_model(model_name)
                model_seconds = time.perf_counter() - started
                prepared[session_id] = {"lat": lat, "lon": lon, "radius": radius,
                                        "coverage": coverage, "features": features,
                                        "model": model_name, "prepared_at": time.time()}
                while len(prepared) > 4:
                    prepared.popitem(last=False)
            return {"session_id": session_id, "context": context,
                    "prefetch_radius_m": coverage, "map_seconds": round(map_seconds, 2),
                    "model_seconds": round(model_seconds, 2)}
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            raise HTTPException(503, f"Preparation failed: {e}")

    @router.post("/generate")
    def generate(payload: dict = Body(...)):
        try:
            lat, lon = coordinates(payload)
            radius = radius_value(payload)
            session_id = str(payload["session_id"])
            model_name = str(payload.get("model", "Original"))
            temperature = float(payload.get("temperature", .9))
            max_tokens = int(payload.get("max_tokens", 120))
            penalty = float(payload.get("repetition_penalty", 1.1))
            opening = str(payload.get("opening", ""))
            mode = str(payload.get("memory_mode", "response_only"))
            history = payload.get("history", [])
            if not (0 <= temperature <= 2 and 1 <= max_tokens <= 1000 and 1 <= penalty <= 1.5):
                raise ValueError("Invalid generation settings.")
            if not opening.strip() or len(opening) > 1000:
                raise ValueError("Enter a linguistic trigger of 1–1000 characters.")
            if mode not in {"response_only", "last_exchange", "full_dialogue"}:
                raise ValueError("Unknown memory mode.")
            if not isinstance(history, list) or len(history) > 3:
                raise ValueError("Invalid dialogue history.")
            for exchange in history:
                if not isinstance(exchange, dict) or not isinstance(exchange.get("generated"), str) or not isinstance(exchange.get("human_response"), str):
                    raise ValueError("Incomplete exchange.")
                if len(exchange["generated"]) > 16000 or len(exchange["human_response"]) > 2000:
                    raise ValueError("Exchange is too long.")
            started_total = time.perf_counter()
            with model_lock:
                cached = prepared.get(session_id)
                if not cached or cached["model"] != model_name or cached["radius"] != radius:
                    raise ValueError("Prepare the machine again before generating (server may have restarted).")
                started = time.perf_counter()
                within = distance_between(cached["lat"], cached["lon"], lat, lon) + radius <= cached["coverage"] - CACHE_MARGIN
                if within:
                    features = cached["features"]
                    source_mode = "prefetched map"
                else:
                    _, _, features = engine.get_geography((lat, lon), radius)
                    source_mode = "fresh map retrieval"
                context = context_from_features(lat, lon, radius, features)
                map_seconds = time.perf_counter() - started
                if not context["geography"]:
                    raise ValueError("No named streets found within the selected radius.")
                parts = [context["geography"]]
                if history:
                    if mode == "response_only":
                        parts.append("Response:\n" + history[-1]["human_response"])
                    else:
                        exchanges = history[-1:] if mode == "last_exchange" else history
                        for exchange in exchanges:
                            parts.append("Previous riddle:\n" + exchange["generated"])
                            parts.append("Response:\n" + exchange["human_response"])
                parts.append(opening)
                prompt = "\n\n".join(parts)
                started = time.perf_counter()
                model, tokenizer = engine.get_live_model(model_name)
                model_seconds = time.perf_counter() - started
                started = time.perf_counter()
                processors = []
                if penalty > 1:
                    try:
                        from mlx_lm.sample_utils import make_logits_processors
                    except ImportError as e:
                        raise ValueError("Your MLX-LM version does not expose repetition control. Set penalty to 1 in a new walk.") from e
                    processors = make_logits_processors(repetition_penalty=penalty, repetition_context_size=64)
                chunks = []
                token_count = 0
                stream = stream_generate(model, tokenizer, prompt=prompt, max_tokens=max_tokens,
                                         sampler=make_sampler(temp=temperature), logits_processors=processors)
                try:
                    for response in stream:
                        chunks.append(response.text)
                        token_count = response.generation_tokens
                finally:
                    stream.close()
                raw_generated = "".join(chunks)
                generated = raw_generated.strip()
                generation_seconds = time.perf_counter() - started
            return {"model": model_name, "context": context, "prompt": prompt,
                    "generated": generated, "raw_generated": raw_generated, "generated_tokens": token_count,
                    "map_mode": source_mode, "timings": {"map_seconds": round(map_seconds, 2),
                    "model_seconds": round(model_seconds, 2), "generation_seconds": round(generation_seconds, 2),
                    "total_seconds": round(time.perf_counter() - started_total, 2)}}
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            raise HTTPException(500, f"Live generation failed: {e}")

    @router.post("/archive")
    def archive(payload: dict = Body(...)):
        try:
            session_id = str(payload["session_id"])
            if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", session_id):
                raise ValueError("Invalid archive ID.")
            revision = int(payload["revision"])
            if revision < 0:
                raise ValueError("Invalid archive revision.")
            content = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
            if len(content.encode("utf-8")) > 5_000_000:
                raise ValueError("Archive exceeds 5 MB.")
            with archive_lock:
                ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
                target = ARCHIVE_DIR / f"{session_id}.json"
                if target.exists() and int(json.loads(target.read_text(encoding="utf-8")).get("revision", -1)) > revision:
                    return {"saved": True, "newer_revision_already_saved": True, "filename": target.name}
                tmp_path = None
                try:
                    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=ARCHIVE_DIR, delete=False) as tmp:
                        tmp_path = Path(tmp.name)
                        tmp.write(content)
                    tmp_path.replace(target)
                finally:
                    if tmp_path and tmp_path.exists():
                        tmp_path.unlink()
            return {"saved": True, "filename": target.name}
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            raise HTTPException(500, f"Archive failed: {e}")

    return router
