import csv
from database import init_db, save_workout

def import_from_csv(filename):
    init_db()
    with open(filename, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            user_id = int(row["user_id"])
            dist = float(row["distance_km"])
            dur = int(row["duration_sec"])
            # Пример точки: (долгота, широта, высота)
            points = [(float(row["lon"]), float(row["lat"]), float(row["alt"]))]
            save_workout(user_id, dist, dur, points)
    print("Данные успешно загружены в базу!")
