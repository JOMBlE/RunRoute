
import itertools
import math
import hashlib
import time
from pathlib import Path

import networkx as nx
import osmnx as ox

from config import OVERPASS_URL
from elevation import get_routes_elevations
from training import calculate_elevation_gain

ox.settings.overpass_url = OVERPASS_URL
ox.settings.requests_timeout = 35

DIFFICULTY_LABELS = {
    "Лёгкая": "Преимущественно ровный маршрут",
    "Средняя": "Умеренные перепады высот",
    "Сложная": "Выраженные подъёмы и спуски",
    "Автоматически": "Подбор по истории выбранного пользователя",
}


def _haversine_m(a, b):
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(h))


def _edge_data(graph, u, v):
    data = graph.get_edge_data(u, v)
    if data is None:
        return {}
    if graph.is_multigraph():
        return min(data.values(), key=lambda item: item.get("length", float("inf")))
    return data


def _path_length(graph, path):
    return sum(_edge_data(graph, u, v).get("length", 0) for u, v in zip(path[:-1], path[1:]))


def _path_profile(graph, path):
    return [graph.nodes[n].get("elevation") for n in path]


def _gain(graph, path):
    return calculate_elevation_gain(_path_profile(graph, path))


def _difficulty_score(gain, distance_km):
    if gain is None:
        return None
    per_km = gain / max(distance_km, 0.1)
    if per_km < 8:
        return "Лёгкая"
    if per_km < 22:
        return "Средняя"
    return "Сложная"


def _join_segments(segments):
    result = []
    for segment in segments:
        result.extend(segment if not result else segment[1:])
    return result


def _route_edges(path):
    return {frozenset((u, v)) for u, v in zip(path[:-1], path[1:])}


def _overlap_ratio(edges_a, edges_b):

    if not edges_a or not edges_b:
        return 0.0
    return len(edges_a & edges_b) / min(len(edges_a), len(edges_b))


def _candidate_nodes(graph, start, latitude, longitude, target_km):

    sectors = [[] for _ in range(8)]
    min_radius = max(250.0, target_km * 140.0)
    max_radius = max(min_radius + 100, target_km * 560.0)
    ideal_radius = target_km * 330.0

    for node, data in graph.nodes(data=True):
        if node == start:
            continue
        distance = _haversine_m((latitude, longitude), (data["y"], data["x"]))
        if not min_radius <= distance <= max_radius:
            continue
        angle = (math.degrees(math.atan2(data["x"] - longitude, data["y"] - latitude)) + 360) % 360
        sector = int(angle // 45) % 8
        sectors[sector].append((node, distance, angle))


    candidates = []
    for sector_items in sectors:
        sector_items.sort(key=lambda item: abs(item[1] - ideal_radius))
        candidates.extend(sector_items[:6])
    return candidates


def _build_candidate_routes(graph, start, candidates, target_km, difficulty, avg_speed_kmh):
    results = []
    seen_paths = set()
    attempts = 0


    try:
        _, paths_from_start = nx.single_source_dijkstra(graph, start, weight="length")
        reverse_graph = graph.reverse(copy=False)
        _, paths_to_start_reversed = nx.single_source_dijkstra(reverse_graph, start, weight="length")
    except Exception:
        paths_from_start, paths_to_start_reversed = {}, {}
    pair_path_cache = {}

    for first, second in itertools.combinations(candidates, 2):
        if attempts >= 500:
            break
        n1, _, a1 = first
        n2, _, a2 = second
        angle_gap = abs(a1 - a2)
        angle_gap = min(angle_gap, 360 - angle_gap)
        if angle_gap < 65:
            continue
        attempts += 1

        try:
            p1 = paths_from_start[n1]
            p3 = list(reversed(paths_to_start_reversed[n2]))
            pair_key = (n1, n2)
            if pair_key not in pair_path_cache:
                pair_path_cache[pair_key] = nx.shortest_path(graph, n1, n2, weight="length")
            p2 = pair_path_cache[pair_key]
        except (KeyError, nx.NetworkXNoPath, nx.NodeNotFound):
            continue

        path = _join_segments((p1, p2, p3))
        if len(path) < 4:
            continue


        edges = _route_edges(path)
        signature = frozenset(edges)
        if signature in seen_paths:
            continue
        seen_paths.add(signature)

        distance_km = _path_length(graph, path) / 1000.0
        if not target_km * 0.60 <= distance_km <= target_km * 1.50:
            continue


        gain = None
        level = None

        coords = [(graph.nodes[node]["y"], graph.nodes[node]["x"]) for node in path]
        alts = _path_profile(graph, path)
        results.append({
            "_path": path,
            "_edges": edges,
            "coordinates": coords,
            "altitudes": alts,
            "distance_km": round(distance_km, 2),
            "elevation_gain_m": gain,
            "difficulty": level or "Не определена",
            "estimated_time_min": round(distance_km / max(avg_speed_kmh, 0.1) * 60),
            "profile": [],
        })


    results.sort(key=lambda route: abs(route["distance_km"] - target_km))
    return results


def _select_diverse_routes(results, max_routes=3):

    selected = []
    remaining = list(results)



    for max_overlap in (0.72, 0.86, 0.95, 1.0):
        for route in remaining:
            if route in selected:
                continue
            if all(_overlap_ratio(route["_edges"], chosen["_edges"]) <= max_overlap
                   for chosen in selected):
                selected.append(route)
                if len(selected) >= max_routes:
                    break
        if len(selected) >= max_routes:
            break

    for route in selected:
        route.pop("_path", None)
        route.pop("_edges", None)
    return selected


def _apply_difficulty_preferences(selected, difficulty, preferred_difficulty, target_km):
    """Apply manual or personal difficulty preferences without guessing missing data."""
    if difficulty in ("Лёгкая", "Средняя", "Сложная"):
        known = [r for r in selected if not r.get("elevation_unavailable")]
        unknown = [r for r in selected if r.get("elevation_unavailable")]
        matching = [r for r in known if r.get("difficulty") == difficulty]
        if matching:
            return matching
        if known:
            for route in known:
                route["difficulty_warning"] = (
                    f"Не найдено вариантов с выбранной сложностью «{difficulty}». "
                    "Среди маршрутов с доступными данными о высотах показаны ближайшие варианты."
                )
            for route in unknown:
                route["difficulty_note"] = "Сложность этого маршрута не определена: данные о высотах недоступны."
        else:
            for route in selected:
                route["difficulty_note"] = "Сложность нельзя проверить: данные о высотах недоступны."
        return selected

    if difficulty == "Автоматически" and preferred_difficulty in ("Лёгкая", "Средняя", "Сложная"):
        level_order = {"Лёгкая": 0, "Средняя": 1, "Сложная": 2}
        known = [
            r for r in selected
            if not r.get("elevation_unavailable") and r.get("difficulty") in level_order
        ]
        known_ids = {id(route) for route in known}
        unknown = [r for r in selected if id(r) not in known_ids]
        known.sort(key=lambda route: (
            0 if route.get("difficulty") == preferred_difficulty else 1,
            abs(level_order.get(route.get("difficulty"), 3) - level_order[preferred_difficulty]),
            abs(route.get("distance_km", target_km) - target_km),
        ))
        selected = known + unknown

        if not known:
            for route in selected:
                route["difficulty_note"] = (
                    f"Типичная сложность выбранного профиля — «{preferred_difficulty}», "
                    "но сложность маршрута не определена, поскольку сервисы высот "
                    "не предоставили данные о рельефе."
                )
        elif not any(route.get("difficulty") == preferred_difficulty for route in known):
            note = (
                f"Для выбранного профиля типичный уровень рельефа — «{preferred_difficulty}», "
                "но среди маршрутов с загруженными данными о высотах точного совпадения нет. "
                "Показаны ближайшие варианты."
            )
            for route in known:
                route["difficulty_warning"] = note
            for route in unknown:
                route["difficulty_note"] = "Сложность этого маршрута не определена: данные о высотах недоступны."

        for route in selected:
            route["personal_difficulty_target"] = preferred_difficulty
    return selected


def generate_routes(latitude, longitude, target_km, difficulty="Автоматически",
                    avg_speed_kmh=9.0, max_routes=3, stage_callback=None,
                    preferred_difficulty=None):
    def report(message):
        if stage_callback:
            stage_callback(message)

    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Проверьте широту и долготу.")
    if target_km <= 0:
        raise ValueError("Дистанция должна быть больше нуля.")

    radius = max(1400, min(7500, target_km * 560))
    report("Проверяем локальный кэш дорожной сети...")
    cache_dir = Path(__file__).resolve().parent / "cache"
    cache_dir.mkdir(exist_ok=True)
    cache_key = hashlib.sha1(f"{latitude:.5f}_{longitude:.5f}_{int(radius)}_walk".encode()).hexdigest()[:16]
    graph_cache = cache_dir / f"roads_{cache_key}.graphml"
    graph = None
    if graph_cache.exists() and time.time() - graph_cache.stat().st_mtime < 7 * 86400:
        try:
            graph = ox.load_graphml(filepath=str(graph_cache))
            report("Дорожная сеть загружена из локального кэша.")
        except Exception:
            graph = None

    if graph is None:
        report("Загружаем дорожную сеть из OpenStreetMap...")
        try:
            graph = ox.graph_from_point(
                (latitude, longitude), dist=radius, network_type="walk",
                simplify=True, retain_all=False
            )
            try:
                ox.save_graphml(graph, filepath=str(graph_cache))
            except Exception:
                pass  
        except Exception as exc:
            raise RuntimeError(
                "Не удалось загрузить дорожную сеть. Проверьте интернет или попробуйте "
                "другую точку. Подробности: " + str(exc)
            ) from exc

    graph = ox.distance.add_edge_lengths(graph)
    report(f"Дорожная сеть загружена: {len(graph.nodes)} узлов. Ищем круговые маршруты...")

    start = ox.distance.nearest_nodes(graph, X=longitude, Y=latitude)
    candidates = _candidate_nodes(graph, start, latitude, longitude, target_km)
    if len(candidates) < 4:
        raise RuntimeError(
            "Вокруг старта недостаточно дорожных узлов. Попробуйте другую точку или меньшую дистанцию."
        )

    results = _build_candidate_routes(
        graph, start, candidates, target_km, difficulty, avg_speed_kmh
    )
    selected = _select_diverse_routes(results, max_routes=min(3, max(1, max_routes)))
    if not selected:
        raise RuntimeError(
            "Не удалось найти круг нужной длины и сложности. Измените дистанцию или сложность."
        )



    report("Получаем высоты для выбранных маршрутов...")
    elevation_results = get_routes_elevations(selected, max_samples=30)
    for route, (alts, source, errors) in zip(selected, elevation_results):
        route["altitudes"] = alts
        route["elevation_source"] = source
        route["elevation_errors"] = errors
        route["profile"] = []
        route["elevation_unavailable"] = not any(value is not None for value in alts)

        cumulative_km = 0.0
        previous = None
        for (lat, lon), altitude in zip(route["coordinates"], alts):
            if previous is not None:
                cumulative_km += _haversine_m(previous, (lat, lon)) / 1000.0
            if altitude is not None:
                route["profile"].append((round(cumulative_km, 3), round(float(altitude), 1)))
            previous = (lat, lon)

        if not route["elevation_unavailable"]:
            route["elevation_gain_m"] = calculate_elevation_gain(alts)
            route["difficulty"] = _difficulty_score(route["elevation_gain_m"], route["distance_km"]) or "Не определена"
            route["difficulty_status"] = "calculated"
        else:
            route["elevation_gain_m"] = None
            route["difficulty"] = "Не определена"
            route["difficulty_status"] = "unknown"

    unavailable_count = sum(
        1 for route in selected if route.get("elevation_status") == "unavailable"
    )
    insufficient_count = sum(
        1 for route in selected if route.get("elevation_status") == "insufficient"
    )
    if unavailable_count:
        report(
            f"Для {unavailable_count} маршрутов сервисы высот не вернули данные. "
            "Маршруты построены; набор высоты и сложность для них не определены."
        )
    if insufficient_count:
        report(
            f"Для {insufficient_count} маршрутов получено недостаточно контрольных точек высоты. "
            "Профиль и сложность не рассчитывались."
        )



    selected = _apply_difficulty_preferences(
        selected, difficulty, preferred_difficulty, target_km
    )

    report(f"Готово: найдено вариантов — {len(selected)}.")
    return selected
