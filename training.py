import math


def calculate_stats(workouts):
    if not workouts:
        return 0, 0, 0, "Нет данных о тренировках."

    total_dist = sum(float(w[1]) for w in workouts if float(w[1]) > 0)
    total_sec = sum(int(w[2]) for w in workouts if int(w[2]) > 0)
    avg_speed = total_dist / (total_sec / 3600) if total_sec > 0 else 0
    warning = ""
    if len(workouts) < 8:
        warning = (
            "Низкая регулярность тренировок: данных мало для надёжной оценки темпа. "
            "Перед высокой нагрузкой стоит оценить самочувствие."
        )
    return round(total_dist, 2), total_sec, round(avg_speed, 2), warning


def calculate_elevation_gain(altitudes):
    gain = 0.0
    previous = None
    for altitude in altitudes:
        if altitude is None:
            previous = None
            continue
        try:
            current = float(altitude)
            if not math.isfinite(current):
                previous = None
                continue
        except (TypeError, ValueError):
            previous = None
            continue
        if previous is not None:
            diff = current - previous
            if diff > 0:
                gain += diff
        previous = current
    return round(gain, 1)


def predict_riegel(t1_sec, d1_km, d2_km):
    if t1_sec <= 0 or d1_km <= 0 or d2_km <= 0:
        return "Ошибка: дистанция и время должны быть больше нуля, расчёт невозможен."
    return round(t1_sec * ((d2_km / d1_km) ** 1.06))
