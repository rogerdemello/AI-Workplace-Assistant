"""Guard for scripts that write demo or test data.

MARK can share one database (e.g. Supabase) between development and production. Scripts that create demo
users with a known password, load sample policies or generate load must never run against such a database
by accident, so they refuse unless the target is local or you explicitly opt in.
"""
from __future__ import annotations

import os
import sys
from urllib.parse import urlparse

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal", ""}


def database_is_local(url: str) -> bool:
    if not url or url.startswith("sqlite"):
        return True
    host = (urlparse(url).hostname or "").lower()
    return host in LOCAL_HOSTS


def refuse_remote_db(action: str) -> None:
    """Exit unless DATABASE_URL is local, or ALLOW_REMOTE_DB_WRITES=1 is set for this one run."""
    from app.config import settings

    url = os.environ.get("DATABASE_URL") or settings.DATABASE_URL
    if database_is_local(url):
        return
    if os.environ.get("ALLOW_REMOTE_DB_WRITES") == "1":
        print(f"WARNING: {action} is running against a NON-LOCAL database (ALLOW_REMOTE_DB_WRITES=1).", file=sys.stderr)
        return
    host = urlparse(url).hostname
    print(
        f"Refusing to {action}: DATABASE_URL points at {host!r}, which is not a local database.\n"
        "This looks like a shared/production database. Demo users have a known password and test data would\n"
        "pollute real analytics. Point DATABASE_URL at SQLite/local Postgres, or set ALLOW_REMOTE_DB_WRITES=1\n"
        "for a single deliberate run.",
        file=sys.stderr,
    )
    sys.exit(3)
