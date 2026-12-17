# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Michael L. McKnight (ML), ML Innovations Research Lab
# Gossip · contributor: Korg (AI assistant)
"""Seeded property and mutation tests (standard library only, reproducible)."""

import json
import random

import pytest

import corpus
import gossip as G

SEEDS = [1, 7, 42, 1217, 2026]


@pytest.mark.parametrize("seed", SEEDS)
def test_random_records_round_trip(seed):
    rng = random.Random(seed)
    for i in range(60):
        rec = G.validate_record(corpus.random_record(rng, seed * 1000 + i))
        j, t = G.render_json(rec), G.render_text(rec)
        assert G.parse_bytes(j.encode()) == rec
        assert G.parse_bytes(t.encode()) == rec
        assert G.parse_bytes(t.replace("\n", "\r\n").encode()) == rec
        assert json.loads(j) == rec


def _mutate(rng: random.Random, data: bytes) -> bytes:
    b = bytearray(data)
    for _ in range(rng.randint(1, 4)):
        op = rng.randrange(4)
        pos = rng.randrange(len(b) + 1)
        if op == 0 and b:
            del b[min(pos, len(b) - 1)]
        elif op == 1:
            b[pos:pos] = bytes([rng.randrange(256)])
        elif op == 2 and b:
            b[min(pos, len(b) - 1)] = rng.choice(b"\\#\n\r{}[]\":,=\xe2\x95\x90 0aZ")
        else:
            chunk = rng.choice([b"\n## KEY POINTS & DECISIONS\n", b"\n\xe2\x95\x90\n", b"\\", b"\x00", b"\n\xe2\x80\xa2 x\n", b"null", b"1e999"])
            b[pos:pos] = chunk
    return bytes(b)


@pytest.mark.parametrize("seed", SEEDS)
def test_mutated_files_never_crash(seed):
    """Damaged files either load as a valid record or raise GossipError; nothing else."""
    rng = random.Random(seed)
    sources = []
    for raw in corpus.fixed_records()[:8]:
        rec = G.validate_record(raw)
        sources += [G.render_json(rec).encode(), G.render_text(rec).encode()]
    loaded = rejected = 0
    for _ in range(400):
        data = _mutate(rng, rng.choice(sources))
        try:
            rec = G.parse_bytes(data, allow_legacy=False)
        except G.GossipError as e:
            assert e.message and "\n" not in e.message
            rejected += 1
            continue
        loaded += 1
        again = G.parse_bytes(G.render_text(rec).encode())
        assert again == dict(rec, version=G.FORMAT_VERSION)
    assert loaded + rejected == 400 and rejected > 0


@pytest.mark.parametrize("seed", SEEDS)
def test_tricky_lines_survive_text(seed):
    rng = random.Random(seed)
    for i in range(40):
        lines = [rng.choice(corpus.TRICKY_LINES) for _ in range(rng.randint(1, 8))]
        summary = "\n".join(lines) or "x"
        if not summary.strip("\n"):
            summary = "x\n" + summary
        kps = ["\n".join(rng.choice(corpus.TRICKY_LINES) for _ in range(rng.randint(1, 3))) or "k" for _ in range(rng.randint(0, 3))]
        kps = [k if k else "k" for k in kps]
        raw = corpus.rec(f"tl{seed}_{i}", summary=summary, key_points=kps, continuation="\n".join(lines))
        rec = G.validate_record(raw)
        assert G.parse_bytes(G.render_text(rec).encode()) == rec
