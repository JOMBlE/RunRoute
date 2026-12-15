
from database import get_user_workouts
from training import calculate_stats


def get_route_recommendation(user_id, target_dist=None, target_time_min=None, difficulty=None):
    if (target_dist is not None and target_dist <= 0) or (target_time_min is not None and target_time_min <= 0):
        return {"error": "Дистанция и время должны быть больше нуля, расчёт невозможен."}

    workouts = get_user_workouts(user_id)
    total_dist, total_sec, avg_speed, reg_warning = calculate_stats(workouts)
    if avg_speed == 0:
        avg_speed = 9.0

    if target_dist is None and target_time_min is None:
        rec_dist = round(total_dist / len(workouts), 1) if workouts else 5.0
        rec_time = round((rec_dist / avg_speed) * 60)
    elif target_dist is not None and target_time_min is None:
        rec_dist = float(target_dist)
        rec_time = round((rec_dist / avg_speed) * 60)
    elif target_time_min is not None and target_dist is None:
        rec_time = int(target_time_min)
        rec_dist = round(avg_speed * (rec_time / 60), 1)
    else:
        rec_dist = float(target_dist)
        rec_time = int(target_time_min)

    warnings = []
    if reg_warning:
        warnings.append(reg_warning)
    if rec_dist > 42.2:
        warnings.append("Внимание: дистанция превышает марафонскую (42.2 км).")
    if rec_time > 360:
        warnings.append("Внимание: время пробежки превышает 6 часов.")
    if rec_time > 0:
        calc_speed = rec_dist / (rec_time / 60)
        if calc_speed > 22.0 or calc_speed < 3.0:
            warnings.append(
                f"Расчётная скорость ({round(calc_speed, 1)} км/ч) нетипична для бега."
            )

    return {
        "distance_km": round(rec_dist, 2),
        "time_min": round(rec_time),
        "difficulty": difficulty or "Средняя (умеренный рельеф)",
        "avg_speed_kmh": avg_speed,
        "warnings": warnings,
    }


def get_demo_average_speed():

    from database import get_all_workouts
    rows = get_all_workouts()
    _, _, speed, _ = calculate_stats([(r[0], r[2], r[3]) for r in rows])
    return speed or 9.0
