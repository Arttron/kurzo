"""Tests for multi_search module (fake-based, no real KbRegistry)."""
from dataclasses import dataclass

from kit.multi_search import multi_excerpts, multi_retrieve


# ── Fakes ────────────────────────────────────────────────────────────

@dataclass
class Chunk:
    id: int
    doc: str
    source: str
    heading: str
    text: str


class FakeIndex:
    def __init__(self, chunks, evidence=()):
        self._chunks = chunks
        self._evidence = list(evidence)

    def retrieve(self, _q):
        return list(self._chunks)

    def evidence_chunks(self, _run):
        return list(self._evidence)


class FakeScorer:
    def __init__(self, score_map):
        self._score_map = score_map
        self.called = False

    def score(self, _q, texts):
        self.called = True
        return [self._score_map[t] for t in texts]


class RaisingScorer:
    """Scorer that raises on any call — proves it was NOT called."""

    def score(self, _q, _texts):
        raise RuntimeError("Scorer should not have been called")


class FakeRegistry:
    def __init__(self, kbs, indexes, scorer=None):
        self._kbs = kbs  # dict id -> meta dict
        self._indexes = indexes  # dict id -> FakeIndex
        self.scorer = scorer

    def get(self, kb_id):
        return self._kbs.get(kb_id)

    def index(self, kb_id):
        return self._indexes[kb_id]


# ── Helpers ──────────────────────────────────────────────────────────

def _chunk(id_, text, source="file.pdf · p.1", doc="file.pdf", heading=""):
    return Chunk(id=id_, text=text, source=source, doc=doc, heading=heading)


def _kb(name, top_k=5):
    return {"name": name, "top_k": top_k}


# ── Tests: multi_retrieve ───────────────────────────────────────────

def test_single_kb_returns_chunks_in_order_no_scorer():
    c1, c2 = _chunk(1, "text1"), _chunk(2, "text2")
    idx = FakeIndex([c1, c2])
    reg = FakeRegistry({"a": _kb("A")}, {"a": idx}, scorer=RaisingScorer())
    pairs = multi_retrieve(reg, ["a"], "q")
    assert pairs == [("a", c1), ("a", c2)]


def test_unknown_id_ignored():
    reg = FakeRegistry({"a": _kb("A")}, {"a": FakeIndex([])})
    assert multi_retrieve(reg, ["unknown"], "q") == []


def test_duplicate_ids_dropped():
    c1 = _chunk(1, "t")
    idx = FakeIndex([c1])
    reg = FakeRegistry({"a": _kb("A")}, {"a": idx})
    pairs = multi_retrieve(reg, ["a", "a", "a"], "q")
    assert len(pairs) == 1


def test_two_kbs_with_scorer_sorted_by_score():
    ca = _chunk(1, "ta")
    cb = _chunk(2, "tb")
    idx_a = FakeIndex([ca])
    idx_b = FakeIndex([cb])
    # "tb" scores higher → cb first
    scorer = FakeScorer({"ta": 0.3, "tb": 0.9})
    reg = FakeRegistry(
        {"a": _kb("A"), "b": _kb("B")},
        {"a": idx_a, "b": idx_b},
        scorer=scorer,
    )
    pairs = multi_retrieve(reg, ["a", "b"], "q")
    assert pairs[0] == ("b", cb)
    assert pairs[1] == ("a", ca)


def test_two_kbs_without_scorer_round_robin():
    ca1, ca2 = _chunk(1, "a1"), _chunk(2, "a2")
    cb1 = _chunk(3, "b1")
    idx_a = FakeIndex([ca1, ca2])
    idx_b = FakeIndex([cb1])
    reg = FakeRegistry(
        {"a": _kb("A"), "b": _kb("B")},
        {"a": idx_a, "b": idx_b},
        scorer=None,
    )
    pairs = multi_retrieve(reg, ["a", "b"], "q")
    # round-robin: a[0], b[0], a[1]
    assert pairs == [("a", ca1), ("b", cb1), ("a", ca2)]


def test_cap_at_max_top_k():
    # kb a: top_k=2, 3 chunks; kb b: top_k=3, 3 chunks → cap = 3
    ca = [_chunk(i, f"a{i}") for i in range(1, 4)]
    cb = [_chunk(i, f"b{i}") for i in range(4, 7)]
    reg = FakeRegistry(
        {"a": _kb("A", top_k=2), "b": _kb("B", top_k=3)},
        {"a": FakeIndex(ca), "b": FakeIndex(cb)},
    )
    pairs = multi_retrieve(reg, ["a", "b"], "q")
    assert len(pairs) == 3


def test_empty_kb_ids():
    reg = FakeRegistry({"a": _kb("A")}, {"a": FakeIndex([])})
    assert multi_retrieve(reg, [], "q") == []


# ── Tests: multi_excerpts ───────────────────────────────────────────

def test_excerpts_labels_and_numbering():
    c1, c2 = _chunk(1, "t1", source="file.pdf · p.1"), _chunk(2, "t2", source="file.pdf · p.2")
    reg = FakeRegistry(
        {"a": _kb("Name A")},
        {"a": FakeIndex([c1, c2])},
    )
    ex = multi_excerpts(reg, ["a"], "q", run=None)
    assert len(ex) == 2
    assert ex[0].n == 1
    assert ex[0].source == "Name A · file.pdf · p.1"
    assert ex[1].n == 2
    assert ex[1].source == "Name A · file.pdf · p.2"


def test_with_run_discrepancy_excerpts_first_and_numbering():
    """Discrepancy excerpts come first; evidence + retrieved follow; numbering is continuous."""
    c_ev = _chunk(7, "evidence text", source="inv.pdf · p.3", doc="inv.pdf")
    c1 = _chunk(1, "t1", source="file.pdf · p.1")
    c2 = _chunk(2, "t2", source="file.pdf · p.2")

    run = {
        "results": [
            {
                "order_no": "ORD-001",
                "discrepancies": [
                    {
                        "type": "amount_mismatch",
                        "kind": "suma",
                        "line": "X",
                        "expected": "1",
                        "actual": "2",
                        "difference": "1",
                        "expected_source": "s1",
                        "actual_source": "s2",
                    }
                ],
            }
        ]
    }

    # Evidence chunk id=7 is also returned by retrieve → should appear only once
    reg = FakeRegistry(
        {
            "a": _kb("Name A"),
            "reconcile": _kb("Suderinimo dokumentai"),
        },
        {
            "a": FakeIndex([]),
            "reconcile": FakeIndex([c_ev, c1, c2], evidence=[c_ev]),
        },
    )

    ex = multi_excerpts(reg, ["reconcile"], "q", run=run)

    # discrepancy_excerpts produces 3 excerpts (expected_source, actual_source, summary)
    disc_count = 3
    assert ex[0].n == 1
    assert ex[-1].n == len(ex)
    # evidence chunk (id=7) appears once, after discrepancy excerpts
    ev_start = disc_count  # 0-indexed
    assert ex[ev_start].text == "evidence text"
    assert ex[ev_start].source == "Suderinimo dokumentai · inv.pdf · p.3"
    # remaining retrieved chunks
    assert ex[ev_start + 1].text == "t1"
    assert ex[ev_start + 2].text == "t2"
    total = disc_count + 1 + 2  # 3 disc + 1 evidence + 2 retrieved
    assert len(ex) == total
