from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PDF_DIR = DATA_DIR / "pdfs"
DB_PATH = DATA_DIR / "actas.db"

# Páginas iniciales de la Facultad Interdisciplinaria de Ingeniería.
START_URLS = [
    "https://fi-ing.unison.mx/historial-de-acuerdos-de-sesiones-del-h-consejo-divisional-de-ingenieria-2018-2023/",
    "https://fi-ing.unison.mx/consejo-divisional/",
]

USER_AGENT = "BuscadorActasUniversidad/1.0 (proyecto academico)"
REQUEST_TIMEOUT = 20
REQUEST_DELAY = 0.8
MAX_PAGES = 100  # límite de páginas HTML por cada URL registrada
MAX_DEPTH = 4
