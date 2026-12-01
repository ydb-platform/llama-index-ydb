"""Read-only browser interface. Maintenance commands live in demo.py."""

from contextlib import closing
from functools import lru_cache

from flask import Flask, abort, render_template, request

from demo import compare, indexed_page_paths, open_store
from embedding import LocalE5
from fetch_docs import page_section


def create_app():
    app = Flask(__name__)
    model = lru_cache(maxsize=1)(LocalE5)

    def integer(name, default, low, high):
        raw = request.args.get(name, str(default))
        try:
            value = int(raw)
        except ValueError:
            abort(400, "Ожидается целое число")
        if not low <= value <= high:
            abort(400, f"{name} должен быть от {low} до {high}")
        return value

    @app.route("/")
    def search():
        q = request.args.get("q", "").strip()
        section = request.args.get("section", "")
        document = request.args.get("document", "").strip()
        raw_ids = request.args.get("nodes", "")
        node_ids = [s.strip() for s in raw_ids.split(",") if s.strip()]
        k = integer("k", 3, 1, 10)
        candidates = integer("candidates", 20, 1, 200)
        weight = integer("weight", 50, 0, 100)
        exact = request.args.get("exact") == "1"
        results, error, status = None, None, 200
        if len(q) > 1000 or len(node_ids) > 100:
            abort(400, "Слишком длинный запрос или список ID")
        pages, sections = [], []
        try:
            pages = indexed_page_paths()
            sections = sorted({page_section(path) for path in pages})
            if (document and document not in pages) or (
                section and section not in sections
            ):
                error, status = (
                    "Выбранная страница или раздел отсутствует в таблице YDB.",
                    400,
                )
            elif not pages:
                error = (
                    "В таблице ещё нет статей. Запустите uv run python demo.py ingest."
                )
            elif q:
                with closing(open_store()) as store:
                    results = compare(
                        store,
                        model(),
                        q,
                        k=k,
                        candidates=candidates,
                        alpha=weight / 100,
                        section=section,
                        document=document,
                        node_ids=node_ids,
                        exact=exact,
                    )
        except Exception:
            app.logger.exception("Search failed")
            error = "Проверьте подключение к YDB, загрузку статей через ingest и наличие файлов модели."
            status = 503
        return (
            render_template(
                "search.html",
                q=q,
                section=section,
                document=document,
                raw_ids=raw_ids,
                node_ids=node_ids,
                k=k,
                candidates=candidates,
                weight=weight,
                exact=exact,
                results=results,
                error=error,
                page_paths=pages,
                groups=sections,
            ),
            status,
        )

    @app.route("/fragment")
    def fragment():
        node_id = request.args.get("id", "")
        if not node_id:
            abort(400)
        with closing(open_store()) as store:
            nodes = store.get_nodes(node_ids=[node_id])
        if not nodes:
            abort(404, "Фрагмент отсутствует в таблице")
        return render_template("fragment.html", node=nodes[0])

    return app
