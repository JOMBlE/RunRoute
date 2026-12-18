import json
import time
from pathlib import Path

import requests

API_URL = "https://api.opentopodata.org/v1/srtm90m"
FALLBACK_URL = "https://api.open-elevation.com/api/v1/lookup"
CACHE_PATH = Path(__file__).resolve().parent / "data" / "elevation_cache.json"
REQUEST_TIMEOUT = (5.0, 15.0)
RETRY_COUNT = 1
RETRY_DELAY_SEC = 1.0


def _key(coord):
    return f"{coord[0]:.5f},{coord[1]:.5f}"


def _load_cache():
    try:
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}


def _save_cache(cache):
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        temp = CACHE_PATH.with_suffix(".tmp")
        temp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        temp.replace(CACHE_PATH)
    except OSError:
        pass


def _request_opentopodata(coords):
    locations = "|".join(f"{lat:.5f},{lon:.5f}" for lat, lon in coords)
    response = requests.post(API_URL, json={"locations": locations}, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    results = response.json().get("results", [])
    if len(results) != len(coords):
        raise ValueError(f"OpenTopoData вернул {len(results)} значений вместо {len(coords)}")
    return [item.get("elevation") for item in results], "OpenTopoData (SRTM 90m)"


def _request_fallback(coords):
    payload = {"locations": [{"latitude": lat, "longitude": lon} for lat, lon in coords]}
    response = requests.post(FALLBACK_URL, json=payload, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    results = response.json().get("results", [])
    if len(results) != len(coords):
        raise ValueError(f"Open-Elevation вернул {len(results)} значений вместо {len(coords)}")
    return [item.get("elevation") for item in results], "Open-Elevation"


def _call_with_retry(fetcher, coords, errors):
    for attempt in range(RETRY_COUNT + 1):
        try:
            return fetcher(coords)
        except Exception as exc:
            errors.append(
                f"{fetcher.__name__}, попытка {attempt + 1}: "
                f"{type(exc).__name__}: {exc}"
            )
            if attempt < RETRY_COUNT:
                time.sleep(RETRY_DELAY_SEC)
    return None, None


def _fetch_missing(coords):
    errors = []
    values, source = _call_with_retry(_request_opentopodata, coords, errors)
    if values is not None:
        missing_indices = [i for i, value in enumerate(values) if value is None]
        if not missing_indices:
            return values, source, errors
        fallback_coords = [coords[i] for i in missing_indices]
        fallback_values, fallback_source = _call_with_retry(
            _request_fallback, fallback_coords, errors
        )
        if fallback_values is not None:
            values = list(values)
            for index, value in zip(missing_indices, fallback_values):
                values[index] = value
            source = f"{source} + {fallback_source}"
        return values, source, errors

    fallback_values, fallback_source = _call_with_retry(
        _request_fallback, coords, errors
    )
    if fallback_values is not None:
        return fallback_values, fallback_source, errors
    return [None] * len(coords), None, errors


def _interpolate(values):
    known = [(i, float(value)) for i, value in enumerate(values) if value is not None]
    if not known:
        return [None] * len(values)
    result = []
    for i in range(len(values)):
        left = max((x for x in known if x[0] <= i), default=None, key=lambda x: x[0])
        right = min((x for x in known if x[0] >= i), default=None, key=lambda x: x[0])
        if left is None:
            result.append(right[1])
        elif right is None or left[0] == right[0]:
            result.append(left[1])
        else:
            ratio = (i - left[0]) / (right[0] - left[0])
            result.append(left[1] + (right[1] - left[1]) * ratio)
    return result


def _sample_indices(length, max_samples):
    if length <= max_samples:
        return list(range(length))
    return sorted({round(i * (length - 1) / (max_samples - 1)) for i in range(max_samples)})


def get_routes_elevations(routes, max_samples=30):
    cache = _load_cache()
    route_samples, all_keys, all_coords = [], [], {}
    for route in routes:
        coords = route.get("coordinates", [])
        indices = _sample_indices(len(coords), max_samples) if coords else []
        samples = [coords[i] for i in indices]
        keys = [_key(point) for point in samples]
        route_samples.append((len(coords), keys))
        for point, key in zip(samples, keys):
            if key not in all_coords:
                all_coords[key] = (float(point[0]), float(point[1]))
                all_keys.append(key)

    missing_keys = [key for key in all_keys if key not in cache]
    source, errors = None, []
    if missing_keys:
        values, source, errors = _fetch_missing([all_coords[key] for key in missing_keys])
        for key, value in zip(missing_keys, values):
            if value is not None:
                cache[key] = float(value)
        _save_cache(cache)

    outputs = []
    for route, (length, keys) in zip(routes, route_samples):
        sampled = [cache.get(key) for key in keys]

        unique_keys = list(dict.fromkeys(keys))
        valid_keys = [key for key in unique_keys if cache.get(key) is not None]
        requested_count = len(unique_keys)
        available_count = len(valid_keys)
        coverage = available_count / requested_count if requested_count else 0.0

        route["elevation_samples_available"] = available_count
        route["elevation_samples_requested"] = requested_count
        route["elevation_coverage"] = round(coverage, 3)

        required_count = min(3, requested_count)
        enough_data = (
            requested_count >= 2
            and available_count >= required_count
            and coverage >= 0.5
        )

        if not enough_data:
            route["elevation_status"] = "unavailable" if available_count == 0 else "insufficient"
            details = list(errors)
            if available_count:
                details.append(
                    "Получено недостаточно данных о высоте: "
                    f"{available_count} из {requested_count} контрольных точек "
                    f"({coverage:.0%}). Профиль и сложность не рассчитывались."
                )
            outputs.append(([None] * length, source, details))
            continue

        route["elevation_status"] = "available"
        filled = _interpolate(sampled)
        if length <= 1:
            full = filled[:1]
        else:
            full = []
            for i in range(length):
                pos = i * (len(filled) - 1) / (length - 1)
                lo = int(pos)
                hi = min(lo + 1, len(filled) - 1)
                frac = pos - lo
                full.append(filled[lo] + (filled[hi] - filled[lo]) * frac)
        outputs.append((full, source or "локальный кэш высот", list(errors)))
    return outputs


def get_route_elevations(coordinates, max_samples=30, timeout=None):
    return get_routes_elevations([{"coordinates": coordinates}], max_samples=max_samples)[0]


def add_elevations(graph, max_nodes=400, timeout=7, stage_callback=None):
    for node in graph:
        graph.nodes[node].setdefault("elevation", None)
    if stage_callback:
        stage_callback("Высоты дорожной сети заранее не загружаются: они запрашиваются только для найденных маршрутов.")
    return graph
