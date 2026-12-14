from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

from app.db import get_connection
from app.main import app
from app.seed import seed_demo_data


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        seed_demo_data()
        with get_connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE accounts SET balance = %s, status = 'ACTIVE' WHERE account_number = '1001000001'",
                        (Decimal("10000000.00"),),
                    )
                    cur.execute(
                        "UPDATE accounts SET balance = %s, status = 'ACTIVE' WHERE account_number = '1001000002'",
                        (Decimal("5000000.00"),),
                    )
        yield test_client


def auth_headers(client: TestClient, email: str, password: str = "DemoPass123!"):
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
