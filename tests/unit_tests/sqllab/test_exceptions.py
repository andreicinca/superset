# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.
from unittest.mock import MagicMock

import pytest

from superset.sqllab.exceptions import sanitize_error_message, SqlLabException

# ---------------------------------------------------------------------------
# sanitize_error_message – unit tests
# ---------------------------------------------------------------------------


test_sanitize_strips_connection_string_data = [
    (
        "(psycopg2.OperationalError) connection to server at "
        '"db.internal.example.com" (10.0.0.5), port 5432 failed: '
        "FATAL: password authentication failed for user "
        '"superset" (Background on this error at: '
        "http://sqlalche.me/e/20/e3q8)",
        True,
    ),
    (
        "postgresql+psycopg2://superset:secret@db.internal.example.com:5432/prod",
        True,
    ),
    (
        "mysql+pymysql://root:pass@10.0.0.5:3306/analytics",
        True,
    ),
]


@pytest.mark.parametrize(
    "raw_msg,should_redact", test_sanitize_strips_connection_string_data
)
def test_sanitize_strips_connection_strings(raw_msg: str, should_redact: bool) -> None:
    sanitized = sanitize_error_message(raw_msg)
    # Connection URIs must be replaced
    assert "://" not in sanitized or "[CONNECTION_STRING_REDACTED]" in sanitized


def test_sanitize_strips_file_paths() -> None:
    raw = (
        'File "/opt/superset/venv/lib/python3.10/site-packages/'
        'sqlalchemy/engine/default.py", line 736, in do_execute'
    )
    sanitized = sanitize_error_message(raw)
    assert "/opt/superset" not in sanitized
    assert "[TRACEBACK_REDACTED]" in sanitized or "[PATH_REDACTED]" in sanitized


def test_sanitize_strips_host_port() -> None:
    raw = "Could not connect to my-db-host.internal.corp:5432"
    sanitized = sanitize_error_message(raw)
    assert "my-db-host.internal.corp:5432" not in sanitized
    assert "[HOST_REDACTED]" in sanitized


def test_sanitize_preserves_safe_messages() -> None:
    safe_msg = "(sqlite3.OperationalError) no such table: nonexistent_table_xyz"
    sanitized = sanitize_error_message(safe_msg)
    assert "no such table: nonexistent_table_xyz" in sanitized


def test_sanitize_strips_windows_paths() -> None:
    raw = r"Error at C:\Users\admin\AppData\sqlalchemy\engine.py"
    sanitized = sanitize_error_message(raw)
    assert r"C:\Users" not in sanitized
    assert "[PATH_REDACTED]" in sanitized


def test_sanitize_handles_empty_string() -> None:
    assert sanitize_error_message("") == ""


def test_sanitize_handles_multiple_patterns() -> None:
    raw = (
        "could not connect to postgresql+psycopg2://"
        "admin:pw@db.internal.example.com:5432/mydb "
        'at File "/app/venv/lib/sqlalchemy/engine.py", line 100'
    )
    sanitized = sanitize_error_message(raw)
    assert "postgresql+psycopg2://" not in sanitized
    assert "[CONNECTION_STRING_REDACTED]" in sanitized
    assert "[TRACEBACK_REDACTED]" in sanitized


# ---------------------------------------------------------------------------
# SqlLabException._get_reason – integration with sanitization
# ---------------------------------------------------------------------------


def test_get_reason_sanitizes_connection_uri_in_exception() -> None:
    """_get_reason must sanitize connection URIs from str(exception)."""
    raw_exc = Exception(
        "could not connect to postgresql+psycopg2://superset:secret"
        "@db.internal.example.com:5432/prod "
        "(Background on this error at: http://sqlalche.me/e/20/e3q8)"
    )
    reason = SqlLabException._get_reason(exception=raw_exc)
    # Connection URIs must be replaced
    assert "postgresql+psycopg2://" not in reason
    assert "[CONNECTION_STRING_REDACTED]" in reason
    # The http reference URI is also redacted
    assert "http://sqlalche.me" not in reason


def test_get_reason_preserves_explicit_reason_message() -> None:
    """When reason_message is provided, it should be returned as-is."""
    reason = SqlLabException._get_reason(reason_message="table not found")
    assert reason == ": table not found"


def test_get_reason_returns_empty_when_no_args() -> None:
    assert SqlLabException._get_reason() == ""


def test_get_reason_uses_get_message_attr() -> None:
    """If exception has get_message(), use that (and sanitize it)."""
    exc = MagicMock(spec=[])
    exc.get_message = MagicMock(
        return_value="error at postgresql://u:p@host.internal.corp:5432/db"
    )
    reason = SqlLabException._get_reason(exception=exc)
    assert "postgresql://" not in reason
    assert "[CONNECTION_STRING_REDACTED]" in reason


def test_get_reason_uses_message_attr() -> None:
    """If exception has .message, use that (and sanitize it)."""
    exc = MagicMock(spec=[])
    exc.message = "failure at mysql+pymysql://root:pw@db.prod.internal.corp:3306/app"
    reason = SqlLabException._get_reason(exception=exc)
    assert "mysql+pymysql://" not in reason
    assert "[CONNECTION_STRING_REDACTED]" in reason
