import json
from database import init_db, save_workout

def import_from_json(filename):
    """Загружает бегунов, их тренировки и все точки маршрутов из JSON-файла"""
    init_db()
    
    with open(filename, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    count_workouts = 0
    count_points = 0
    
    # Проходим по каждому бегуну и его списку пробежек
    for user_key, workouts in data.items():
        for w in workouts:
            user_id = int(w["user_id"])
            distance_km = float(w["distance_km"])
            duration_sec = int(w["duration_sec"])
            points = w["points"]  # Здесь уже лежит готовый список [lon, lat, alt]
            
            save_workout(user_id, distance_km, duration_sec, points)
            
            count_workouts += 1
            count_points += len(points)
            
    print(f"Успешно загружено бегунов: {len(data)}, пробежек: {count_workouts}, GPS-точек: {count_points}!")

