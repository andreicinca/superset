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
from __future__ import annotations

import logging
import os
import re
from typing import TYPE_CHECKING

from flask_babel import lazy_gettext as _

from superset.errors import SupersetError, SupersetErrorType
from superset.exceptions import SupersetException

logger = logging.getLogger(__name__)

# Patterns that indicate sensitive metadata in error messages
_SENSITIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Database connection URIs (e.g. postgresql://user:pass@host:5432/db)
    (
        re.compile(
            r"[a-zA-Z][a-zA-Z0-9+\-.]*://[^\s'\"]+",
            re.IGNORECASE,
        ),
        "[CONNECTION_STRING_REDACTED]",
    ),
    # Absolute file paths (Unix and Windows)
    (
        re.compile(
            r"(?:/[a-zA-Z0-9_.\-]+){2,}\.py[a-z]?(?:\b|$)"
            r"|[A-Z]:\\(?:[a-zA-Z0-9_.\-]+\\){1,}[a-zA-Z0-9_.\-]+",
        ),
        "[PATH_REDACTED]",
    ),
    # Python traceback file references (File "...", line N)
    (
        re.compile(r'File "[^"]+",\s*line\s*\d+'),
        "[TRACEBACK_REDACTED]",
    ),
    # Host:port patterns (e.g. my-db-host.internal:5432)
    (
        re.compile(
            r"\b(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)+"
            r"[a-zA-Z]{2,}:\d{2,5}\b",
        ),
        "[HOST_REDACTED]",
    ),
]


def sanitize_error_message(message: str) -> str:
    """Strip sensitive metadata from database error messages.

    Removes connection strings, file paths, traceback references, and
    host:port pairs so that raw SQLAlchemy / database-driver exceptions
    do not leak infrastructure details to end users.
    """
    sanitized = message
    for pattern, replacement in _SENSITIVE_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


if TYPE_CHECKING:
    from superset.sqllab.sqllab_execution_context import SqlJsonExecutionContext


class SqlLabException(SupersetException):
    sql_json_execution_context: SqlJsonExecutionContext
    failed_reason_msg: str
    suggestion_help_msg: str | None

    def __init__(  # pylint: disable=too-many-arguments
        self,
        sql_json_execution_context: SqlJsonExecutionContext,
        error_type: SupersetErrorType | None = None,
        reason_message: str | None = None,
        exception: Exception | None = None,
        suggestion_help_msg: str | None = None,
    ) -> None:
        self.sql_json_execution_context = sql_json_execution_context
        self.failed_reason_msg = self._get_reason(reason_message, exception)
        self.suggestion_help_msg = suggestion_help_msg
        if error_type is None:
            if exception is not None:
                if (
                    hasattr(exception, "error_type")
                    and exception.error_type is not None
                ):
                    error_type = exception.error_type
                elif hasattr(exception, "error") and isinstance(
                    exception.error, SupersetError
                ):
                    error_type = exception.error.error_type
            else:
                error_type = SupersetErrorType.GENERIC_BACKEND_ERROR

        super().__init__(self._generate_message(), exception, error_type)

    def _generate_message(self) -> str:
        msg = _(
            "Failed to execute %(query)s",
            query=self.sql_json_execution_context.get_query_details(),
        )
        if self.failed_reason_msg:
            msg = msg + self.failed_reason_msg
        if self.suggestion_help_msg is not None:
            msg = f"{msg} {os.linesep} {self.suggestion_help_msg}"
        return msg

    @classmethod
    def _get_reason(
        cls, reason_message: str | None = None, exception: Exception | None = None
    ) -> str:
        if reason_message is not None:
            return f": {reason_message}"
        if exception is not None:
            raw_msg: str
            if hasattr(exception, "get_message"):
                raw_msg = exception.get_message()
            elif hasattr(exception, "message"):
                raw_msg = exception.message
            else:
                raw_msg = str(exception)
            logger.warning("SQL Lab error (pre-sanitization): %s", raw_msg)
            return f": {sanitize_error_message(raw_msg)}"
        return ""


QUERY_IS_FORBIDDEN_TO_ACCESS_REASON_MESSAGE = "can not access the query"


class QueryIsForbiddenToAccessException(SqlLabException):
    def __init__(
        self,
        sql_json_execution_context: SqlJsonExecutionContext,
        exception: Exception | None = None,
    ) -> None:
        super().__init__(
            sql_json_execution_context,
            SupersetErrorType.QUERY_SECURITY_ACCESS_ERROR,
            QUERY_IS_FORBIDDEN_TO_ACCESS_REASON_MESSAGE,
            exception,
        )
