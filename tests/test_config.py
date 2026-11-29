"""Config register tests: secrets are encrypted at rest and masked in
every response — including to admins. Rotation never reveals the value."""
from app.security import decrypt_value, mask_value


def test_mask_value_hides_middle():
    assert mask_value("sk-demo-northwind-9f27c1a4") == "sk••••••a4"
    assert mask_value("abc") == "•••"


def test_secret_never_returned_in_full(client, users, admin_headers):
    secret = "sk-live-very-secret-value-12345"
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/config",
                       headers=admin_headers,
                       json={"key": "api_key", "value": secret, "is_secret": True,
                             "category": "integration"})
    assert resp.status_code == 201
    assert secret not in resp.text
    assert resp.json()["value"] == mask_value(secret)
    assert resp.json()["masked"] is True


def test_secret_masked_on_list_for_admin_and_customer(client, users, admin_headers, cust_headers):
    client.post(f"/api/workspaces/{users['ws1'].id}/config", headers=admin_headers,
                json={"key": "db_password", "value": "hunter2-secret", "is_secret": True})
    for headers in (admin_headers, cust_headers):
        resp = client.get(f"/api/workspaces/{users['ws1'].id}/config", headers=headers)
        assert resp.status_code == 200
        assert "hunter2-secret" not in resp.text
        assert resp.json()[0]["value"].startswith("hu")


def test_non_secret_value_returned_in_full(client, users, admin_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/config",
                       headers=admin_headers,
                       json={"key": "api_endpoint", "value": "https://api.example.com/v1",
                             "is_secret": False})
    assert resp.status_code == 201
    assert resp.json()["value"] == "https://api.example.com/v1"
    assert resp.json()["masked"] is False


def test_secret_encrypted_at_rest(client, session, users, admin_headers):
    from app.models import ConfigEntry
    client.post(f"/api/workspaces/{users['ws1'].id}/config", headers=admin_headers,
                json={"key": "api_key", "value": "sk-plain-1234", "is_secret": True})
    row = session.query(ConfigEntry).first()
    assert row.value_enc != "sk-plain-1234"
    assert decrypt_value(row.value_enc) == "sk-plain-1234"


def test_duplicate_key_rejected(client, users, admin_headers):
    client.post(f"/api/workspaces/{users['ws1'].id}/config", headers=admin_headers,
                json={"key": "api_key", "value": "one", "is_secret": True})
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/config", headers=admin_headers,
                       json={"key": "api_key", "value": "two", "is_secret": True})
    assert resp.status_code == 409


def test_rotate_never_reveals_value(client, users, admin_headers):
    r = client.post(f"/api/workspaces/{users['ws1'].id}/config", headers=admin_headers,
                    json={"key": "api_key", "value": "old-secret-1111", "is_secret": True})
    entry_id = r.json()["id"]
    resp = client.patch(f"/api/workspaces/{users['ws1'].id}/config/{entry_id}",
                        headers=admin_headers, json={"value": "new-secret-2222"})
    assert resp.status_code == 200
    assert "new-secret-2222" not in resp.text
    assert "old-secret-1111" not in resp.text
    assert resp.json()["value"] == mask_value("new-secret-2222")


def test_customer_cannot_rotate_or_delete(client, session, users, admin_headers, cust_headers):
    r = client.post(f"/api/workspaces/{users['ws1'].id}/config", headers=admin_headers,
                    json={"key": "api_key", "value": "v", "is_secret": True})
    entry_id = r.json()["id"]
    assert client.patch(f"/api/workspaces/{users['ws1'].id}/config/{entry_id}",
                        headers=cust_headers, json={"value": "x"}).status_code == 403
    assert client.delete(f"/api/workspaces/{users['ws1'].id}/config/{entry_id}",
                         headers=cust_headers).status_code == 403


def test_delete_config_ok(client, users, admin_headers):
    r = client.post(f"/api/workspaces/{users['ws1'].id}/config", headers=admin_headers,
                    json={"key": "temp", "value": "v"})
    resp = client.delete(f"/api/workspaces/{users['ws1'].id}/config/{r.json()['id']}",
                         headers=admin_headers)
    assert resp.status_code == 204
