# LlamaIndex integration for YDB

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![CI](https://github.com/ydb-platform/llama-index-ydb/actions/workflows/ci.yml/badge.svg)](https://github.com/ydb-platform/llama-index-ydb/actions/workflows/ci.yml)

Use [YDB](https://ydb.tech/) as a search and storage backend for
[LlamaIndex](https://developers.llamaindex.ai/python/framework/).

## Status

The initial Python integration is under development. This repository currently
contains the project setup; the implementation will arrive in a separate pull
request. An installable package and usage examples will be documented when the
implementation is merged.

## Initial scope

The first package, `llama-index-vector-stores-ydb`, will provide a
`YDBVectorStore` through the `llama_index.vector_stores.ydb` namespace:

- Exact and approximate vector search.
- Full-text search with BM25 ranking.
- Native hybrid search combining text and vector results in YDB.
- Synchronous and asynchronous operations through the LlamaIndex vector store API.

Embedding models are configured in the application. YDB stores the documents,
metadata, and vectors and executes search queries.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the repository layout, development
workflow, and instructions for bringing in the initial implementation.

Use [GitHub issues](https://github.com/ydb-platform/llama-index-ydb/issues) to
report bugs or propose features.

## Related projects and documentation

- [YDB documentation](https://ydb.tech/docs/en/)
- [YDB vector indexes](https://ydb.tech/docs/en/dev/vector-indexes?version=main)
- [YDB full-text indexes](https://ydb.tech/docs/en/dev/fulltext-indexes?version=main)
- [YDB hybrid search](https://ydb.tech/docs/en/dev/hybrid-search?version=main)
- [LlamaIndex documentation](https://developers.llamaindex.ai/python/framework/)
- [YDB integration for LangChain](https://github.com/ydb-platform/langchain-ydb)

## License

[Apache License 2.0](LICENSE).
