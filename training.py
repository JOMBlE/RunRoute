def calculate_stats(workouts):
    """Считает дистанцию, время, среднюю скорость и проверяет регулярность"""
    if not workouts:
        return 0, 0, 0, "Нет данных о тренировках."
    
    total_dist = sum(w[1] for w in workouts if w[1] > 0)
    total_sec = sum(w[2] for w in workouts if w[2] > 0)
    avg_speed = total_dist / (total_sec / 3600) if total_sec > 0 else 0
    
    warning = ""
    if len(workouts) < 8:
        warning = "Внимание: низкая регулярность тренировок. Рекомендуется проверить физподготовку и проконсультироваться с врачом перед высокими нагрузками."
        
    return round(total_dist, 2), total_sec, round(avg_speed, 2), warning

def calculate_elevation_gain(altitudes):
    """Считает набор высоты, отсекая резкие сбои и нулевые провалы (0 < diff < 20)"""
    gain = 0
    for i in range(1, len(altitudes)):
        diff = altitudes[i] - altitudes[i - 1]
        if 0 < diff < 20:
            gain += diff
    return round(gain, 1)

def predict_riegel(t1_sec, d1_km, d2_km):
    """Формула Ригеля с проверкой на положительные числа"""
    if t1_sec <= 0 or d1_km <= 0 or d2_km <= 0:
        return "Ошибка: дистанция и время должны быть больше нуля, расчёт невозможен."
    t2_sec = t1_sec * ((d2_km / d1_km) ** 1.06)
    return round(t2_sec)

