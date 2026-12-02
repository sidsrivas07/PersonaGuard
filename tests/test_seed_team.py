import os
import sqlite3
import subprocess
import sys


def test_seed_team_reset_isolated_database(tmp_path):
    db_path = tmp_path / "team.db"
    env = {**os.environ, "PERSONAGUARD_DB_PATH": str(db_path), "DEMO_MODE": "cached",
           "JWT_SECRET": "test-secret-32-characters-long-12345"}
    result = subprocess.run([sys.executable, "-m", "backend.seed_team", "--reset", "--member", "2"],
                            env=env, capture_output=True, text=True, check=True)
    assert "Seeded 1 fake demo account" in result.stdout
    connection = sqlite3.connect(db_path)
    try:
        account_id = connection.execute("SELECT id FROM accounts WHERE email='member2@example.invalid'").fetchone()[0]
    finally:
        connection.close()
    user_db = tmp_path / f"team_user_{account_id}.db"
    connection = sqlite3.connect(user_db)
    try:
        assert connection.execute("SELECT count(*) FROM findings").fetchone()[0] == 27
        assert connection.execute("SELECT full_name FROM user_profiles").fetchone()[0] == "Demo Member Two"
        assert connection.execute("SELECT consent_given FROM user_profiles").fetchone()[0] == 0
    finally:
        connection.close()
