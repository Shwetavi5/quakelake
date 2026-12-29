"""Catch differences between the code and the infrastructure before a deploy."""

from pathlib import Path

import pyarrow as pa
from cfnlint.decode import cfn_yaml

from quakelake.transform import SCHEMA

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = cfn_yaml.load(str(ROOT / "infra" / "template.yaml"))
RESOURCES = TEMPLATE["Resources"]

GLUE_TYPES = {
    pa.string(): "string",
    pa.timestamp("ms"): "timestamp",
    pa.date32(): "date",
    pa.float64(): "double",
    pa.int32(): "int",
    pa.bool_(): "boolean",
}


def test_glue_columns_match_the_parquet_schema():
    table = RESOURCES["CuratedTable"]["Properties"]["TableInput"]
    glue = [(c["Name"], c["Type"]) for c in table["StorageDescriptor"]["Columns"]]
    assert glue == [(field.name, GLUE_TYPES[field.type]) for field in SCHEMA]


def test_ingest_role_cannot_delete_or_use_wildcards():
    statements = RESOURCES["IngestRole"]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"]
    for statement in statements:
        actions = statement["Action"]
        for action in [actions] if isinstance(actions, str) else actions:
            assert "*" not in action and "Delete" not in action
        assert statement["Resource"] != "*"
