"""Photographic dialogue; independent from V1/V2 and the laboratory."""
import base64
import binascii
import random
import subprocess
import zipfile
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
from fastapi.responses import FileResponse, StreamingResponse
from mlx_lm import stream_generate
from mlx_lm.sample_utils import make_sampler
from pyproj import Geod
from shapely.geometry import LineString, Point
from shapely.ops import nearest_points
import hurricane_02_engine as engine

ARCHIVE_DIR = Path(__file__).resolve().parents[2] / "walk_results" / "hurricane_live_v4"
PROJECT = Path(__file__).resolve().parents[2]
PHOTO_PYTHON = PROJECT / "riddle_training" / "photographic_lab" / ".venv" / "bin" / "python"
WORKER = Path(__file__).with_name("hurricane_photo_worker.py")
FRAMINGS = ("Context", "Clue", "Atmosphere")
UUID_PATTERN = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
PHOTO_PATTERN = r"[0-9a-f]{32}"
PREFETCH_DISTANCE = 800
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


def safe_id(value, pattern):
    value = str(value)
    if not re.fullmatch(pattern, value):
        raise ValueError("Invalid archive identifier.")
    return value


def run_worker(args, timeout=180):
    if not PHOTO_PYTHON.is_file():
        raise ValueError("Photographic Laboratory environment not found. Expected: " + str(PHOTO_PYTHON))
    result = subprocess.run([str(PHOTO_PYTHON), str(WORKER), *map(str, args)],
                            capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        diagnostic = (result.stderr or result.stdout or "Unknown visual model error").strip()
        raise RuntimeError(diagnostic[-2500:])


def prepare_vision():
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "ready.json"
        start = time.perf_counter()
        run_worker(["--prepare", "--result", out], timeout=300)
        result = json.loads(out.read_text(encoding="utf-8"))
        result["total_seconds"] = round(time.perf_counter()-start, 2)
        return result


def framed_caption(caption, framing):
    if framing == "Context":
        return caption
    if framing in ("Clue", "Atmosphere"):
        return framing + ": " + caption
    raise ValueError("Unknown photographic framing.")


def build_prompt(geography, opening, history, mode, sequence):
    parts = [geography]
    if history:
        start = 0 if mode == "full_dialogue" else len(history)-1
        for i in range(start, len(history)):
            exchange = history[i]
            if mode != "response_only":
                parts.append("Previous riddle:\n" + exchange["generated"])
            parts.append(framed_caption(exchange["human_response"], sequence[i]))
    parts.append(opening)
    return "\n\n".join(parts)


def make_router(model_lock):
    router = APIRouter(prefix="/api/hurricane-live-v4")
    prepared = OrderedDict()
    archive_lock = Lock()

    @router.get("/models")
    def models():
        return {"models": engine.get_available_models()}

    @router.post("/prepare")
    async def prepare(payload: dict = Body(...)):
        try:
            lat, lon = coordinates(payload)
            radius = radius_value(payload)
            model_name = str(payload.get("model", "Original"))
            if model_name not in engine.get_available_models():
                raise ValueError("Unknown model.")
            session_id = str(uuid4())
            framing_mode = str(payload.get("framing_mode", "shuffle"))
            if framing_mode == "shuffle":
                sequence = random.SystemRandom().sample(list(FRAMINGS), len(FRAMINGS))
            elif framing_mode in FRAMINGS:
                sequence = [framing_mode] * 3
            else:
                raise ValueError("Unknown framing mode.")
            with model_lock:
                # Download an area covering the permitted walk plus the search
                # radius. Only the nearest three streets within the original
                # radius are selected at each encounter, not the larger area.
                started = time.perf_counter()
                coverage = radius + PREFETCH_DISTANCE + CACHE_MARGIN
                _, _, features = engine.get_geography((lat, lon), coverage)
                map_seconds = time.perf_counter() - started
                context = context_from_features(lat, lon, radius, features)
                if not context["geography"]:
                    raise ValueError("No named roads found within the selected radius.")
                vision = prepare_vision()
                started = time.perf_counter()
                engine.get_live_model(model_name)
                model_seconds = time.perf_counter() - started
                prepared[session_id] = {"lat": lat, "lon": lon, "radius": radius,
                                        "coverage": coverage, "features": features,
                                        "model": model_name, "prepared_at": time.time(), "framing_sequence": sequence}
                while len(prepared) > 4:
                    prepared.popitem(last=False)
            return {"session_id": session_id, "context": context,
                    "prefetch_radius_m": coverage, "map_seconds": round(map_seconds, 2),
                    "model_seconds": round(model_seconds, 2), "vision": vision, "framing_sequence": sequence}
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            raise HTTPException(503, f"Preparation failed: {e}")

    @router.post("/generate")
    async def generate(payload: dict = Body(...)):
        try:
            lat, lon = coordinates(payload)
            radius = radius_value(payload)
            session_id = safe_id(payload["session_id"], UUID_PATTERN)
            model_name = str(payload.get("model", "Original"))
            temperature = float(payload.get("temperature", .9))
            max_tokens = int(payload.get("max_tokens", 120))
            penalty = float(payload.get("repetition_penalty", 1.0))
            closure_tokens = int(payload.get("closure_tokens", 100))
            if not 0 <= closure_tokens <= 300:
                raise ValueError("Closure allowance must be 0–300 tokens.")
            seed = int(payload.get("seed", 42))
            if not 0 <= seed < 2**32:
                raise ValueError("Seed must be an unsigned 32-bit integer.")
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
                if len(exchange["generated"]) > 16000 or len(exchange["human_response"]) > 8000:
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
                    coverage = radius + PREFETCH_DISTANCE + CACHE_MARGIN
                    _, _, features = engine.get_geography((lat, lon), coverage)
                    cached.update(lat=lat, lon=lon, coverage=coverage, features=features)
                    source_mode = "fresh map retrieval"
                context = context_from_features(lat, lon, radius, features)
                map_seconds = time.perf_counter() - started
                if not context["geography"]:
                    raise ValueError("No named streets found within the selected radius.")
                sequence = cached["framing_sequence"]
                framing = sequence[len(history)-1] if history else "Geography only"
                # Use the saved translation, not a client-supplied reinterpretation.
                for i, exchange in enumerate(history):
                    ids = exchange.get("photo_ids", [])
                    if not isinstance(ids, list) or not 1 <= len(ids) <= 8 or len(set(ids)) != len(ids):
                        raise ValueError("Invalid collection of photographs.")
                    captions = []
                    for photo_id in ids:
                        photo_id = safe_id(photo_id, PHOTO_PATTERN)
                        record = json.loads((ARCHIVE_DIR / session_id / "photos" / photo_id / "translation.json").read_text(encoding="utf-8"))
                        if int(record["encounter"]) != i+1:
                            raise ValueError("Photo belongs to a different encounter.")
                        captions.append(record["caption"])
                    exchange["human_response"] = captions[0] if len(captions)==1 else "\n".join(f"Photograph {j+1}: {c}" for j,c in enumerate(captions))
                prompt = build_prompt(context["geography"], opening, history, mode, sequence)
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
                import mlx.core as mx
                mx.random.seed(seed)
                def produce(input_prompt, limit, stop_on_close=False):
                    chunks = []
                    token_count = 0
                    stream = stream_generate(model, tokenizer, prompt=input_prompt, max_tokens=limit,
                                             sampler=make_sampler(temp=temperature), logits_processors=processors)
                    try:
                        for response in stream:
                            chunks.append(response.text)
                            token_count = response.generation_tokens
                            if stop_on_close and re.search(r"[.!?](?=\s|$)", "".join(chunks)):
                                break
                    finally:
                        stream.close()
                    return "".join(chunks), token_count
                raw_generated, token_count = produce(prompt, max_tokens)
                generated = raw_generated.strip()
                closure = "natural"
                if not generated.endswith((".", "?", "!")) and closure_tokens and generated:
                    extra, n = produce(prompt + raw_generated, closure_tokens, True)
                    raw_generated += extra
                    token_count += n
                    generated = raw_generated.strip()
                    closure = "continued"
                if not generated.endswith((".", "?", "!")):
                    matches = list(re.finditer(r"[.!?](?=\s|$)", generated))
                    generated = generated[:matches[-1].end()].strip() if matches else ""
                    closure = "trimmed" if generated else "failed"
                if not generated or not any(c.isalpha() for c in generated):
                    generated = ""
                    closure = "failed"
                generation_seconds = time.perf_counter() - started
            return {"model": model_name, "context": context, "prompt": prompt,
                    "framing": framing, "framing_sequence": sequence, "seed": seed,
                    "temperature": temperature, "max_tokens": max_tokens, "repetition_penalty": penalty,
                    "generated": generated, "raw_generated": raw_generated, "closure": closure, "closure_tokens": closure_tokens, "generated_tokens": token_count,
                    "map_mode": source_mode, "timings": {"map_seconds": round(map_seconds, 2),
                    "model_seconds": round(model_seconds, 2), "generation_seconds": round(generation_seconds, 2),
                    "total_seconds": round(time.perf_counter() - started_total, 2)}}
        except (ValueError, KeyError, TypeError) as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            raise HTTPException(500, f"Live generation failed: {e}")

    @router.post("/photo")
    def photo(payload: dict = Body(...)):
        photo_dir = None
        try:
            session_id = safe_id(payload["session_id"], UUID_PATTERN)
            photo_id = safe_id(payload["photo_id"], PHOTO_PATTERN)
            encounter = int(payload["encounter"])
            if not 1 <= encounter <= 4:
                raise ValueError("Invalid encounter.")
            image = payload["image"]
            if not isinstance(image, str) or len(image) > 21_000_000 or "," not in image:
                raise ValueError("Choose a photo under 15 MB.")
            header, data = image.split(",", 1)
            if not header.startswith("data:image/") or not header.endswith(";base64"):
                raise ValueError("Choose an image file.")
            raw = base64.b64decode(data, validate=True)
            if not raw or len(raw) > 15_000_000:
                raise ValueError("Photo must be under 15 MB.")
            photo_dir = ARCHIVE_DIR / session_id / "photos" / photo_id
            with model_lock:
                if session_id not in prepared:
                    raise ValueError("Session preparation lost. Start a new walk; existing archives are preserved.")
                photo_dir.mkdir(parents=True, exist_ok=True)
                result_path = photo_dir / "translation.json"
                if result_path.exists():
                    existing = json.loads(result_path.read_text(encoding="utf-8"))
                    if int(existing["encounter"]) != encounter:
                        raise ValueError("Photo identifier is already in use.")
                    return existing
                original = photo_dir / "original.bin"
                original.write_bytes(raw)
                meta = {"encounter": encounter, "photo_id": photo_id, "session_id": session_id,
                        "original_mime": header[5:-7], "original_filename": str(payload.get("filename", "photo"))[:255],
                        "submitted_timestamp": payload.get("submitted_timestamp"), "response_position": payload.get("response_position"),
                        "original_bytes": len(raw), "original_file": "original.bin"}
                (photo_dir / "submission.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
                worker_result = photo_dir / "worker_result.json"
                t = time.perf_counter()
                run_worker(["--original", original, "--processed", photo_dir / "photo.jpg", "--result", worker_result])
                record = json.loads(worker_result.read_text(encoding="utf-8"))
                record.update(meta)
                record["total_seconds"] = round(time.perf_counter()-t, 2)
                record["photo_url"] = f"/api/hurricane-live-v4/photo/{session_id}/{photo_id}"
                result_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
                return record
        except (ValueError, KeyError, TypeError, binascii.Error) as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            if photo_dir and photo_dir.is_dir():
                (photo_dir / "error.txt").write_text(str(e), encoding="utf-8")
            raise HTTPException(503, f"Photo translation failed: {e}. Original upload is preserved if it reached the Mac. Try again, or choose a JPEG photo.")

    @router.get("/photo/{session_id}/{photo_id}")
    def view_photo(session_id: str, photo_id: str):
        try:
            session_id = safe_id(session_id, UUID_PATTERN)
            photo_id = safe_id(photo_id, PHOTO_PATTERN)
        except ValueError as e:
            raise HTTPException(400, str(e))
        path = ARCHIVE_DIR / session_id / "photos" / photo_id / "photo.jpg"
        if not path.is_file():
            raise HTTPException(404, "Photo not found.")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})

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

    @router.get("/archive/{session_id}/download")
    def download_archive(session_id: str):
        try:
            session_id = safe_id(session_id, UUID_PATTERN)
        except ValueError as e:
            raise HTTPException(400, str(e))
        target = ARCHIVE_DIR / f"{session_id}.json"
        if not target.is_file():
            raise HTTPException(404, "Save the walk to the Mac first.")
        # A self-contained copy of the JSON, original images, normalized images,
        # translation metadata and any translation errors. No external files.
        bundle = tempfile.TemporaryFile()
        try:
            with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_STORED) as z:
                with archive_lock:
                    z.write(target, "walk.json")
                photo_root = ARCHIVE_DIR / session_id / "photos"
                if photo_root.is_dir():
                    for photo_path in sorted(photo_root.glob("*/*")):
                        if photo_path.is_file() and not photo_path.is_symlink():
                            z.write(photo_path, str(photo_path.relative_to(photo_root.parent)))
            bundle.seek(0)
        except Exception:
            bundle.close()
            raise
        def chunks():
            try:
                while True:
                    block = bundle.read(1024 * 1024)
                    if not block:
                        break
                    yield block
            finally:
                bundle.close()
        return StreamingResponse(chunks(), media_type="application/zip", headers={
            "Content-Disposition": f'attachment; filename="hurricane-v4-{session_id}.zip"',
            "Cache-Control": "private, no-store"})

    return router
