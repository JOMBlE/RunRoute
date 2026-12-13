from database import get_user_workouts
from training import calculate_stats

def get_route_recommendation(user_id, target_dist=None, target_time_min=None, difficulty=None):
    # 1. Проверка корректности ввода (больше нуля)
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
        rec_dist = target_dist
        rec_time = round((rec_dist / avg_speed) * 60)
    elif target_time_min is not None and target_dist is None:
        rec_time = target_time_min
        rec_dist = round(avg_speed * (rec_time / 60), 1)
    else:
        rec_dist = target_dist
        rec_time = target_time_min

    # 2. Проверка на реалистичность и отклонения
    warnings = []
    if reg_warning:
        warnings.append(reg_warning)
    if rec_dist > 42.2:
        warnings.append("Внимание: дистанция превышает марафонскую (42.2 км).")
    if rec_time > 360:
        warnings.append("Внимание: время пробежки превышает 6 часов.")
    
    calc_speed = rec_dist / (rec_time / 60)
    if calc_speed > 22.0 or calc_speed < 3.0:
        warnings.append(f"Отклонение: расчётная скорость ({round(calc_speed, 1)} км/ч) нетипична для бега.")

    rec_difficulty = difficulty if difficulty else "Средняя (умеренный рельеф)"

    return {
        "distance_km": rec_dist,
        "time_min": rec_time,
        "difficulty": rec_difficulty,
        "avg_speed_kmh": avg_speed,
        "warnings": warnings
    }

