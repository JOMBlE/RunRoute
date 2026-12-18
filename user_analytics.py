import json
import math
import statistics
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from config import FITREC_PATH, USER_ANALYTICS_PATH
from training import calculate_elevation_gain

USER_DATA_PATH = USER_ANALYTICS_PATH


def _read_json(path):
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def _write_json_atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary_path.replace(path)


def initialize_user_analytics():
    initial_data = _read_json(FITREC_PATH)
    if USER_DATA_PATH.exists():
        current_data = _read_json(USER_DATA_PATH)
        changed = False
        for user_id, workouts in initial_data.items():
            if user_id not in current_data:
                current_data[user_id] = deepcopy(workouts)
                changed = True
        if changed:
            _write_json_atomic(USER_DATA_PATH, current_data)
        return current_data

    current_data = deepcopy(initial_data)
    _write_json_atomic(USER_DATA_PATH, current_data)
    return current_data


def get_profile_options():
    initial_data = _read_json(FITREC_PATH)
    return [(number, str(user_id)) for number, user_id in enumerate(initial_data.keys(), start=1)]


def get_user_workouts(user_id, initial_only=False):
    data = initialize_user_analytics()
    workouts = data.get(str(user_id), [])
    if initial_only:
        initial_data = _read_json(FITREC_PATH)
        return deepcopy(initial_data.get(str(user_id), []))
    return workouts


def get_user_training_stats(user_id):
    workouts = get_user_workouts(user_id)
    total_distance = sum(
        float(workout.get("distance_km", 0) or 0)
        for workout in workouts
        if float(workout.get("distance_km", 0) or 0) > 0
    )
    total_duration = sum(
        int(float(workout.get("duration_sec", 0) or 0))
        for workout in workouts
        if float(workout.get("duration_sec", 0) or 0) > 0
    )
    average_speed = (
        total_distance / (total_duration / 3600.0)
        if total_duration > 0
        else 9.0
    )
    saved_routes_count = sum(1 for workout in workouts if workout.get("source") == "RunRoute")
    initial_workouts_count = len(workouts) - saved_routes_count
    return {
        "workouts_count": len(workouts),
        "initial_workouts_count": initial_workouts_count,
        "saved_routes_count": saved_routes_count,
        "total_distance_km": round(total_distance, 2),
        "total_duration_sec": total_duration,
        "average_speed_kmh": round(average_speed, 2),
    }


def _smooth_altitudes(altitudes, window=5):
    cleaned = []
    for value in altitudes:
        try:
            number = float(value) if value is not None else None
            cleaned.append(number if number is not None and math.isfinite(number) else None)
        except (TypeError, ValueError):
            cleaned.append(None)

    radius = window // 2
    smoothed = []
    for index, value in enumerate(cleaned):
        if value is None:
            smoothed.append(None)
            continue
        neighbours = [
            candidate
            for candidate in cleaned[max(0, index - radius): index + radius + 1]
            if candidate is not None
        ]
        smoothed.append(float(statistics.median(neighbours)) if neighbours else None)
    return smoothed


def classify_elevation_load(value):
    if value is None:
        return None
    if value < 8:
        return "Лёгкая"
    if value < 22:
        return "Средняя"
    return "Сложная"


def get_user_elevation_baseline(user_id):
    """Calculate typical elevation load from initial and saved user workouts.

    Workouts without usable elevation points remain in activity history, but are
    excluded from the elevation average.
    """
    workouts = get_user_workouts(user_id)
    loads = []
    initial_total = 0
    saved_total = 0
    initial_with_elevation = 0
    saved_with_elevation = 0

    for workout in workouts:
        is_saved_route = workout.get("source") == "RunRoute"
        if is_saved_route:
            saved_total += 1
        else:
            initial_total += 1

        distance_km = float(workout.get("distance_km", 0) or 0)
        if distance_km <= 0:
            continue

        # Saved RunRoute records may store a validated total gain even when
        # individual altitude samples are not retained. Use it when available.
        recorded_gain = workout.get("elevation_gain_m")
        try:
            recorded_gain = float(recorded_gain) if recorded_gain is not None else None
        except (TypeError, ValueError):
            recorded_gain = None
        if recorded_gain is not None and math.isfinite(recorded_gain) and recorded_gain >= 0:
            loads.append(recorded_gain / distance_km)
            if is_saved_route:
                saved_with_elevation += 1
            else:
                initial_with_elevation += 1
            continue

        points = workout.get("points") or []
        if not points:
            continue

        altitudes = []
        for point in points:
            try:
                altitudes.append(point[2] if len(point) > 2 else None)
            except (TypeError, IndexError):
                altitudes.append(None)

        valid_count = 0
        for value in altitudes:
            try:
                if value is not None and math.isfinite(float(value)):
                    valid_count += 1
            except (TypeError, ValueError):
                continue
        if valid_count < 2:
            continue

        smoothed_altitudes = _smooth_altitudes(altitudes)
        gain = calculate_elevation_gain(smoothed_altitudes)
        loads.append(gain / distance_km)
        if is_saved_route:
            saved_with_elevation += 1
        else:
            initial_with_elevation += 1

    saved_without_elevation = saved_total - saved_with_elevation
    initial_without_elevation = initial_total - initial_with_elevation
    result = {
        "average_gain_per_km": None,
        "difficulty": None,
        "workouts_with_elevation": len(loads),
        "total_workouts": len(workouts),
        "initial_workouts_total": initial_total,
        "saved_routes_total": saved_total,
        "initial_workouts_with_elevation": initial_with_elevation,
        "saved_routes_with_elevation": saved_with_elevation,
        "initial_workouts_without_elevation": initial_without_elevation,
        "saved_routes_without_elevation": saved_without_elevation,
    }

    if not loads:
        result["message"] = (
            "В истории выбранного профиля пока нет тренировок с пригодными данными о высоте. "
            f"Всего записей: {initial_total} исходных FitRec и {saved_total} сохранённых RunRoute."
        )
        return result

    average_gain_per_km = sum(loads) / len(loads)
    difficulty = classify_elevation_load(average_gain_per_km)
    result.update({
        "average_gain_per_km": round(average_gain_per_km, 1),
        "difficulty": difficulty,
        "message": (
            "Оценка рассчитана по всем исходным тренировкам и сохранённым маршрутам "
            "с пригодными высотными данными: "
            f"{initial_with_elevation} исходных FitRec + "
            f"{saved_with_elevation} сохранённых RunRoute. "
            "Записи без высот, исключённые из среднего: "
            f"{initial_without_elevation} исходных и {saved_without_elevation} сохранённых."
        ),
    })
    return result


def get_initial_elevation_baseline(user_id):
    """Backward-compatible alias; includes all workouts in the user profile."""
    return get_user_elevation_baseline(user_id)


def append_saved_route_workout(user_id, route, saved_route_id):
    data = initialize_user_analytics()
    user_key = str(user_id)
    if user_key not in data:
        raise KeyError(f"Профиль пользователя {user_key} отсутствует в файле аналитики.")

    coordinates = route.get("coordinates") or []
    altitudes = route.get("altitudes") or []
    points = []
    for index, coordinate in enumerate(coordinates):
        if len(coordinate) < 2:
            continue
        latitude, longitude = float(coordinate[0]), float(coordinate[1])
        altitude = altitudes[index] if index < len(altitudes) else None
        if altitude is not None:
            try:
                altitude = float(altitude)
                if not math.isfinite(altitude):
                    altitude = None
            except (TypeError, ValueError):
                altitude = None
        points.append([longitude, latitude, altitude])

    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    distance_km = float(route.get("distance_km", 0) or 0)
    duration_sec = int(round(float(route.get("estimated_time_min", 0) or 0) * 60))
    record = {
        "workout_id": f"RUNROUTE-{saved_route_id}",
        "user_id": int(user_id),
        "start_timestamp": now,
        "distance_km": distance_km,
        "duration_sec": duration_sec,
        "avg_heart_rate": None,
        "points": points,
        "source": "RunRoute",
        "saved_route_id": int(saved_route_id),
        "elevation_gain_m": route.get("elevation_gain_m"),
        "difficulty": route.get("difficulty"),
    }
    data[user_key].append(record)
    _write_json_atomic(USER_DATA_PATH, data)
    return record


def workout_history_rows(user_id):
    workouts = get_user_workouts(user_id)
    rows = []
    for index, workout in enumerate(workouts, start=1):
        distance = float(workout.get("distance_km", 0) or 0)
        duration = int(float(workout.get("duration_sec", 0) or 0))
        speed = distance / (duration / 3600.0) if duration > 0 else None
        timestamp = workout.get("start_timestamp")
        date_label = "Дата не указана"
        try:
            if isinstance(timestamp, (int, float)):
                date_label = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%d.%m.%Y")
            elif isinstance(timestamp, str) and timestamp:
                date_label = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).strftime("%d.%m.%Y")
        except (ValueError, OSError, OverflowError):
            pass

        gain = workout.get("elevation_gain_m")
        if gain is None:
            altitudes = []
            for point in workout.get("points") or []:
                try:
                    altitudes.append(point[2] if len(point) > 2 else None)
                except (TypeError, IndexError):
                    altitudes.append(None)
            if sum(value is not None for value in altitudes) >= 2:
                gain = calculate_elevation_gain(_smooth_altitudes(altitudes))

        rows.append({
            "№": index,
            "Дата": date_label,
            "Источник": "RunRoute" if workout.get("source") == "RunRoute" else "FitRec",
            "Дистанция, км": round(distance, 2),
            "Время, мин": round(duration / 60, 1) if duration else None,
            "Скорость, км/ч": round(speed, 2) if speed is not None else None,
            "Набор высоты, м": round(float(gain), 1) if gain is not None else None,
        })
    return rows
