import json
from database import init_db, save_workout, get_all_workouts


def import_from_json(filename):
    init_db()
    with open(filename, "r", encoding="utf-8") as file:
        data = json.load(file)

    existing = get_all_workouts()
    if existing:
        return {
            "users": len(data),
            "workouts": len(existing),
            "imported": False,
            "points": None,
        }

    count_workouts = 0
    count_points = 0
    for user_key, workouts in data.items():
        for workout in workouts:
            user_id = int(workout.get("user_id", user_key))
            points = workout.get("points", [])
            save_workout(
                user_id,
                float(workout["distance_km"]),
                int(workout["duration_sec"]),
                points,
            )
            count_workouts += 1
            count_points += len(points)

    return {
        "users": len(data),
        "workouts": count_workouts,
        "points": count_points,
        "imported": True,
    }
