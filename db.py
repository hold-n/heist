"""Database connection and helpers."""
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent / "heist.db"


def get_connection():
    """Get a database connection with foreign keys enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_db():
    """Context manager for database connections."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Initialize the database schema."""
    schema_path = Path(__file__).parent / "schema.sql"
    with get_db() as conn:
        conn.executescript(schema_path.read_text())


def generate_uuid():
    """Generate a new UUID string."""
    return str(uuid.uuid4())


# User queries
def get_user_by_email(email):
    """Find user by email."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id):
    """Find user by ID."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return dict(row) if row else None


def create_user(email):
    """Create a new user from email."""
    user_id = generate_uuid()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO users (id, email) VALUES (?, ?)",
            (user_id, email)
        )
    return get_user_by_id(user_id)


def get_or_create_user(email):
    """Get existing user or create new one."""
    user = get_user_by_email(email)
    if user:
        return user
    return create_user(email)


# Group queries
def get_user_groups(user_id):
    """Get all groups a user belongs to."""
    with get_db() as conn:
        rows = conn.execute("""
            SELECT g.*, 
                   (SELECT COUNT(*) FROM group_members WHERE group_id = g.id) as member_count
            FROM groups g
            JOIN group_members gm ON g.id = gm.group_id
            WHERE gm.user_id = ?
            ORDER BY g.created_at DESC
        """, (user_id,)).fetchall()
        return [dict(row) for row in rows]


def get_pending_invites(user_id):
    """Get pending group invites for a user."""
    with get_db() as conn:
        rows = conn.execute("""
            SELECT gi.*, g.name as group_name, u.display_name as invited_by_name, u.email as invited_by_email
            FROM group_invites gi
            JOIN groups g ON gi.group_id = g.id
            JOIN users u ON gi.invited_by = u.id
            WHERE gi.invited_user_id = ? AND gi.status = 'pending'
            ORDER BY gi.created_at DESC
        """, (user_id,)).fetchall()
        return [dict(row) for row in rows]


def update_user(user_id, username=None, display_name=None):
    """Update user profile."""
    with get_db() as conn:
        if username is not None:
            conn.execute(
                "UPDATE users SET username = ? WHERE id = ?",
                (username if username else None, user_id)
            )
        if display_name is not None:
            conn.execute(
                "UPDATE users SET display_name = ? WHERE id = ?",
                (display_name if display_name else None, user_id)
            )
    return get_user_by_id(user_id)


def get_user_by_username(username):
    """Find user by username."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        return dict(row) if row else None


# Group queries
def create_group(name, default_currency, created_by):
    """Create a new group."""
    group_id = generate_uuid()
    invite_token = generate_uuid()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO groups (id, name, default_currency, invite_token, created_by) VALUES (?, ?, ?, ?, ?)",
            (group_id, name, default_currency, invite_token, created_by)
        )
        # Add creator as member
        conn.execute(
            "INSERT INTO group_members (group_id, user_id) VALUES (?, ?)",
            (group_id, created_by)
        )
    return get_group_by_id(group_id)


def get_group_by_id(group_id):
    """Get group by ID."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM groups WHERE id = ?", (group_id,)
        ).fetchone()
        return dict(row) if row else None


def get_group_members(group_id):
    """Get all members of a group."""
    with get_db() as conn:
        rows = conn.execute("""
            SELECT u.*, gm.joined_at
            FROM users u
            JOIN group_members gm ON u.id = gm.user_id
            WHERE gm.group_id = ?
            ORDER BY gm.joined_at
        """, (group_id,)).fetchall()
        return [dict(row) for row in rows]


def is_group_member(group_id, user_id):
    """Check if user is a member of the group."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?",
            (group_id, user_id)
        ).fetchone()
        return row is not None
