# LlamaIndex integration for YDB

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)](pyproject.toml)
[![PyPI](https://img.shields.io/pypi/v/llama-index-ydb?label=PyPI&logo=pypi)](https://pypi.org/project/llama-index-ydb/)
[![Tests](https://github.com/ydb-platform/llama-index-ydb/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/ydb-platform/llama-index-ydb/actions/workflows/tests.yml)
[![Lint and type checking](https://github.com/ydb-platform/llama-index-ydb/actions/workflows/lint.yml/badge.svg?branch=main)](https://github.com/ydb-platform/llama-index-ydb/actions/workflows/lint.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue)](LICENSE)

Use [YDB](https://ydb.tech) as a vector store for LlamaIndex.

The [basic Jupyter notebook](examples/basic_example.ipynb) shows how to store a
few text fragments in YDB and retrieve them with vector search, metadata filters,
and HybridRank.

The [YDB documentation search demo](examples/ydb-docs-demo/README.md) compares
vector search, BM25, and HybridRank on the same query in a local web app.

## Install from this repository

```bash
pip install .
```

## Development

Run the integration tests against the local YDB instance defined in the
repository's Docker Compose file. From the repository root, run

```bash
uv sync --locked
docker compose up --wait --wait-timeout 120
uv run --locked pytest
docker compose down
```

Unit tests also run without YDB. When the database is unreachable, pytest skips
the integration tests. Run `uv run --locked mypy` to check the package's type
annotations and `uv build` to build the package.

## Usage

```python
from llama_index.vector_stores.ydb import YDBVectorStore

vector_store = YDBVectorStore(
    host="localhost",
    port=2136,
    database="/local",
    table_name="my_nodes",
    embed_dim=1536,
)
```

### Authentication

Pass `credentials` to `YDBVectorStore` alongside the connection settings shown
above. Omit it for anonymous access. For a TLS endpoint, set `secure=True`.

**Username and password**

```python
import os

vector_store = YDBVectorStore(credentials={
    "username": os.environ["YDB_USER"],
    "password": os.environ["YDB_PASSWORD"],
})
```

**Access token**

```python
import os

vector_store = YDBVectorStore(credentials={"token": os.environ["YDB_TOKEN"]})
```

**Service account key**

Load the authorized key file as a JSON object.

```python
import json

with open("authorized_key.json", encoding="utf-8") as key_file:
    vector_store = YDBVectorStore(credentials={"service_account_json": json.load(key_file)})
```

**YDB Python SDK credentials**

Pass a credentials object directly. For example, on a Yandex Cloud VM with an
attached service account, use the metadata service.

```python
import ydb.iam

vector_store = YDBVectorStore(credentials=ydb.iam.MetadataUrlCredentials())
```

## Metadata filters

Pass LlamaIndex `MetadataFilters` to the retriever. Any top-level metadata key
can appear in a filter, including keys added after the table was created.

```python
from llama_index.core import VectorStoreIndex
from llama_index.core.vector_stores.types import FilterOperator, MetadataFilter, MetadataFilters
from llama_index.vector_stores.ydb import YDBVectorStore

store = YDBVectorStore(
    table_name="my_nodes",
    indexed_metadata_keys={("lang", "Utf8"), ("year", "Int64")},
)
filters = MetadataFilters(filters=[
    MetadataFilter(key="lang", value="ru"),
    MetadataFilter(key="year", operator=FilterOperator.GTE, value=2024),
])
index = VectorStoreIndex.from_vector_store(store, embed_model=embed_model)
results = index.as_retriever(filters=filters, similarity_top_k=5).retrieve("payment error")
```

`indexed_metadata_keys` is optional. Each pair specifies the type of filter
values for a key (`Utf8`, `Int64`, or `Double`). For other keys the store infers
the type from the filter value. The first filter on a configured key creates
or reuses one YDB JSON index on the entire `metadata` column. It covers existing
rows and new keys automatically. YDB can use it for eligible predicates, such
as equality. Other predicates can require a table scan.
[YDB JSON index selection](https://ydb.tech/docs/en/yql/reference/syntax/select/json_index?version=main)

Filters support comparisons, `IN` and `NIN`, array membership (`CONTAINS`,
`ANY`, `ALL`), substring matching, and `IS_EMPTY` (missing, null, or an empty
array). Combine filters with `AND`, `OR`, or unary `NOT`. Keys are literal names,
so a dot in a key is part of its name. Integer filter values must be between
`-(2**53 - 1)` and `2**53 - 1` for exact JSON number comparisons.

All search modes accept `VectorStoreQuery.node_ids` (node IDs) and
`VectorStoreQuery.doc_ids` (source document IDs, stored in `ref_doc_id`).
For example, `index.as_retriever(doc_ids=["report-2025"])` searches chunks
from that document. A `MetadataFilter` on `doc_id`, `document_id`, or
`ref_doc_id` compares the value in `node.metadata`. For these keys, as well
as `_node_content` and `_node_type`, the store reads the original value
from the serialized node, so the JSON index cannot accelerate that comparison.
An ID can match any entry in its list. When both lists and metadata filters are
supplied, a result must satisfy all three restrictions. An empty or omitted
ID list leaves that dimension unrestricted.

In `DEFAULT` mode the store computes exact vector scores over the filtered rows,
even with `index_enabled=True`. BM25 continues to use the fulltext index.
Hybrid search applies ID and metadata filters after candidate fusion and may return
fewer than `hybrid_top_k` nodes. Increase the branch candidate counts when a
selective filter leaves too few matches.
[YDB hybrid search](https://ydb.tech/docs/en/dev/hybrid-search?version=main)

`get_nodes` and `delete_nodes` also accept `filters`, including in their async
variants. Passing both `node_ids` and `filters` selects their intersection.

## Fulltext and hybrid search

`text_search` and its alias `sparse` require a `fulltext_relevance` index on
the `text` column. YDB's `FulltextScore` uses the index's term statistics to
compute BM25 scores.

Set `fulltext_index_enabled=True` for BM25 search. Native YDB hybrid search
requires `hybrid_search_enabled=True`, `index_enabled=True`, and
`fulltext_index_enabled=True`. A hybrid query raises `ValueError` if either
index flag is off. The store creates missing indexes on the first query that
needs them and reuses indexes with the configured names. It indexes existing
rows in the same table.

Pass the embedding model used to populate the table to
`VectorStoreIndex.from_vector_store`. Its output dimension must match
`embed_dim`.

```python
from llama_index.core import VectorStoreIndex

vector_store = YDBVectorStore(
    table_name="my_nodes",
    index_enabled=True,
    fulltext_index_enabled=True,
    hybrid_search_enabled=True,
)
index = VectorStoreIndex.from_vector_store(vector_store, embed_model=embed_model)

lexical = index.as_retriever(
    vector_store_query_mode="text_search", similarity_top_k=5
)
hybrid = index.as_retriever(
    vector_store_query_mode="hybrid",
    similarity_top_k=20,
    sparse_top_k=20,
    hybrid_top_k=5,
    alpha=0.5,
)
lexical_results = lexical.retrieve("payment error E104")
hybrid_results = hybrid.retrieve("payment error E104")
```

`text_search` (also available as `sparse`) uses the text query and returns BM25
scores. `sparse_top_k` defaults to `similarity_top_k`.
`hybrid` uses the same text and its embedding. It uses reciprocal rank fusion
with `alpha` as the vector weight and `1 - alpha` as the text weight.
`similarity_top_k` and `sparse_top_k` select the candidate count for each branch.
`hybrid_top_k` defaults to `similarity_top_k` and limits the final result.
Hybrid results are ordered by YDB and have `similarities=None`.
Both modes are available through `query()` and `aquery()`.

`DEFAULT` uses an exact vector scan by default. Set `index_enabled=True` to
use the vector index for unfiltered searches.

### YDB server configuration

The server must support
[fulltext indexes on an `Utf8` primary key](https://ydb.tech/docs/en/dev/fulltext-indexes?version=main)
and, for hybrid queries, [`HybridRank`](https://ydb.tech/docs/en/dev/hybrid-search?version=main).

On YDB 26.3.1.16 RC, both capabilities are disabled by default. Enable them
in the YDB server configuration. [Fulltext flag](https://github.com/ydb-platform/ydb/blob/26.3.1.16-rc/ydb/core/protos/feature_flags.proto#L330-L333) · [Hybrid search setting](https://github.com/ydb-platform/ydb/blob/26.3.1.16-rc/ydb/core/protos/table_service_config.proto#L549)

```yaml
feature_flags:
  enable_fulltext_index_row_id: true
table_service_config:
  enable_hybrid_search: true
```

For fulltext-only search, enable `enable_fulltext_index_row_id`. The
`enable_hybrid_search` setting is required for hybrid queries on this release
candidate. The `trunk` build used for local testing enables both by default.

For indexed metadata filters on 26.3.1.16 RC, enable
`feature_flags.enable_json_index`, `feature_flags.enable_json_index_auto_select`,
and `feature_flags.enable_fulltext_index_row_id`. These enable JSON index
creation, optimizer selection, and indexing with the store's `Utf8` primary key.
Filtering without an index only requires the YQL JSON functions.
[YDB 26.3.1.16 RC feature flags](https://github.com/ydb-platform/ydb/blob/26.3.1.16-rc/ydb/core/protos/feature_flags.proto)
