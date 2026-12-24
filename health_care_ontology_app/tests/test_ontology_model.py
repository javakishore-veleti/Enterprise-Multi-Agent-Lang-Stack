"""GET /ontology/model returns the class tree, property domains/ranges and counts."""


def test_ontology_model_shape(client):
    resp = client.get("/ontology/model")
    assert resp.status_code == 200
    body = resp.json()
    assert body["totals"]["classes"] == len(body["classes"]) > 0
    assert body["totals"]["object_properties"] == len(body["object_properties"]) > 0
    assert body["totals"]["data_properties"] == len(body["data_properties"]) > 0
    hospital = next(c for c in body["classes"] if c["name"] == "Hospital")
    assert hospital["instance_count"] >= 1
    assert "Thing" not in hospital["parents"]
    has_department = next(p for p in body["object_properties"] if p["name"] == "hasDepartment")
    assert has_department["domain"] == ["Hospital"]
    assert has_department["range"] == ["Department"]
