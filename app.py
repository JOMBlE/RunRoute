import json
from datetime import datetime, timezone

import plotly.graph_objects as go
import streamlit as st
from streamlit_folium import st_folium

from config import FITREC_PATH
from database import init_db, save_road, save_workout, get_saved_roads
from fitrec_import import import_from_json
from routes import generate_routes
from visualization import make_map, elevation_figure
from gpx_tools import route_to_gpx
from user_analytics import (
    initialize_user_analytics,
    get_profile_options,
    get_user_training_stats,
    get_user_elevation_baseline,
    workout_history_rows,
    append_saved_route_workout,
)


st.set_page_config(page_title="RunRoute", page_icon="🏃", layout="wide")


@st.cache_resource
def prepare_data():
    init_db()
    import_info = import_from_json(FITREC_PATH)
    initialize_user_analytics()
    return import_info


try:
    prepare_data()
    profile_options = get_profile_options()
except Exception as exc:
    st.error(f"Не удалось подготовить данные пользователей: {exc}")
    st.stop()


profile_lookup = {number: user_id for number, user_id in profile_options}

if "selected_profile_number" not in st.session_state:
    st.title("RunRoute — выбор тестового пользователя")
    st.write(
        "В проекте доступны пять тестовых профилей FitRec. "
        "Выберите номер профиля, статистика которого будет использоваться "
        "для расчёта темпа и автоматического подбора сложности."
    )
    with st.form("profile_login"):
        profile_number = st.number_input(
            "Номер тестового пользователя",
            min_value=1,
            max_value=len(profile_options),
            value=1,
            step=1,
        )
        submitted = st.form_submit_button("Продолжить", type="primary")
    if submitted:
        st.session_state.selected_profile_number = int(profile_number)
        st.session_state.selected_user_id = profile_lookup[int(profile_number)]
        st.rerun()
    st.stop()

selected_number = int(st.session_state.selected_profile_number)
selected_user_id = str(st.session_state.selected_user_id)
if selected_number not in profile_lookup or profile_lookup[selected_number] != selected_user_id:
    st.session_state.pop("selected_profile_number", None)
    st.session_state.pop("selected_user_id", None)
    st.rerun()

user_stats = get_user_training_stats(selected_user_id)
elevation_baseline = get_user_elevation_baseline(selected_user_id)
average_speed = user_stats["average_speed_kmh"]

st.title("RunRoute — генератор круговых беговых маршрутов")
st.caption(
    f"Выбран тестовый профиль №{selected_number} · FitRec ID: {selected_user_id} · "
    f"Средняя скорость по его тренировкам: {average_speed:.2f} км/ч"
)

with st.sidebar:
    st.subheader("Профиль пользователя")
    st.write(f"Тест №{selected_number}")
    st.caption(f"FitRec ID: {selected_user_id}")
    if st.button("Сменить пользователя", use_container_width=True):
        for key in ("selected_profile_number", "selected_user_id", "routes", "start", "selected"):
            st.session_state.pop(key, None)
        st.rerun()

build_tab, analytics_tab = st.tabs(["Построение маршрута", "Аналитика пользователя"])


with build_tab:
    saved_route_notice = st.session_state.pop("saved_route_notice", None)
    if saved_route_notice:
        st.success(saved_route_notice)
    st.subheader("Параметры маршрута")
    location_cols = st.columns(2)
    with location_cols[0]:
        latitude = st.number_input("Широта старта", value=51.4778, format="%.6f", key="route_latitude")
    with location_cols[1]:
        longitude = st.number_input("Долгота старта", value=0.0, format="%.6f", key="route_longitude")

    setting_cols = st.columns([1, 1, 1.2])
    with setting_cols[0]:
        input_mode = st.radio("Что задать?", ["Дистанцию", "Время"], horizontal=True)
    with setting_cols[1]:
        if input_mode == "Дистанцию":
            target_km = st.number_input(
                "Длина, км", min_value=1.0, max_value=40.0, value=5.0, step=0.5
            )
            target_time = None
        else:
            target_time = st.number_input(
                "Время, минут", min_value=10, max_value=360, value=35, step=5
            )
            target_km = round(average_speed * target_time / 60.0, 2)
            st.caption(f"Расчётная дистанция: {target_km:.2f} км")
    with setting_cols[2]:
        difficulty = st.selectbox(
            "Сложность", ["Автоматически", "Лёгкая", "Средняя", "Сложная"]
        )

    if difficulty == "Автоматически":
        if elevation_baseline["difficulty"]:
            st.info(
                f"Автоматический подбор ориентируется на типичный рельеф выбранного профиля: "
                f"**{elevation_baseline['difficulty'].lower()}** "
                f"({elevation_baseline['average_gain_per_km']:.1f} м набора на км; "
                f"по {elevation_baseline['workouts_with_elevation']} тренировкам с высотами: "
                f"{elevation_baseline['initial_workouts_with_elevation']} исходных + "
                f"{elevation_baseline['saved_routes_with_elevation']} сохранённых маршрутов; "
                f"без высот исключены {elevation_baseline['initial_workouts_without_elevation']} исходных и "
                f"{elevation_baseline['saved_routes_without_elevation']} сохранённых)."
            )
        else:
            st.warning(
                "В истории выбранного профиля нет пригодных высотных данных. "
                "Маршруты будут оцениваться по собственному рельефу без персонального ориентира сложности. "
                "Записи без высот не включаются в средний показатель."
            )

    build = st.button("Построить маршруты", type="primary", use_container_width=False)

    if "routes" not in st.session_state:
        st.session_state.routes = None

    if build:
        try:
            status = st.status("Начинаем построение маршрутов...", expanded=True)

            def update_status(message):
                status.write(message)

            preferred_difficulty = (
                elevation_baseline["difficulty"]
                if difficulty == "Автоматически"
                else None
            )
            st.session_state.routes = generate_routes(
                latitude,
                longitude,
                target_km,
                difficulty,
                average_speed,
                stage_callback=update_status,
                preferred_difficulty=preferred_difficulty,
            )
            st.session_state.start = (latitude, longitude)
            st.session_state.selected = 0
            status.update(label="Построение завершено", state="complete", expanded=False)
        except Exception as exc:
            try:
                status.update(label="Не удалось построить маршруты", state="error", expanded=True)
            except Exception:
                pass
            st.error(f"Не удалось построить маршрут: {exc}")

    routes = st.session_state.routes
    if routes:
        st.caption(f"Найдено вариантов: {len(routes)} из 3. Выберите наиболее подходящий маршрут.")
        if len(routes) < 3:
            st.warning(
                "Получилось найти меньше трёх подходящих разных маршрутов. "
                "Попробуйте изменить дистанцию или точку старта."
            )
        options = [f"Вариант {i + 1} — {route['distance_km']:.2f} км" for i, route in enumerate(routes)]
        selected = st.radio(
            "Выберите маршрут",
            range(len(routes)),
            format_func=lambda index: options[index],
            horizontal=True,
            index=min(st.session_state.get("selected", 0), len(routes) - 1),
        )
        st.session_state.selected = selected
        route = routes[selected]

        # Явно извлекаем значения выбранного маршрута в локальные переменные.
        # Это упрощает проверку типов и помогает статическим анализаторам.
        distance_km = float(route.get("distance_km", 0.0) or 0.0)
        estimated_time_min = route.get("estimated_time_min")
        elevation_gain_m = route.get("elevation_gain_m")
        personal_difficulty_target = route.get("personal_difficulty_target")
        difficulty_warning = route.get("difficulty_warning")
        difficulty_note = route.get("difficulty_note")

        metric_cols = st.columns(3)
        metric_cols[0].metric("Длина", f"{distance_km:.2f} км")
        metric_cols[1].metric(
            "Время",
            f"~{estimated_time_min} мин" if estimated_time_min is not None else "Нет данных",
        )
        metric_cols[2].metric(
            "Набор высоты",
            f"{float(elevation_gain_m):.0f} м"
            if elevation_gain_m is not None
            else "Нет данных",
        )
        st.write(f"**Фактическая сложность маршрута:** {route.get('difficulty') or 'Не определена'}")
        if personal_difficulty_target:
            st.caption(
                f"Персональный ориентир по истории пользователя: "
                f"{str(personal_difficulty_target).lower()}."
            )
        if difficulty_warning:
            st.warning(str(difficulty_warning))
        if difficulty_note:
            st.info(str(difficulty_note))

        st_folium(
            make_map(*st.session_state.start, routes, selected),
            width=None,
            height=520,
            returned_objects=[],
        )
        if route.get("elevation_unavailable"):
            if route.get("elevation_status") == "insufficient":
                available = route.get("elevation_samples_available", 0)
                requested = route.get("elevation_samples_requested", 0)
                st.warning(
                    "Получено недостаточно высотных данных "
                    f"({available} из {requested} контрольных точек). "
                    "Маршрут построен, но набор высоты и сложность не определены."
                )
            else:
                st.warning(
                    "Сервисы высот не вернули данные. Маршрут построен без данных о рельефе; "
                    "набор высоты и сложность не определены. Это не ошибка построения маршрута."
                )
        st.subheader("Профиль высот")
        st.plotly_chart(
            elevation_figure(route),
            use_container_width=True,
            key=f"build_elevation_profile_{selected}",
        )
        if route.get("profile"):
            st.caption(f"Источник высот: {route.get('elevation_source') or 'внешний сервис'}")
        else:
            st.info("Профиль высот недоступен, поэтому сложность маршрута отмечена как «Не определена».")
            with st.expander("Подробности получения высот"):
                for message in route.get("elevation_errors", []):
                    st.write(message)

        action_cols = st.columns([1, 1])
        gpx_data = route_to_gpx(route, f"RunRoute_variant_{selected + 1}")
        with action_cols[0]:
            st.download_button(
                "Скачать GPX",
                data=gpx_data,
                file_name=f"runroute_{selected + 1}.gpx",
                mime="application/gpx+xml",
                use_container_width=True,
                type="primary",
            )
        with action_cols[1]:
            if st.button("Сохранить маршрут", type="primary", use_container_width=True):
                try:
                    saved_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                    route_data = {
                        "coordinates": route.get("coordinates", []),
                        "altitudes": route.get("altitudes", []),
                        "profile": route.get("profile", []),
                        "distance_km": distance_km,
                        "estimated_time_min": estimated_time_min,
                        "elevation_gain_m": elevation_gain_m,
                        "difficulty": route.get("difficulty"),
                        "elevation_source": route.get("elevation_source"),
                        "elevation_errors": route.get("elevation_errors", []),
                        "elevation_unavailable": route.get("elevation_unavailable", False),
                        "elevation_status": route.get("elevation_status"),
                        "elevation_samples_available": route.get("elevation_samples_available"),
                        "elevation_samples_requested": route.get("elevation_samples_requested"),
                        "elevation_coverage": route.get("elevation_coverage"),
                        "difficulty_status": route.get("difficulty_status"),
                        "difficulty_note": route.get("difficulty_note"),
                        "start": list(st.session_state.start),
                        "saved_at": saved_at,
                    }
                    saved_id = save_road(
                        int(selected_user_id),
                        route_data,
                        distance_km,
                        elevation_gain_m,
                    )
                    workout_points = []
                    coordinates = route.get("coordinates") or []
                    altitudes = route.get("altitudes") or []
                    for index, coordinate in enumerate(coordinates):
                        altitude = altitudes[index] if index < len(altitudes) else None
                        workout_points.append([coordinate[1], coordinate[0], altitude])
                    save_workout(
                        int(selected_user_id),
                        distance_km,
                        int(round(float(estimated_time_min or 0) * 60)),
                        workout_points,
                    )
                    append_saved_route_workout(int(selected_user_id), route, saved_id)
                    st.session_state["saved_route_notice"] = (
                        f"Маршрут сохранён в профиле №{selected_number}. "
                        "Аналитика и персональный ориентир сложности обновлены."
                    )
                except Exception as exc:
                    st.error(f"Не удалось сохранить маршрут: {exc}")
                else:
                    st.rerun()
    else:
        st.info("Задайте параметры маршрута и нажмите «Построить маршруты».")


with analytics_tab:
    st.subheader(f"Персональная аналитика — тестовый профиль №{selected_number}")
    stats = get_user_training_stats(selected_user_id)
    summary_cols = st.columns(4)
    summary_cols[0].metric("Тренировок и маршрутов", stats["workouts_count"])
    summary_cols[1].metric("Общая дистанция", f"{stats['total_distance_km']:.2f} км")
    summary_cols[2].metric(
        "Общее время",
        f"{stats['total_duration_sec'] // 3600} ч {(stats['total_duration_sec'] % 3600) // 60} мин",
    )
    summary_cols[3].metric("Средняя скорость", f"{stats['average_speed_kmh']:.2f} км/ч")
    st.caption(
        f"В истории: {stats['initial_workouts_count']} исходных тренировок FitRec + "
        f"{stats['saved_routes_count']} сохранённых маршрутов RunRoute."
    )

    elevation_cols = st.columns(2)
    with elevation_cols[0]:
        st.metric(
            "Типичная сложность по истории пользователя",
            elevation_baseline["difficulty"] or "Нет данных",
        )
    with elevation_cols[1]:
        st.metric(
            "Средний набор на километр",
            f"{elevation_baseline['average_gain_per_km']:.1f} м/км"
            if elevation_baseline["average_gain_per_km"] is not None
            else "Нет данных",
        )
    st.caption(elevation_baseline["message"])

    history_rows = workout_history_rows(selected_user_id)
    if history_rows:
        st.subheader("История тренировок")
        history_figure = go.Figure()
        history_figure.add_trace(
            go.Bar(
                x=[row["№"] for row in history_rows],
                y=[row["Дистанция, км"] for row in history_rows],
                marker_color=["#16a34a" if row["Источник"] == "RunRoute" else "#3b82f6" for row in history_rows],
                hovertext=[f"{row['Дата']} · {row['Источник']}" for row in history_rows],
                hoverinfo="text+y",
                name="Дистанция",
            )
        )
        history_figure.update_layout(
            xaxis_title="Номер тренировки",
            yaxis_title="Дистанция, км",
            height=300,
            margin=dict(l=20, r=20, t=20, b=35),
            showlegend=False,
        )
        st.plotly_chart(history_figure, use_container_width=True, key="analytics_workout_history_chart")
        st.dataframe(history_rows, use_container_width=True, hide_index=True)
    else:
        st.info("В выбранном профиле пока нет тренировок.")

    st.divider()
    st.subheader("Сохранённые маршруты")
    saved_rows = get_saved_roads(int(selected_user_id))
    if saved_rows:
        parsed_saved = []
        for row in saved_rows:
            try:
                saved_data = json.loads(row[1])
            except (TypeError, json.JSONDecodeError):
                continue
            saved_data.setdefault("distance_km", row[2])
            saved_data.setdefault("elevation_gain_m", row[3])
            parsed_saved.append((row[0], saved_data))

        if parsed_saved:
            saved_ids = [item[0] for item in parsed_saved]
            saved_by_id = {item[0]: item[1] for item in parsed_saved}
            selected_saved_id = st.selectbox(
                "Выберите сохранённый маршрут",
                saved_ids,
                format_func=lambda route_id: (
                    f"Маршрут #{route_id} — "
                    f"{saved_by_id[route_id].get('distance_km', 0):.2f} км — "
                    f"{saved_by_id[route_id].get('difficulty') or 'сложность не определена'}"
                ),
            )
            saved_route = saved_by_id[selected_saved_id]
            start_point = saved_route.get("start")
            if not start_point and saved_route.get("coordinates"):
                start_point = saved_route["coordinates"][0]
            if not start_point:
                start_point = (51.4778, 0.0)
            saved_route["estimated_time_min"] = saved_route.get("estimated_time_min") or 0
            saved_route["profile"] = saved_route.get("profile") or []
            saved_route["altitudes"] = saved_route.get("altitudes") or [None] * len(saved_route.get("coordinates", []))
            if saved_route.get("elevation_unavailable") or not saved_route["profile"]:
                saved_route["difficulty"] = "Не определена"

            saved_metric_cols = st.columns(4)
            saved_metric_cols[0].metric("Длина", f"{saved_route.get('distance_km', 0):.2f} км")
            saved_metric_cols[1].metric("Время", f"~{saved_route.get('estimated_time_min', 0)} мин")
            saved_metric_cols[2].metric(
                "Набор высоты",
                f"{saved_route['elevation_gain_m']:.0f} м"
                if saved_route.get("elevation_gain_m") is not None
                else "Нет данных",
            )
            saved_metric_cols[3].metric("Сложность", saved_route.get("difficulty") or "Не определена")
            if saved_route.get("elevation_unavailable"):
                st.info("Для этого сохранённого маршрута высотные данные не были получены. Сложность не определена.")

            st_folium(
                make_map(float(start_point[0]), float(start_point[1]), [saved_route], 0),
                width=None,
                height=470,
                returned_objects=[],
            )
            st.subheader("Профиль высот сохранённого маршрута")
            st.plotly_chart(
                elevation_figure(saved_route),
                use_container_width=True,
                key=f"saved_route_elevation_profile_{selected_saved_id}",
            )
            saved_gpx = route_to_gpx(saved_route, f"RunRoute_saved_{selected_saved_id}")
            st.download_button(
                "Скачать GPX этого маршрута",
                data=saved_gpx,
                file_name=f"runroute_saved_{selected_saved_id}.gpx",
                mime="application/gpx+xml",
            )
        else:
            st.info("Не удалось прочитать данные сохранённых маршрутов.")
    else:
        st.info("Сохранённых маршрутов пока нет. Постройте маршрут и нажмите «Сохранить маршрут» на первой вкладке.")
