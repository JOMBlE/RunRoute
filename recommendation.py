from database import get_user_workouts
from training import calculate_stats

def get_route_recommendation(user_id, target_dist=None, target_time_min=None, difficulty=None):
    workouts = get_user_workouts(user_id)
    total_dist, total_sec, avg_speed = calculate_stats(workouts)
    
    # Если данных о прошлых пробежках ещё нет, ставим базовую скорость 9 км/ч
    if avg_speed == 0:
        avg_speed = 9.0

    # 1. Пользователь ничего не ввёл -> выдаём рекомендацию на основе истории
    if target_dist is None and target_time_min is None:
        rec_dist = round(total_dist / len(workouts), 1) if workouts else 5.0
        rec_time = round((rec_dist / avg_speed) * 60)
    # 2. Введена только длина -> считаем время
    elif target_dist is not None and target_time_min is None:
        rec_dist = target_dist
        rec_time = round((rec_dist / avg_speed) * 60)
    # 3. Введено только время -> считаем длину
    elif target_time_min is not None and target_dist is None:
        rec_time = target_time_min
        rec_dist = round(avg_speed * (rec_time / 60), 1)
    else:
        rec_dist = target_dist
        rec_time = target_time_min

    # Если сложность (перепад высот) не указана, ставим среднюю
    rec_difficulty = difficulty if difficulty else "Средняя (умеренный рельеф)"

    return {
        "distance_km": rec_dist,
        "time_min": rec_time,
        "difficulty": rec_difficulty,
        "avg_speed_kmh": avg_speed
    }
