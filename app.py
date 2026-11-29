import os
from flask import Flask, render_template, request, redirect, url_for, flash
from urllib.parse import urlparse

from database import init_db, add_source, get_sources, get_documents, get_stats
from scraper import crawl
from indexer import index_pending_documents
from search_engine import search_documents

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "clave-solo-para-desarrollo")

init_db()

@app.get("/")
def index():
    results = []
    query = ""
    searched = False

    if "q" in request.args:
        query = request.args.get("q", "").strip()
        searched = True
        if not query:
            flash("Escribe una palabra o frase para buscar.", "warning")
        else:
            results = search_documents(query)

    return render_template(
        "index.html",
        sources=get_sources(),
        documents=get_documents(),
        stats=get_stats(),
        results=results,
        query=query,
        searched=searched,
    )

@app.post("/add-url")
def add_url():
    url = request.form.get("url", "").strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        flash("Escribe una URL válida que comience con http:// o https://", "danger")
    elif add_source(url):
        flash("URL agregada correctamente.", "success")
    else:
        flash("Esa URL ya estaba registrada.", "info")
    return redirect(url_for("index"))

@app.post("/crawl")
def run_crawler():
    report = crawl()
    for line in report[:15]:
        flash(line, "info")
    if len(report) > 15:
        flash(f"Se omitieron {len(report) - 15} mensajes adicionales del reporte.", "info")
    return redirect(url_for("index"))

@app.post("/index")
def run_indexer():
    report = index_pending_documents()
    for line in report[:20]:
        flash(line, "info")
    return redirect(url_for("index"))

if __name__ == "__main__":
    app.run(debug=True)
