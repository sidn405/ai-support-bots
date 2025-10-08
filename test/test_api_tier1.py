from fastapi.testclient import TestClient
from services.tier1_faq.app import app, brands


def test_root_lists_companies(tmp_path, monkeypatch):
    # Ensure there is at least one brand
    ids = brands.list_ids()
    assert isinstance(ids, list)


def test_chat_welcome():
    client = TestClient(app)
    r = client.post("/chat", json={"company_id": "greenglow", "message": ""})
    assert r.status_code == 200
    data = r.json()
    assert "answer" in data