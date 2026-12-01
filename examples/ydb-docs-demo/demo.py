"""Search and maintain the dedicated YDB documentation demo table."""

import argparse
import asyncio
import json
import os
from contextlib import closing, nullcontext
from itertools import islice
from pathlib import Path

import ydb_dbapi
from llama_index.core import VectorStoreIndex
from llama_index.core.indices.vector_store.retrievers import VectorIndexRetriever
from llama_index.core.schema import QueryBundle
from llama_index.core.vector_stores.types import MetadataFilter, MetadataFilters
from llama_index.vector_stores.ydb import YDBVectorStore
from tqdm import tqdm

from corpus import demo_page, manifest, page_nodes
from embedding import LocalE5

TABLE = "demo_ydb_docs_ru_26_3_e5_small"
MODES = [("default", "Векторный"), ("text_search", "BM25"), ("hybrid", "HybridRank")]


def connection_options():
    return {
        "host": os.getenv("YDB_HOST", "localhost"),
        "port": int(os.getenv("YDB_PORT", "2136")),
        "database": os.getenv("YDB_DATABASE", "/local"),
    }


def indexed_page_paths():
    with closing(
        ydb_dbapi.connect(**connection_options())
    ) as conn, conn.cursor() as cursor:
        cursor.execute(
            f"SELECT DISTINCT ref_doc_id FROM `{TABLE}` WHERE ref_doc_id IS NOT NULL"
        )
        return sorted(row[0] for row in cursor.fetchall())


def open_store(*, exact=False):
    return YDBVectorStore(
        **connection_options(),
        table_name=TABLE,
        embed_dim=384,
        index_enabled=not exact,
        fulltext_index_enabled=True,
        hybrid_search_enabled=not exact,
        index_config_clusters=12,
        index_config_levels=1,
        index_tree_search_top_size=6,
        indexed_metadata_keys={("section", "Utf8")},
    )


def ingest(store, catalog, pages, model):
    count = 0
    with tqdm(
        total=len(pages),
        disable=None,
        dynamic_ncols=True,
        postfix="0 фр.",
        bar_format=(
            "Страницы {n_fmt}/{total_fmt} {percentage:3.0f}% |{bar:12}| "
            "[{elapsed}<{remaining}]{postfix} · {desc}"
        ),
    ) as progress:
        for page in pages:
            path = page["path"]
            progress.set_description_str(path)
            nodes = iter(page_nodes(page, catalog))
            while batch := list(islice(nodes, 24)):
                vectors = model.get_text_embedding_batch([node.text for node in batch])
                for node, vector in zip(batch, vectors, strict=True):
                    node.embedding = vector
                store.add(batch)
                count += len(batch)
                progress.set_postfix_str(f"{count} фр.")
            progress.update(1)
            if progress.disable:
                print(f"{count:5}  {path}", flush=True)
    return count


def rankers(
    store,
    model,
    *,
    k,
    candidates,
    alpha,
    section="",
    document="",
    node_ids=(),
    dense_store=None,
):
    filters = (
        MetadataFilters(filters=[MetadataFilter(key="section", value=section)])
        if section
        else None
    )
    index = VectorStoreIndex.from_vector_store(store, embed_model=model)
    for mode, label in MODES:
        selected = index
        if mode == "default" and dense_store is not None:
            selected = VectorStoreIndex.from_vector_store(
                dense_store, embed_model=model
            )
        hybrid = mode == "hybrid"
        yield label, VectorIndexRetriever(
            index=selected,
            vector_store_query_mode=mode,
            filters=filters,
            node_ids=list(node_ids),
            doc_ids=[document] if document else None,
            similarity_top_k=candidates if hybrid else k,
            sparse_top_k=candidates if hybrid else k,
            hybrid_top_k=k,
            alpha=alpha,
        )


def compare(store, model, text, *, exact=False, **options):
    bundle = QueryBundle(query_str=text, embedding=model.get_query_embedding(text))
    with closing(open_store(exact=True)) if exact else nullcontext(None) as dense_store:
        return [
            (label, retriever.retrieve(bundle))
            for label, retriever in rankers(
                store, model, dense_store=dense_store, **options
            )
        ]


async def evaluate(store, model, k):
    """Evaluate async retrieval against hand-picked reference pages."""
    cases = json.loads(Path(__file__).with_name("questions.json").read_text())
    ranks = {label: [] for _, label in MODES}
    try:
        for case in cases:
            bundle = QueryBundle(
                query_str=case["query"],
                embedding=await model.aget_query_embedding(case["query"]),
            )
            for label, retriever in rankers(
                store, model, k=k, candidates=max(20, k), alpha=0.5
            ):
                hits = await retriever.aretrieve(bundle)
                rank = next(
                    (
                        i
                        for i, hit in enumerate(hits, 1)
                        if hit.node.ref_doc_id in case["pages"]
                    ),
                    0,
                )
                ranks[label].append(rank)
            print(
                case["query"],
                *(f"{label}={values[-1] or '—'}" for label, values in ranks.items()),
                sep=" | ",
            )
    finally:
        await store.aclose()
    for label, values in ranks.items():
        hit_rate = sum(bool(v) for v in values) / len(values)
        mrr = sum(1 / v for v in values if v) / len(values)
        print(f"{label}: Hit@{k}={hit_rate:.2f}, MRR@{k}={mrr:.2f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("ingest", help="Download and index the full snapshot")
    source = load.add_mutually_exclusive_group()
    source.add_argument("--all", action="store_true", help="Full snapshot (default)")
    source.add_argument(
        "--demo", action="store_true", help="Only the search and index articles"
    )
    source.add_argument("--page", help="Path from manifest.json")
    score = commands.add_parser("evaluate", help="Compare retrieval on questions.json")
    score.add_argument("-k", type=int, choices=range(1, 11), default=5)
    commands.add_parser("rebuild", help="Build or rebuild the ANN index")
    for command in ("show", "delete-node", "delete-page"):
        commands.add_parser(command).add_argument("id")
    commands.add_parser("clear").add_argument(
        "--confirm", choices=[TABLE], required=True
    )
    web = commands.add_parser("serve")
    web.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    if args.command == "serve":
        from web import create_app

        create_app().run(host="127.0.0.1", port=args.port, threaded=False)
        return
    with closing(open_store()) as store:
        if args.command == "ingest":
            catalog = manifest()
            pages = catalog["pages"]
            if args.page:
                pages = [p for p in pages if p["path"] == args.page]
                if not pages:
                    parser.error("Такой страницы нет в локальном корпусе")
            elif args.demo:
                pages = [p for p in pages if demo_page(p)]
            count = ingest(store, catalog, pages, LocalE5())
            print(f"{len(pages)} страниц, {count} фрагментов")
        elif args.command == "evaluate":
            asyncio.run(evaluate(store, LocalE5(), args.k))
        elif args.command == "rebuild":
            store.rebuild_vector_index()
        elif args.command == "show":
            for node in store.get_nodes(node_ids=[args.id]):
                print(node.node_id, node.metadata["url"], node.text, sep="\n")
        elif args.command == "delete-node":
            store.delete_nodes(node_ids=[args.id])
        elif args.command == "delete-page":
            store.delete(args.id)
        elif args.command == "clear":
            store.clear()


if __name__ == "__main__":
    main()
