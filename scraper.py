import hashlib
import os
import re
import time
from collections import deque
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag, unquote

import requests
from bs4 import BeautifulSoup

from config import PDF_DIR, USER_AGENT, REQUEST_TIMEOUT, REQUEST_DELAY, MAX_PAGES, MAX_DEPTH
from database import get_sources, get_document_by_url, save_document, update_document_file

KEYWORDS = ("acta", "actas", "consejo", "historial", "acuerdo", "acuerdos", "colegio")

def clean_url(url):
    url, _fragment = urldefrag(url)
    return url.strip()

def is_pdf_url(url):
    return urlparse(url).path.lower().endswith(".pdf")

def is_relevant_page(url, anchor_text=""):
    value = (url + " " + anchor_text).lower()
    return any(word in value for word in KEYWORDS)

def safe_filename(name):
    name = unquote(name).split("?")[0].split("/")[-1]
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return name or "documento.pdf"

def unique_path(original_name, digest):
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    clean = safe_filename(original_name)
    candidate = PDF_DIR / clean
    if not candidate.exists():
        return candidate
    # Si ya existe el mismo contenido, reutilizamos el archivo.
    try:
        existing_hash = hashlib.sha256(candidate.read_bytes()).hexdigest()
        if existing_hash == digest:
            return candidate
    except OSError:
        pass
    stem, suffix = candidate.stem, candidate.suffix
    candidate = PDF_DIR / f"{stem}_{digest[:10]}{suffix}"
    counter = 2
    while candidate.exists():
        candidate = PDF_DIR / f"{stem}_{digest[:10]}_{counter}{suffix}"
        counter += 1
    return candidate

def download_pdf(session, source_url, pdf_url, link_text):
    existing = get_document_by_url(pdf_url)
    # Solo se omite si está registrado Y el archivo realmente existe en la carpeta.
    if existing and Path(existing["local_path"]).is_file():
        return "omitido (ya descargado)"

    time.sleep(REQUEST_DELAY)  # pausa razonable también entre descargas
    try:
        response = session.get(pdf_url, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        content = response.content
        if not content.startswith(b"%PDF"):
            return "omitido (la respuesta no parece ser un PDF)"
        digest = hashlib.sha256(content).hexdigest()
        path = unique_path(urlparse(pdf_url).path, digest)
        if not path.exists():
            path.write_bytes(content)
        if existing:
            update_document_file(existing["id"], path.name, str(path.resolve()), digest)
            return f"re-descargado (faltaba el archivo): {path.name}"
        save_document(
            source_url=source_url,
            pdf_url=pdf_url,
            link_text=(link_text or Path(path).stem).strip(),
            filename=path.name,
            local_path=str(path.resolve()),
            sha256=digest,
        )
        return f"descargado: {path.name}"
    except requests.RequestException as exc:
        return f"error de descarga: {exc}"
    except OSError as exc:
        return f"error al guardar el archivo: {exc}"

def crawl():
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    report = []

    for source in get_sources():
        total_pages = 0  # el límite MAX_PAGES aplica a cada URL registrada
        root_url = clean_url(source["url"])
        root_host = urlparse(root_url).netloc.lower()
        queue = deque([(root_url, 0, root_url)])
        visited = set()

        while queue and total_pages < MAX_PAGES:
            current_url, depth, original_source = queue.popleft()
            current_url = clean_url(current_url)
            if current_url in visited or depth > MAX_DEPTH:
                continue
            if urlparse(current_url).netloc.lower() != root_host:
                continue
            visited.add(current_url)

            if is_pdf_url(current_url):
                result = download_pdf(session, original_source, current_url, Path(urlparse(current_url).path).stem)
                report.append(f"{current_url}: {result}")
                continue

            try:
                response = session.get(current_url, timeout=REQUEST_TIMEOUT)
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").lower()
                if "html" not in content_type and not response.text.lstrip().lower().startswith(("<!doctype html", "<html")):
                    continue
                soup = BeautifulSoup(response.text, "html.parser")
                total_pages += 1

                for anchor in soup.find_all("a", href=True):
                    href = clean_url(urljoin(current_url, anchor["href"]))
                    text = anchor.get_text(" ", strip=True) or Path(urlparse(href).path).stem
                    if is_pdf_url(href):
                        result = download_pdf(session, original_source, href, text)
                        report.append(f"{text} ({href}): {result}")
                    elif (
                        urlparse(href).netloc.lower() == root_host
                        and is_relevant_page(href, text)
                        and depth < MAX_DEPTH
                        and href not in visited
                    ):
                        queue.append((href, depth + 1, original_source))

            except requests.RequestException as exc:
                report.append(f"{current_url}: error de página: {exc}")
            except Exception as exc:
                report.append(f"{current_url}: error inesperado: {exc}")

            time.sleep(REQUEST_DELAY)

    if not report:
        report.append("No se encontraron enlaces PDF nuevos. Revisa las URLs registradas.")
    return report
