
import folium
import plotly.graph_objects as go
from branca.element import Element, MacroElement, Template


def make_map(start_lat, start_lon, routes, selected=0):


    m = folium.Map(
        location=[start_lat, start_lon],
        zoom_start=14,
        control_scale=True,
        attributionControl=False,
    )



    m.get_root().header.add_child(Element(
        "<style>\n"
        ".leaflet-control-attribution img,\n"
        ".leaflet-control-attribution .leaflet-attribution-flag,\n"
        ".leaflet-control-attribution a[href*=\"leafletjs.com\"] "
        "{ display: none !important; }\n"
        "</style>"
    ))

    folium.Marker(
        [start_lat, start_lon],
        tooltip='Старт / финиш',
        icon=folium.Icon(color='green'),
    ).add_to(m)

    colors = ['blue', 'red', 'purple']
    for i, route in enumerate(routes):
        folium.PolyLine(
            route['coordinates'],
            color=colors[i % len(colors)],
            weight=5 if i == selected else 3,
            opacity=0.9 if i == selected else 0.55,
            tooltip=f"Маршрут {i + 1}: {route['distance_km']} км",
        ).add_to(m)




    attribution = MacroElement()
    attribution._template = Template(
        "{% macro script(this, kwargs) %}\n"
        "L.control.attribution({prefix: false}).addTo("
        "{{ this._parent.get_name() }});\n"
        "{% endmacro %}"
    )
    attribution.add_to(m)

    return m


def elevation_figure(route):
    profile = route.get('profile', [])
    fig = go.Figure()
    if profile:
        fig.add_trace(go.Scatter(
            x=[p[0] for p in profile],
            y=[p[1] for p in profile],
            mode='lines',
            name='Высота',
        ))
        fig.update_layout(
            xaxis_title='Расстояние по маршруту, км',
            yaxis_title='Высота, м',
            height=260,
            margin=dict(l=20, r=20, t=20, b=30),
        )
    else:
        fig.add_annotation(text='Профиль высот недоступен', showarrow=False)
        fig.update_layout(height=180)
    return fig
