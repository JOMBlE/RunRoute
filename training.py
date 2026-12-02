def calculate_stats(workouts):
    """Считает общую дистанцию, время и среднюю скорость (км/ч)"""
    if not workouts:
        return 0, 0, 0
    
    total_dist = sum(w[1] for w in workouts)
    total_sec = sum(w[2] for w in workouts)
    avg_speed = total_dist / (total_sec / 3600) if total_sec > 0 else 0
    return total_dist, total_sec, round(avg_speed, 2)

def calculate_elevation_gain(altitudes):
    """Считает набор высоты по списку высот одного маршрута"""
    gain = 0
    for i in range(1, len(altitudes)):
        diff = altitudes[i] - altitudes[i - 1]
        if diff > 0:
            gain += diff
    return round(gain, 1)

def predict_riegel(t1_sec, d1_km, d2_km):
    """Формула Ригеля: прогнозирует время T2 на дистанцию D2"""
    t2_sec = t1_sec * ((d2_km / d1_km) ** 1.06)
    return round(t2_sec)
