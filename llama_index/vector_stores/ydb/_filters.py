"""Translate LlamaIndex node, document, and metadata restrictions into YQL."""

import json
import math
from collections.abc import Iterable, Sequence
from typing import Any

import ydb
from llama_index.core.vector_stores.types import (
    FilterCondition,
    FilterOperator,
    MetadataFilter,
    MetadataFilters,
)

_SCALAR_TYPES = {str: "Utf8", int: "Int64", float: "Double"}
# node_to_metadata_dict replaces these top-level keys after serializing the node.
_NODE_FIELDS = {"doc_id", "document_id", "ref_doc_id", "_node_content", "_node_type"}
_COMPARISONS = {
    FilterOperator.EQ: "==",
    FilterOperator.NE: "!=",
    FilterOperator.GT: ">",
    FilterOperator.GTE: ">=",
    FilterOperator.LT: "<",
    FilterOperator.LTE: "<=",
}


def metadata_key_types(pairs: Iterable[tuple[str, str]]) -> dict[str, str]:
    types: dict[str, str] = {}
    for key, kind in pairs:
        if not isinstance(key, str) or not key:
            raise ValueError("indexed_metadata_keys requires nonempty string keys")
        if kind not in _SCALAR_TYPES.values():
            raise ValueError(f"Unsupported metadata type {kind!r} for {key!r}")
        if key in types and types[key] != kind:
            raise ValueError(f"Conflicting metadata types for {key!r}")
        types[key] = kind
    return types


def _literal(value: str) -> str:
    # Quoted JSON member names and YQL string literals each need their own escaping.
    return json.dumps(value, ensure_ascii=False)


class NodePredicate:
    """A WHERE expression and its DB-API parameters, shared by all query modes."""

    def __init__(
        self,
        filters: MetadataFilters | None,
        key_types: dict[str, str],
        node_ids: Sequence[str] | None = None,
        doc_ids: Sequence[str] | None = None,
        *,
        hybrid_search: bool = False,
    ) -> None:
        self.params: dict[str, tuple[Any, ydb.PrimitiveType | ydb.ListType]] = {}
        clauses = []
        if filters and filters.filters:
            clauses.append(self._group(filters, key_types))
        for column, parameter, ids in (
            ("node_id", "$node_ids", node_ids),
            ("ref_doc_id", "$doc_ids", doc_ids),
        ):
            if ids:
                # A primary-key IN lookup can prevent YDB from planning HybridRank.
                # Keep ID membership a scalar filter on the fused candidates.
                if hybrid_search:
                    clauses.append(f"DictContains(ToSet({parameter}), `{column}`)")
                else:
                    clauses.append(f"`{column}` IN {parameter}")
                self.params[parameter] = (
                    [str(value) for value in ids],
                    ydb.ListType(ydb.PrimitiveType.Utf8),
                )
        self.sql = " AND ".join(clauses)

    @property
    def declarations(self) -> str:
        return "".join(
            f"DECLARE {name} AS {kind};\n" for name, (_, kind) in self.params.items()
        )

    def _group(self, group: MetadataFilters, key_types: dict[str, str]) -> str:
        if not group.filters:
            raise ValueError("Nested metadata filter groups must not be empty")
        clauses = [
            (
                self._group(item, key_types)
                if isinstance(item, MetadataFilters)
                else self._leaf(item, key_types)
            )
            for item in group.filters
        ]
        condition = group.condition or FilterCondition.AND
        if condition == FilterCondition.NOT:
            if len(clauses) != 1:
                raise ValueError("NOT requires exactly one metadata filter")
            return f"(NOT {clauses[0]})"
        joiner = " AND " if condition == FilterCondition.AND else " OR "
        return "(" + joiner.join(clauses) + ")"

    def _bind(self, key: str, value: Any, kind: str | None) -> str:
        actual = _SCALAR_TYPES.get(type(value))
        if actual is None or (
            kind and actual != kind and (actual, kind) != ("Int64", "Double")
        ):
            raise ValueError(
                f"Invalid filter value for {key!r} (expected {kind or 'a scalar'})"
            )
        # YDB converts numeric JsonPath variables to Double.
        if actual == "Int64" and abs(value) >= 2**53:
            raise ValueError("Integer filter exceeds the exact JSON number range")
        if actual == "Double" and not math.isfinite(value):
            raise ValueError("Metadata filter numbers must be finite")
        name = f"$mf{len(self.params)}"
        self.params[name] = (value, ydb.PrimitiveType[kind or actual])
        return name

    def _leaf(self, item: MetadataFilter, key_types: dict[str, str]) -> str:
        document = "`metadata`"
        root = "strict $."
        if item.key in _NODE_FIELDS:
            document = "CAST(JSON_VALUE(`metadata`, 'strict $._node_content' RETURNING Utf8) AS Json)"
            root = "strict $.metadata."
        path = root + _literal(item.key)
        kind = key_types.get(item.key)
        op, value = item.operator, item.value

        def exists(suffix: str, binding: str = "") -> str:
            args = f" PASSING {binding} AS needle" if binding else ""
            return f"JSON_EXISTS({document}, {_literal(path + suffix)}{args} FALSE ON ERROR)"

        def compare(operator: str, operand: Any, *, array: bool = False) -> str:
            prefix = "[*]" if array else ""
            return exists(
                f"{prefix} ? (@ {operator} $needle)",
                self._bind(item.key, operand, kind),
            )

        if op in _COMPARISONS:
            return compare(_COMPARISONS[op], value)
        if op == FilterOperator.CONTAINS:
            return compare("==", value, array=True)
        if op in (
            FilterOperator.IN,
            FilterOperator.NIN,
            FilterOperator.ANY,
            FilterOperator.ALL,
        ):
            if not isinstance(value, list):
                raise ValueError(f"{op.value} requires a list of filter values")
            array = op in (FilterOperator.ANY, FilterOperator.ALL)
            conjunction = op in (FilterOperator.NIN, FilterOperator.ALL)
            if not value:
                if op == FilterOperator.ALL:
                    return exists(' ? (@.type() == "array")')
                return exists("") if op == FilterOperator.NIN else "FALSE"
            operator = "!=" if op == FilterOperator.NIN else "=="
            predicates = [compare(operator, v, array=array) for v in value]
            return "(" + (" AND " if conjunction else " OR ").join(predicates) + ")"
        if op == FilterOperator.IS_EMPTY:
            empty = exists(' ? (@ == null || (@.type() == "array" && @.size() == 0))')
            return f"(NOT {exists('')} OR {empty})"
        if op in (FilterOperator.TEXT_MATCH, FilterOperator.TEXT_MATCH_INSENSITIVE):
            if not isinstance(value, str) or kind not in (None, "Utf8"):
                raise ValueError("Text matching requires a string key and value")
            string_path = _literal(path + ' ? (@.type() == "string")')
            expr = f"JSON_VALUE({document}, {string_path} RETURNING Utf8)"
            needle = self._bind(item.key, value, "Utf8")
            if op == FilterOperator.TEXT_MATCH_INSENSITIVE:
                expr, needle = (
                    f"Unicode::ToLower({expr})",
                    f"Unicode::ToLower({needle})",
                )
            return f"(COALESCE(String::Contains({expr}, {needle}), FALSE))"
        raise NotImplementedError(f"Unsupported metadata filter operator: {op}")
