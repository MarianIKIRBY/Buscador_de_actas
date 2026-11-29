import Levenshtein
from database import get_connection
from indexer import normalize_text

# ---------------------------------------------------------------------------
# Criterio de búsqueda (también descrito en el README):
#  1. Consulta y fragmentos se normalizan: minúsculas, sin acentos ni signos.
#     Los fragmentos usan la versión normalizada guardada en el índice.
#  2. Si la consulta aparece como palabra/frase exacta dentro del fragmento -> 100.
#     Si aparece pegada dentro de otra palabra (ej. "acuerd" en "acuerdos") -> 90.
#  3. En otro caso se compara con ventanas de palabras del fragmento del mismo
#     tamaño que la consulta (±1 palabra) usando Levenshtein.ratio (0 a 1) y se
#     conserva la mejor ventana. Esto tolera errores de escritura.
#  4. Se descartan fragmentos con puntuación menor a MIN_SCORE y se ordena de
#     mayor a menor similitud.
# ---------------------------------------------------------------------------
MIN_SCORE = 70
SUBSTRING_SCORE = 90.0


def similarity(query_norm, text_norm):
    """Similitud (0-100) entre una consulta ya normalizada y un texto ya normalizado."""
    if not query_norm or not text_norm:
        return 0.0
    if f" {query_norm} " in f" {text_norm} ":
        return 100.0
    if query_norm in text_norm:
        return SUBSTRING_SCORE

    words = text_norm.split()
    n = len(query_norm.split())
    best = 0.0
    for size in sorted({max(1, n - 1), n, n + 1}):
        for i in range(max(1, len(words) - size + 1)):
            window = " ".join(words[i:i + size])
            ratio = Levenshtein.ratio(query_norm, window) * 100
            if ratio > best:
                best = ratio
    return round(best, 2)


def search_documents(query, limit=30):
    query_norm = normalize_text(query or "")
    if not query_norm:
        return []

    with get_connection() as conn:
        rows = conn.execute("""
            SELECT c.original_text, c.normalized_text, c.page_number,
                   d.link_text, d.pdf_url, d.filename
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE d.indexed = 1
        """).fetchall()

    results = []
    for row in rows:
        score = similarity(query_norm, row["normalized_text"])
        if score >= MIN_SCORE:
            results.append({
                "title": row["link_text"],
                "text": row["original_text"],
                "page": row["page_number"],
                "pdf_url": row["pdf_url"],
                "filename": row["filename"],
                "score": score,
            })

    results.sort(key=lambda item: (-item["score"], item["title"], item["page"]))
    return results[:limit]
