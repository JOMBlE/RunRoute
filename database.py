import json
import sqlite3
from config import DB_PATH, BASE_DIR

DB_NAME = str(DB_PATH)


def _connect():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with _connect() as conn:
        schema = (BASE_DIR / "schema.sql").read_text(encoding="utf-8")
        conn.executescript(schema)


def save_workout(user_id, distance_km, duration_sec, points):
    with _connect() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT OR IGNORE INTO users(id, name) VALUES (?, ?)",
            (int(user_id), f"Бегун {user_id}"),
        )
        cur.execute(
            "INSERT INTO workouts(user_id, distance_km, duration_sec) VALUES (?, ?, ?)",
            (int(user_id), float(distance_km), int(duration_sec)),
        )
        workout_id = cur.lastrowid
        cur.executemany(
            """INSERT INTO workout_points(workout_id, longitude, latitude, altitude)
               VALUES (?, ?, ?, ?)""",
            [
                (workout_id, float(p[0]), float(p[1]),
                 None if p[2] is None else float(p[2]))
                for p in points
            ],
        )
    return workout_id


def get_user_workouts(user_id):
    with _connect() as conn:
        return conn.execute(
            "SELECT id, distance_km, duration_sec FROM workouts WHERE user_id = ?",
            (int(user_id),),
        ).fetchall()


def get_all_workouts():
    with _connect() as conn:
        return conn.execute(
            "SELECT id, user_id, distance_km, duration_sec FROM workouts"
        ).fetchall()


def save_road(user_id, route_data, distance_km, elevation_gain):
    with _connect() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT OR IGNORE INTO users(id, name) VALUES (?, ?)",
            (int(user_id), f"Бегун {user_id}"),
        )
        cur.execute(
            """INSERT INTO saved_roads(user_id, route_data, distance_km, elevation_gain)
               VALUES (?, ?, ?, ?)""",
            (
                int(user_id),
                json.dumps(route_data, ensure_ascii=False),
                float(distance_km),
                float(elevation_gain) if elevation_gain is not None else None,
            ),
        )
        return cur.lastrowid


def get_saved_roads(user_id):
    with _connect() as conn:
        return conn.execute(
            """SELECT id, route_data, distance_km, elevation_gain
               FROM saved_roads WHERE user_id = ? ORDER BY id DESC""",
            (int(user_id),),
        ).fetchall()
