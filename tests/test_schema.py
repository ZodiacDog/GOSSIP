# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""gossip.schema.json agrees with the validator, except for the rules JSON Schema cannot express."""

import json
from pathlib import Path

import pytest

import corpus
import gossip as G

jsonschema = pytest.importorskip("jsonschema")
SCHEMA = json.loads((Path(__file__).resolve().parent.parent / "gossip.schema.json").read_text(encoding="utf-8"))
V = jsonschema.Draft202012Validator(SCHEMA)

# Documented in the schema description and SPECIFICATION.md.
SCHEMA_CANNOT_EXPRESS = {
    "file_name_too_long",  # 255 UTF-8 bytes (JSON Schema counts characters)
    "file_size_mismatch",  # size must equal the decoded data length
    "file_duplicate",  # names must be unique
    "json_lone_surrogate",  # rejected while parsing, before validation
    "json_lone_trailing_surrogate",
}


def test_schema_is_valid_draft_2020_12():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


def test_good_records_match_schema():
    for raw in corpus.good_records(30):
        rec = json.loads(G.render_json(G.validate_record(raw)))
        assert not list(V.iter_errors(rec)), raw["gossip_id"]


def test_bad_json_inputs_fail_schema_except_documented_rules():
    accepted = set()
    checked = 0
    for name, data in corpus.bad_inputs():
        try:
            obj = json.loads(data.decode("utf-8"))
        except (ValueError, RecursionError):
            continue
        checked += 1
        if V.is_valid(obj):
            accepted.add(name)
    assert checked > 60
    assert accepted == SCHEMA_CANNOT_EXPRESS
