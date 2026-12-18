from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / 'data'
OUTPUT_DIR = BASE_DIR / 'output'
DB_PATH = BASE_DIR / 'runroute.db'
FITREC_PATH = DATA_DIR / 'fitrec_data.json'
USER_ANALYTICS_PATH = DATA_DIR / 'user_analytics.json'
DEFAULT_SPEED_KMH = 9.0
MAX_ROUTE_OPTIONS = 3
ELEVATION_API = 'https://api.opentopodata.org/v1/srtm90m'


OVERPASS_URL = 'https://maps.mail.ru/osm/tools/overpass/api'
