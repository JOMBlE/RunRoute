import streamlit as st
from streamlit_folium import st_folium
from config import FITREC_PATH
from database import init_db
from fitrec_import import import_from_json
from recommendation import get_demo_average_speed
from routes import generate_routes
from visualization import make_map, elevation_figure
from gpx_tools import route_to_gpx

st.set_page_config(page_title='RunRoute',page_icon='🏃',layout='wide')
st.title('RunRoute — генератор круговых беговых маршрутов')
st.write('Укажите старт, дистанцию или время и желаемую сложность.')

@st.cache_resource
def prepare_data():
    init_db()
    return import_from_json(FITREC_PATH)

try:
    import_info=prepare_data()
    speed=get_demo_average_speed()
except Exception as exc:
    st.error(f'Не удалось подготовить базу тренировок: {exc}')
    st.stop()

with st.sidebar:
    st.header('Параметры маршрута')
    lat=st.number_input('Широта старта',value=51.4778,format='%.6f')
    lon=st.number_input('Долгота старта',value=0,format='%.6f')
    mode=st.radio('Что задать?', ['Дистанцию','Время'])
    if mode=='Дистанцию':
        target_km=st.number_input('Длина, км',min_value=1.0,max_value=40.0,value=5.0,step=0.5)
        target_time=None
    else:
        target_time=st.number_input('Время, минут',min_value=10,max_value=360,value=35,step=5)
        target_km=round(speed*target_time/60,2)
    difficulty=st.selectbox('Сложность', ['Автоматически','Лёгкая','Средняя','Сложная'])
    build=st.button('Построить маршруты',type='primary',use_container_width=True)

if 'routes' not in st.session_state: st.session_state.routes=None
if build:
    try:
        status = st.status('Начинаем построение маршрутов...', expanded=True)
        def update_status(message):
            status.write(message)
        st.session_state.routes=generate_routes(
            lat, lon, target_km, difficulty, speed,
            stage_callback=update_status
        )
        st.session_state.start=(lat,lon)
        st.session_state.selected=0
        status.update(label='Построение завершено', state='complete', expanded=False)
    except Exception as exc:
        try:
            status.update(label='Не удалось построить маршруты', state='error', expanded=True)
        except Exception:
            pass
        st.error(f'Не удалось построить маршрут: {exc}')

routes=st.session_state.routes
if routes:
    st.caption(f"Найдено вариантов: {len(routes)} из 3. Выберите наиболее подходящий маршрут.")
    if len(routes) < 3:
        st.warning("Получилось найти меньше трёх подходящих разных маршрутов. Попробуйте увеличить допустимую дистанцию или выбрать другую сложность.")
    options=[f"Вариант {i+1} — {r['distance_km']:.2f} км" for i,r in enumerate(routes)]
    selected=st.radio('Выберите маршрут',range(len(routes)),format_func=lambda i:options[i],horizontal=True,
                      index=st.session_state.get('selected',0))
    st.session_state.selected=selected
    route=routes[selected]
    c1,c2,c3=st.columns(3)
    c1.metric('Длина',f"{route['distance_km']:.2f} км")
    c2.metric('Время',f"~{route['estimated_time_min']} мин")
    c3.metric('Набор высоты',f"{route['elevation_gain_m']:.0f} м" if route['elevation_gain_m'] is not None else 'Нет данных')
    st.write(f"**Сложность:** {route['difficulty']}")
    if route.get('difficulty_warning'):
        st.warning(route['difficulty_warning'])
    st_folium(make_map(*st.session_state.start,routes,selected),width=None,height=520,returned_objects=[])
    if route.get('elevation_unavailable'):
        st.warning('Высоты временно недоступны. Маршрут построен без данных о рельефе; набор высоты и сложность по рельефу не определены.')
    st.subheader('Профиль высот')
    st.plotly_chart(elevation_figure(route),use_container_width=True)
    if route.get('profile'):
        st.caption(f"Источник высот: {route.get('elevation_source') or 'внешний сервис'}")
    else:
        st.info('Профиль высот появится, когда сервисы высот снова станут доступны.')
        with st.expander('Подробности получения высот'):
            for message in route.get('elevation_errors', []):
                st.write(message)
    gpx=route_to_gpx(route,f'RunRoute_variant_{selected+1}')
    st.download_button('Скачать GPX',data=gpx,file_name=f'runroute_{selected+1}.gpx',mime='application/gpx+xml')
else:
    st.info('Сначала задайте параметры слева и нажмите «Построить маршруты».')

