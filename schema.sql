CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT
);

CREATE TABLE IF NOT EXISTS workouts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    distance_km REAL,
    duration_sec INTEGER,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS workout_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workout_id INTEGER,
    longitude REAL,
    latitude REAL,
    altitude REAL,
    FOREIGN KEY (workout_id) REFERENCES workouts(id)
);
