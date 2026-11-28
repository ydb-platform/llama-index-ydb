# Testing Setup

Start a local YDB instance for integration tests. With
`YDB_USE_IN_MEMORY_PDISKS=true`, stopping YDB clears its storage in RAM.
Create a fresh container for the next run.

```bash
docker run -d --rm --name llama-index-ydb-test --hostname localhost \
  -p 127.0.0.1:2136:2136 \
  -e YDB_USE_IN_MEMORY_PDISKS=true \
  ydbplatform/local-ydb:trunk
```

The tested `trunk` image supports fulltext indexes on `Utf8` primary keys,
`HybridRank`, and `REBUILD INDEX` with its default configuration. For YDB
26.3.1.16 RC, enable both fulltext indexes on `Utf8` keys and hybrid search
using the [YDB server configuration](../README.md#ydb-server-configuration).

Wait for the container to report `healthy`, then run the tests from the
repository root.

```bash
docker inspect --format '{{.State.Health.Status}}' llama-index-ydb-test
uv run --locked pytest
```

The tests connect to `localhost:2136` and database `/local` by default. Set
`YDB_HOST`, `YDB_PORT`, or `YDB_DATABASE` to use another instance. When the
configured server is unreachable, pytest skips tests that require YDB.

Use `docker stop llama-index-ydb-test` to stop YDB. Docker removes the container
automatically because it was started with `--rm`.
