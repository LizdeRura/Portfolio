from tests.conftest import auth_headers

ALICE_ACC = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
BOB_ACC = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"


def test_tc05_rbac_boundaries(client):
    # Unauthenticated request -> 401
    assert client.get("/api/v1/accounts").status_code == 401

    alice = auth_headers(client, "alice@demo.bank")
    auditor = auth_headers(client, "auditor@demo.bank")

    # Customer cannot view audit logs or freeze accounts
    assert client.get("/api/v1/audit-logs", headers=alice).status_code == 403
    assert (
        client.patch(
            f"/api/v1/accounts/{BOB_ACC}/status",
            headers=alice,
            json={"status": "FROZEN", "reason": "Unauthorized attempt"},
        ).status_code
        == 403
    )

    # Customer cannot view another customer's statement
    assert client.get(f"/api/v1/accounts/{BOB_ACC}/statement", headers=alice).status_code == 403

    # Auditor can view statements and audit logs, but cannot freeze accounts
    assert client.get(f"/api/v1/accounts/{ALICE_ACC}/statement", headers=auditor).status_code == 200
    assert client.get("/api/v1/audit-logs", headers=auditor).status_code == 200
    assert (
        client.patch(
            f"/api/v1/accounts/{ALICE_ACC}/status",
            headers=auditor,
            json={"status": "FROZEN", "reason": "Auditor cannot mutate"},
        ).status_code
        == 403
    )
