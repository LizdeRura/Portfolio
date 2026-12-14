import psycopg
import pytest

from app.db import get_connection
from app.security import decrypt_pii


def test_tc06_pii_encrypted_at_rest_and_db_triggers_block_mutation(client):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT encrypted_national_id FROM users WHERE email = 'alice@demo.bank'"
            )
            ciphertext = cur.fetchone()["encrypted_national_id"]
            assert ciphertext != "3276010101990001"
            assert decrypt_pii(ciphertext) == "3276010101990001"

            # Insert a test audit row, then verify UPDATE and DELETE are blocked by trigger
            cur.execute(
                """
                INSERT INTO audit_logs
                    (actor_id, actor_role, action, resource_type, resource_id, metadata_json)
                VALUES
                    ('11111111-1111-4111-8111-111111111111', 'system', 'TEST_IMMUTABILITY', 'system', '0', '{}'::jsonb)
                RETURNING audit_id
                """
            )
            audit_id = cur.fetchone()["audit_id"]
            conn.commit()

            with pytest.raises(psycopg.errors.RaiseException):
                cur.execute(
                    "UPDATE audit_logs SET action = 'TAMPERED' WHERE audit_id = %s",
                    (audit_id,),
                )
            conn.rollback()

            with pytest.raises(psycopg.errors.RaiseException):
                cur.execute("DELETE FROM audit_logs WHERE audit_id = %s", (audit_id,))
            conn.rollback()
