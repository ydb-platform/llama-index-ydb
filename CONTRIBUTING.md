# Contributing

Contributions to the YDB integration for LlamaIndex are welcome. Open an issue
for a substantial API or architecture change before implementing it.

## Bringing in the initial implementation

Create a feature branch from `main`, in this repository or in your fork of
`ydb-platform/llama-index-ydb`, and open a pull request against `main` here.

Move the contents of the existing
`llama-index-integrations/vector_stores/llama-index-vector-stores-ydb/` package
to the root of this repository. The initial package layout is:

```text
llama_index/
  py.typed
  vector_stores/
    ydb/
      __init__.py
      base.py
tests/
pyproject.toml
uv.lock
README.md
LICENSE
```

Use `llama-index-vector-stores-ydb` as the distribution name and
`llama_index.vector_stores.ydb` as the import namespace. Keep `llama_index` a
namespace package so it can coexist with `llama-index-core` and other
integrations.

Adapt the package metadata and links to this repository. Preserve the existing
repository license and retain copyright notices and license files for imported
code. Include installation, connection, and search examples in the README with
the implementation.

GitHub cannot retarget the existing pull request in the LlamaIndex fork to this
independent repository. Create a new pull request here and link the original
review in its description:
<https://github.com/Tim00tiM/llama_index_ydb_integration/pull/1>.

## Development

The commands in this section apply once `pyproject.toml`, `uv.lock`, and the
implementation have been added.

Use Python 3.10 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --locked --dev
uv run ruff check llama_index tests
uv run black --check llama_index tests
uv run pytest tests
uv build --no-sources
```

Run `uv lock` and commit the updated `uv.lock` when dependencies change.
Use `uv run black llama_index tests` to apply formatting.

## Testing with YDB

Tests should keep pure unit tests independent of a running database. Integration
tests should use disposable tables and clean up after themselves.

For local integration tests, start a disposable YDB instance:

```bash
docker run -d --name llama-index-ydb-test --hostname localhost \
  -p 127.0.0.1:2136:2136 \
  -e YDB_USE_IN_MEMORY_PDISKS=true \
  ydbplatform/local-ydb:trunk \
  --enable-feature-flag enable_fulltext_index_row_id \
  --enable-feature-flag enable_rebuild_index
```

Wait until the container is healthy:

```bash
docker inspect --format '{{.State.Health.Status}}' llama-index-ydb-test
```

Then run the tests:

```bash
YDB_HOST=localhost YDB_PORT=2136 YDB_DATABASE=/local uv run pytest tests
```

The `trunk` image follows YDB development. Full-text indexes on string keys and
vector index rebuilding may require the feature flags shown above. Describe
server requirements and supported search modes in the package documentation.

Remove the disposable instance after testing:

```bash
docker rm -f llama-index-ydb-test
```

The CI workflow checks repository changes now. Once a Python package is present,
it also runs formatting, lint, and integration tests on Python 3.10 and 3.13,
builds the distribution, and checks that the wheel can be imported in an isolated
environment.

## Documentation and pull requests

Write documentation and public API descriptions in English. Update the README
and examples when public APIs, configuration, limitations, or migration steps
change. For a bug fix that restores the documented behavior, update documentation
when an existing workaround or explanation becomes outdated.

Keep pull request descriptions focused on the problem, the resulting behavior,
and any compatibility or migration details needed for review. Link related
issues and earlier reviews where applicable.

Package publication and the first release are managed separately from the
initial implementation pull request.
