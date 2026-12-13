import sqlite3

DB_NAME = "runroute.db"

def init_db():
    """Создаёт таблицы из файла schema.sql"""
    conn = sqlite3.connect(DB_NAME)
    with open("schema.sql", "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    conn.close()

def save_workout(user_id, distance_km, duration_sec, points):
    """Сохраняет пробежку и её точки (широта, долгота, высота) в базу"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    
    cursor.execute(
        "INSERT INTO workouts (user_id, distance_km, duration_sec) VALUES (?, ?, ?)",
        (user_id, distance_km, duration_sec)
    )
    workout_id = cursor.lastrowid
    
    for lon, lat, alt in points:
        cursor.execute(
            "INSERT INTO workout_points (workout_id, longitude, latitude, altitude) VALUES (?, ?, ?, ?)",
            (workout_id, lon, lat, alt)
        )
        
    conn.commit()
    conn.close()

def get_user_workouts(user_id):
    """Достаёт все пробежки пользователя из базы"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, distance_km, duration_sec FROM workouts WHERE user_id = ?", (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return rows
def save_road(user_id, route_data, distance_km, elevation_gain):
    """Сохраняет построенный маршрут в базу"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO saved_roads (user_id, route_data, distance_km, elevation_gain) VALUES (?, ?, ?, ?)",
        (user_id, str(route_data), distance_km, elevation_gain)
    )
    conn.commit()
    conn.close()

def get_saved_roads(user_id):
    """Достаёт все сохранённые маршруты пользователя"""
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, route_data, distance_km, elevation_gain FROM saved_roads WHERE user_id = ?", (user_id,))
    rows = cursor.fetchall()
    conn.close()
    return rows
