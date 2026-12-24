"""Offline tests for the Diagnosis -> MultiMillionOntologyConcept linker."""

from services.diagnosis_linker import (
    VECTOR_INDEX,
    link_diagnoses,
)


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def __iter__(self):
        return iter(self._rows)

    def single(self):
        return self._rows[0] if self._rows else None

    def consume(self):
        return None


class FakeSession:
    """Answers the three query shapes the linker uses."""

    def __init__(self, diagnoses, nearest_by_vector):
        self.diagnoses = diagnoses
        self.nearest_by_vector = nearest_by_vector
        self.writes = []
        self.index_calls = []

    def run(self, query, **params):
        if "MATCH (d:Diagnosis)" in query and "RETURN d.code" in query:
            return FakeResult(self.diagnoses)
        if "queryNodes" in query:
            self.index_calls.append(params["index"])
            concept = self.nearest_by_vector[params["vector"][0]]
            return FakeResult([concept] if concept else [])
        if "MERGE (d)-[r:MAPS_TO]" in query:
            self.writes.append(params)
            return FakeResult([])
        raise AssertionError(f"unexpected query: {query}")


def fake_embed(text):
    # One-dimensional vectors keyed by the diagnosis name, for easy lookup.
    return [float(len(text))]


def test_links_above_threshold_and_skips_below():
    diagnoses = [
        {"code": "I10", "name": "Hypertension"},
        {"code": "J45", "name": "Asthma"},
    ]
    nearest = {
        len("Hypertension"): {"concept": "Hypertension", "score": 0.91},
        len("Asthma"): {"concept": "RespiratoryDisease", "score": 0.42},
    }
    session = FakeSession(diagnoses, nearest)

    summary = link_diagnoses(session, fake_embed)

    assert summary == {"diagnoses": 2, "linked": 1, "skipped": 1, "min_score": 0.6}
    assert session.writes == [{"code": "I10", "concept": "Hypertension", "score": 0.91}]
    assert set(session.index_calls) == {VECTOR_INDEX}


def test_no_concept_found_is_skipped():
    session = FakeSession([{"code": "N39.0", "name": "Urinary tract infection"}],
                          {len("Urinary tract infection"): None})

    summary = link_diagnoses(session, fake_embed)

    assert summary["linked"] == 0 and summary["skipped"] == 1
    assert session.writes == []


def test_min_score_is_configurable():
    session = FakeSession([{"code": "E11", "name": "Diabetes"}],
                          {len("Diabetes"): {"concept": "Diabetes", "score": 0.5}})

    assert link_diagnoses(session, fake_embed, min_score=0.4)["linked"] == 1
    session2 = FakeSession([{"code": "E11", "name": "Diabetes"}],
                           {len("Diabetes"): {"concept": "Diabetes", "score": 0.5}})
    assert link_diagnoses(session2, fake_embed, min_score=0.6)["linked"] == 0


def test_no_diagnoses_is_a_noop():
    session = FakeSession([], {})
    assert link_diagnoses(session, fake_embed) == {
        "diagnoses": 0, "linked": 0, "skipped": 0, "min_score": 0.6,
    }
