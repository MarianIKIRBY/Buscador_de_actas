import re
import unicodedata
import fitz

from database import get_pending_documents, save_chunks, mark_extraction_error

def normalize_text(text):
    text = text.lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = re.sub(r"[^a-z0-9ñ\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def split_into_chunks(text, max_words=100):
    words = text.split()
    return [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]

def index_pending_documents():
    report = []
    documents = get_pending_documents()

    for doc in documents:
        try:
            pdf = fitz.open(doc["local_path"])
            chunks_to_save = []
            for page_index, page in enumerate(pdf, start=1):
                text = page.get_text("text").strip()
                if not text:
                    continue
                for chunk_index, chunk in enumerate(split_into_chunks(text), start=1):
                    chunks_to_save.append((
                        page_index,
                        chunk_index,
                        chunk,
                        normalize_text(chunk)
                    ))
            pdf.close()

            if not chunks_to_save:
                mark_extraction_error(doc["id"], "No se pudo extraer texto. Puede ser un PDF escaneado; OCR es una mejora opcional.")
                report.append(f"{doc['filename']}: no contiene texto extraíble.")
            else:
                save_chunks(doc["id"], chunks_to_save)
                report.append(f"{doc['filename']}: indexado ({len(chunks_to_save)} fragmentos).")
        except Exception as exc:
            mark_extraction_error(doc["id"], str(exc))
            report.append(f"{doc['filename']}: error al leer PDF: {exc}")

    if not report:
        report.append("No hay documentos pendientes de indexación.")
    return report
