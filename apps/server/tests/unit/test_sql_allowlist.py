"""
Unit tests: Analytics NL->SQL allowlist guard (app/services/sql_allowlist.py).
Security NFR -- the NL->SQL analytics chat feature must never execute anything
beyond a single read-only SELECT against allowlisted tables/columns.
"""
import pytest

from app.services.sql_allowlist import validate_sql, SqlValidationError


def test_valid_select_passes():
    sql = "SELECT model_used, COUNT(*) FROM requests GROUP BY model_used"
    assert validate_sql(sql) == sql


def test_rejects_non_select_statements():
    with pytest.raises(SqlValidationError):
        validate_sql("DELETE FROM requests WHERE 1=1")


def test_rejects_insert():
    with pytest.raises(SqlValidationError):
        validate_sql("INSERT INTO requests (request_id) VALUES ('x')")


def test_rejects_drop_table():
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT * FROM requests; DROP TABLE requests;")


def test_rejects_non_allowlisted_table():
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT * FROM admin_secrets")


def test_rejects_sqlite_master_probe():
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT * FROM sqlite_master")


def test_rejects_multiple_statements():
    with pytest.raises(SqlValidationError):
        validate_sql("SELECT * FROM requests; SELECT * FROM users;")


def test_allows_join_across_allowlisted_tables():
    sql = "SELECT r.request_id, u.tier FROM requests r JOIN users u ON r.user_id = u.user_id"
    assert validate_sql(sql) == sql
