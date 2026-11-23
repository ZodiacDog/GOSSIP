"""Tests for the Gossip library."""
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gossip import Gossip

DEMO_TXT = ROOT / "DEMO_this_conversation.gossip.txt"
DEMO_JSON = ROOT / "DEMO_this_conversation.gossip"


def _sample() -> Gossip:
    return Gossip(
        topic="Test Topic",
        summary="A short summary of a made-up conversation.",
        source_ai="grok",
        key_points=["Decided to write tests", "Kept claims honest"],
        open_questions=["What next?"],
        continuation="Continue by reviewing the tests.",
    )


def test_json_round_trip(tmp_path):
    g = _sample()
    path = tmp_path / "sample.gossip"
    g.save(path, format="json")
    loaded = Gossip.load(path)
    assert loaded.gossip_id == g.gossip_id
    assert loaded.metadata["topic"] == "Test Topic"
    assert loaded.context["summary"] == g.context["summary"]
    assert loaded.context["key_points"] == g.key_points if hasattr(g, "key_points") else loaded.context["key_points"]
    assert loaded.context["key_points"] == ["Decided to write tests", "Kept claims honest"]
    assert loaded.context["open_questions"] == ["What next?"]
    assert loaded.continuation == "Continue by reviewing the tests."
    assert loaded.metadata["source_ai"] == "grok"


def test_human_readable_round_trip(tmp_path):
    g = _sample()
    path = tmp_path / "sample.txt"
    g.save(path, format="txt")
    loaded = Gossip.load(path)
    assert loaded.gossip_id == g.gossip_id
    assert loaded.metadata["topic"] == "Test Topic"
    assert "short summary" in loaded.context["summary"]
    assert loaded.context["key_points"] == ["Decided to write tests", "Kept claims honest"]
    assert loaded.context["open_questions"] == ["What next?"]
    assert "reviewing the tests" in loaded.continuation
    assert loaded.metadata["source_ai"] == "grok"


def test_load_demo_text():
    g = Gossip.load(DEMO_TXT)
    assert g.gossip_id == "gossip_demo_20251217"
    assert "Building Gossip" in g.metadata["topic"]
    assert "ConvoCheckpoint" in g.context["summary"] or "portable" in g.context["summary"].lower()
    assert len(g.context["key_points"]) >= 5
    assert len(g.context["open_questions"]) >= 3
    assert g.continuation
    assert g.metadata["source_ai"] == "claude"


def test_load_demo_json():
    assert DEMO_JSON.exists(), "JSON demo should be generated from the text demo"
    g = Gossip.load(DEMO_JSON)
    assert g.gossip_id == "gossip_demo_20251217"
    assert "Building Gossip" in g.metadata["topic"]


def test_size_stats_are_not_inverted_compression():
    g = _sample()
    stats = g.get_stats()
    json_size = stats["json_size_bytes"]
    human_size = stats["human_readable_size_bytes"]
    assert json_size > 0 and human_size > 0
    # The text form is a formatted view of the same record, usually larger.
    assert "compression_ratio" not in stats
    rel = stats["json_size_relative_to_text"]
    assert rel.endswith("%")
    percent = float(rel.rstrip("%"))
    expected = json_size / human_size * 100
    assert abs(percent - expected) < 0.15
    # Guard against the old inverted formula (human/json * 100), which
    # reported 400%+ and called it a compression ratio.
    if human_size > json_size:
        assert percent < 100


def test_created_has_timezone():
    g = _sample()
    assert g.created.endswith("Z") or "+" in g.created
