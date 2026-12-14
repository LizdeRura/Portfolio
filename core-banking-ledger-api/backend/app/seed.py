from decimal import Decimal

from app.db import close_pool, get_connection, init_pool
from app.security import encrypt_pii, hash_password

DEMO_USERS = [
    (
        "11111111-1111-4111-8111-111111111111",
        "alice@demo.bank",
        "DemoPass123!",
        "customer",
        "3276010101990001",
    ),
    (
        "22222222-2222-4222-8222-222222222222",
        "bob@demo.bank",
        "DemoPass123!",
        "customer",
        "3276010202990002",
    ),
    (
        "33333333-3333-4333-8333-333333333333",
        "maker@demo.bank",
        "DemoPass123!",
        "maker",
        "3276010303990003",
    ),
    (
        "44444444-4444-4444-8444-444444444444",
        "auditor@demo.bank",
        "DemoPass123!",
        "auditor",
        "3276010404990004",
    ),
]

DEMO_ACCOUNTS = [
    (
        "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
        "1001000001",
        "11111111-1111-4111-8111-111111111111",
        "IDR",
        Decimal("10000000.00"),
        "ACTIVE",
    ),
    (
        "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
        "1001000002",
        "22222222-2222-4222-8222-222222222222",
        "IDR",
        Decimal("5000000.00"),
        "ACTIVE",
    ),
]


def seed_demo_data() -> None:
    init_pool()
    with get_connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                for user_id, email, password, role, nik in DEMO_USERS:
                    cur.execute(
                        """
                        INSERT INTO users
                            (user_id, email, password_hash, role, encrypted_national_id)
                        VALUES (%s, %s, %s, %s, %s)
                        ON CONFLICT (email) DO NOTHING
                        """,
                        (user_id, email, hash_password(password), role, encrypt_pii(nik)),
                    )

                for acc_id, acc_no, user_id, currency, balance, status in DEMO_ACCOUNTS:
                    cur.execute(
                        """
                        INSERT INTO accounts
                            (account_id, account_number, user_id, currency, balance, status)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (account_number) DO NOTHING
                        """,
                        (acc_id, acc_no, user_id, currency, balance, status),
                    )
    print("Seeded synthetic IDR banking users and accounts.")


if __name__ == "__main__":
    try:
        seed_demo_data()
    finally:
        close_pool()
