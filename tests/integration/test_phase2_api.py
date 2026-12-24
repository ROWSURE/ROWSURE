from pathlib import Path
import sqlite3
from fastapi.testclient import TestClient
from rowsure.api import create_app, Task
from rowsure.fakes import load_request_page


def test_private_review(tmp_path):
    db = tmp_path / "api.sqlite"
    client = TestClient(create_app(db))

    def upload(data, **attrs):
        return client.post(
            "/v1/pages",
            files={"file": ("fake.png", data)},
            data={"approved": "true", "source": "fictional"} | attrs,
        )

    assert upload(b"no", source="bank").status_code == 422
    assert upload(b"no", approved="false").status_code == 422
    assert upload(b"bad").status_code == 415
    assert upload(b"x" * (10 * 1024 * 1024 + 1)).status_code == 413
    data = Path("fixtures/need_column.png").read_bytes()
    assert upload(data, page_index=1).status_code == 422
    first = upload(data)
    assert first.status_code == 201
    session = first.json()
    token = {"X-Session-Token": session["session_token"], "Idempotency-Key": "one"}
    pid = session["page_id"]
    q, _ = load_request_page("need_column")
    task = q.model_dump(include=set(Task.model_fields)) | dict(page_id=pid)

    def send(task):
        return client.post("/v1/requests", headers=token, json=task)

    post = send(task)
    assert post.status_code == 202
    assert send(task).json() == post.json()
    assert send(task | {"column": "Other"}).status_code == 409
    req = "/v1/requests/" + post.json()["request_id"]
    preview = "/v1/pages/" + pid + "/preview"
    assert client.get(preview, headers=token).status_code == 200
    assert client.get(req, headers={"X-Session-Token": "bad"}).status_code == 404
    res = client.get(req, headers=token).json()
    assert res["decision"]["status"] == "REVIEW" and res["decision"]["reasons"] == ["NEED_COLUMN"]
    url = "/v1/decisions/" + res["decision_id"] + "/resolutions"
    body = dict(action="manual", expected_version=0, value="75500")
    assert client.post(url, headers=token, json=body).status_code == 201
    assert client.post(url, headers=token, json=body).status_code == 409
    client = TestClient(create_app(db))
    assert client.get(req, headers=token).json()["decision"] == res["decision"]
    endpoint = "/v1/sessions/" + session["session_id"]
    assert client.delete(endpoint, headers=token).status_code == 204
    assert client.get(req, headers=token).status_code == 404
    assert client.get(preview, headers=token).status_code == 404
    with sqlite3.connect(db) as conn:
        for name in ("session", "request", "page", "read", "decision", "resolution", "slot"):
            assert conn.execute("SELECT count(*) FROM " + name).fetchone()[0] == 0
