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
    except BaseException:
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


def get_user_by_email(email):
    """Find user by email."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id):
    """Find user by ID."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def create_user(email):
    """Create a new user from email."""
    user_id = generate_uuid()
    with get_db() as conn:
        conn.execute("INSERT INTO users (id, email) VALUES (?, ?)", (user_id, email))
    return get_user_by_id(user_id)


def get_or_create_user(email):
    """Get existing user or create new one."""
    user = get_user_by_email(email)
    if user:
        return user
    return create_user(email)


def get_user_groups(user_id):
    """Get all groups a user belongs to."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT g.*,
                   (SELECT COUNT(*) FROM group_members WHERE group_id = g.id) as member_count
            FROM groups g
            JOIN group_members gm ON g.id = gm.group_id
            WHERE gm.user_id = ?
            ORDER BY g.created_at DESC
        """,
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_pending_invites(user_id):
    """Get pending group invites for a user."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT gi.*, g.name as group_name, u.display_name as invited_by_name, u.email as invited_by_email
            FROM group_invites gi
            JOIN groups g ON gi.group_id = g.id
            JOIN users u ON gi.invited_by = u.id
            WHERE gi.invited_user_id = ? AND gi.status = 'pending'
            ORDER BY gi.created_at DESC
        """,
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def update_user(user_id, username=None, display_name=None):
    """Update user profile."""
    with get_db() as conn:
        if username is not None:
            conn.execute(
                "UPDATE users SET username = ? WHERE id = ?",
                (username if username else None, user_id),
            )
        if display_name is not None:
            conn.execute(
                "UPDATE users SET display_name = ? WHERE id = ?",
                (display_name if display_name else None, user_id),
            )
    return get_user_by_id(user_id)


def get_user_by_username(username):
    """Find user by username."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        return dict(row) if row else None


def create_group(name, default_currency, created_by):
    """Create a new group."""
    group_id = generate_uuid()
    invite_token = generate_uuid()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO groups (id, name, default_currency, invite_token, created_by) VALUES (?, ?, ?, ?, ?)",
            (group_id, name, default_currency, invite_token, created_by),
        )
        # Add creator as manager
        conn.execute(
            "INSERT INTO group_members (group_id, user_id, is_manager) VALUES (?, ?, TRUE)",
            (group_id, created_by),
        )
    return get_group_by_id(group_id)


def get_group_by_id(group_id):
    """Get group by ID."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM groups WHERE id = ?", (group_id,)).fetchone()
        return dict(row) if row else None


def get_group_members(group_id):
    """Get all members of a group."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT u.*, gm.joined_at, gm.is_manager
            FROM users u
            JOIN group_members gm ON u.id = gm.user_id
            WHERE gm.group_id = ?
            ORDER BY gm.is_manager DESC, gm.joined_at
        """,
            (group_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def is_group_member(group_id, user_id):
    """Check if user is a member of the group."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        ).fetchone()
        return row is not None


def is_group_manager(group_id, user_id):
    """Check if user is a manager of the group."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT is_manager FROM group_members WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        ).fetchone()
        return row is not None and row["is_manager"]


def promote_to_manager(group_id, user_id):
    """Promote a member to manager."""
    with get_db() as conn:
        conn.execute(
            "UPDATE group_members SET is_manager = TRUE WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        )


def step_down_as_manager(group_id, user_id):
    """Step down as manager (only if not the last manager)."""
    with get_db() as conn:
        # Check if there are other managers
        count = conn.execute(
            "SELECT COUNT(*) FROM group_members WHERE group_id = ? AND is_manager = TRUE AND user_id != ?",
            (group_id, user_id),
        ).fetchone()[0]
        if count == 0:
            return False  # Can't step down if last manager
        conn.execute(
            "UPDATE group_members SET is_manager = FALSE WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        )
        return True


def count_managers(group_id):
    """Count the number of managers in a group."""
    with get_db() as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM group_members WHERE group_id = ? AND is_manager = TRUE",
            (group_id,),
        ).fetchone()[0]


def get_group_by_invite_token(token):
    """Get group by invite token."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM groups WHERE invite_token = ?", (token,)).fetchone()
        return dict(row) if row else None


def add_group_member(group_id, user_id, is_manager=False):
    """Add a user to a group."""
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO group_members (group_id, user_id, is_manager) VALUES (?, ?, ?)",
            (group_id, user_id, is_manager),
        )


def remove_group_member(group_id, user_id):
    """Remove a user from a group."""
    with get_db() as conn:
        conn.execute(
            "DELETE FROM group_members WHERE group_id = ? AND user_id = ?",
            (group_id, user_id),
        )


def update_group(group_id, name=None, default_currency=None):
    """Update group settings."""
    with get_db() as conn:
        if name is not None:
            conn.execute("UPDATE groups SET name = ? WHERE id = ?", (name, group_id))
        if default_currency is not None:
            conn.execute(
                "UPDATE groups SET default_currency = ? WHERE id = ?",
                (default_currency, group_id),
            )
    return get_group_by_id(group_id)


def regenerate_invite_token(group_id):
    """Generate a new invite token for a group."""
    new_token = generate_uuid()
    with get_db() as conn:
        conn.execute("UPDATE groups SET invite_token = ? WHERE id = ?", (new_token, group_id))
    return new_token


def create_invite(group_id, invited_user_id, invited_by):
    """Create a group invite."""
    invite_id = generate_uuid()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO group_invites (id, group_id, invited_user_id, invited_by) VALUES (?, ?, ?, ?)",
            (invite_id, group_id, invited_user_id, invited_by),
        )
    return get_invite_by_id(invite_id)


def get_invite_by_id(invite_id):
    """Get invite by ID."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM group_invites WHERE id = ?", (invite_id,)).fetchone()
        return dict(row) if row else None


def get_pending_invite_for_user(group_id, user_id):
    """Check if user has a pending invite to this group."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM group_invites WHERE group_id = ? AND invited_user_id = ? AND status = 'pending'",
            (group_id, user_id),
        ).fetchone()
        return dict(row) if row else None


def get_group_pending_invites(group_id):
    """Get all pending invites for a group."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT gi.*, u.display_name as invited_name, u.email as invited_email, u.username as invited_username
            FROM group_invites gi
            JOIN users u ON gi.invited_user_id = u.id
            WHERE gi.group_id = ? AND gi.status = 'pending'
            ORDER BY gi.created_at DESC
        """,
            (group_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def accept_invite(invite_id):
    """Accept a group invite."""
    invite = get_invite_by_id(invite_id)
    if not invite or invite["status"] != "pending":
        return None

    with get_db() as conn:
        conn.execute(
            "UPDATE group_invites SET status = 'accepted', responded_at = CURRENT_TIMESTAMP WHERE id = ?",
            (invite_id,),
        )
        conn.execute(
            "INSERT OR IGNORE INTO group_members (group_id, user_id) VALUES (?, ?)",
            (invite["group_id"], invite["invited_user_id"]),
        )
    return invite


def decline_invite(invite_id):
    """Decline a group invite."""
    with get_db() as conn:
        conn.execute(
            "UPDATE group_invites SET status = 'declined', responded_at = CURRENT_TIMESTAMP WHERE id = ?",
            (invite_id,),
        )


def cancel_invite(invite_id):
    """Cancel a pending invite (delete it)."""
    with get_db() as conn:
        conn.execute(
            "DELETE FROM group_invites WHERE id = ? AND status = 'pending'",
            (invite_id,),
        )


def create_expense(
    group_id,
    total_amount_cents,
    currency,
    description,
    expense_date,
    split_type,
    payers,
    splits,
    created_by,
):
    """
    Create an expense with payers and splits.

    payers: list of {user_id, amount_cents}
    splits: list of {user_id, share_value, owed_amount_cents}
    """
    expense_id = generate_uuid()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO expenses (id, group_id, total_amount_cents, currency, description, expense_date, split_type, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                expense_id,
                group_id,
                total_amount_cents,
                currency,
                description,
                expense_date,
                split_type,
                created_by,
            ),
        )

        for payer in payers:
            conn.execute(
                """
                INSERT INTO expense_payers (expense_id, user_id, amount_cents)
                VALUES (?, ?, ?)
            """,
                (expense_id, payer["user_id"], payer["amount_cents"]),
            )

        for split in splits:
            conn.execute(
                """
                INSERT INTO expense_splits (expense_id, user_id, share_value, owed_amount_cents)
                VALUES (?, ?, ?, ?)
            """,
                (
                    expense_id,
                    split["user_id"],
                    split["share_value"],
                    split["owed_amount_cents"],
                ),
            )

    return get_expense_by_id(expense_id)


def get_expense_by_id(expense_id):
    """Get expense by ID with payers and splits."""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,)).fetchone()
        if not row:
            return None
        expense = dict(row)

        payers = conn.execute(
            """
            SELECT ep.*, u.display_name, u.username, u.email
            FROM expense_payers ep
            JOIN users u ON ep.user_id = u.id
            WHERE ep.expense_id = ?
        """,
            (expense_id,),
        ).fetchall()
        expense["payers"] = [dict(p) for p in payers]

        splits = conn.execute(
            """
            SELECT es.*, u.display_name, u.username, u.email
            FROM expense_splits es
            JOIN users u ON es.user_id = u.id
            WHERE es.expense_id = ?
        """,
            (expense_id,),
        ).fetchall()
        expense["splits"] = [dict(s) for s in splits]

        return expense


def get_group_expenses(group_id):
    """Get all expenses for a group, most recent first."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT e.*, u.display_name as created_by_name, u.username as created_by_username
            FROM expenses e
            JOIN users u ON e.created_by = u.id
            WHERE e.group_id = ?
            ORDER BY e.expense_date DESC, e.created_at DESC
        """,
            (group_id,),
        ).fetchall()

        expenses = []
        for row in rows:
            expense = dict(row)
            # Get payers summary
            payers = conn.execute(
                """
                SELECT ep.*, u.display_name, u.username, u.email
                FROM expense_payers ep
                JOIN users u ON ep.user_id = u.id
                WHERE ep.expense_id = ?
            """,
                (expense["id"],),
            ).fetchall()
            expense["payers"] = [dict(p) for p in payers]
            expenses.append(expense)

        return expenses


def update_expense(
    expense_id,
    total_amount_cents,
    currency,
    description,
    expense_date,
    split_type,
    payers,
    splits,
    updated_by,
):
    """Update an expense."""
    with get_db() as conn:
        conn.execute(
            """
            UPDATE expenses
            SET total_amount_cents = ?, currency = ?, description = ?, expense_date = ?,
                split_type = ?, updated_at = CURRENT_TIMESTAMP, updated_by = ?
            WHERE id = ?
        """,
            (
                total_amount_cents,
                currency,
                description,
                expense_date,
                split_type,
                updated_by,
                expense_id,
            ),
        )

        conn.execute("DELETE FROM expense_payers WHERE expense_id = ?", (expense_id,))
        conn.execute("DELETE FROM expense_splits WHERE expense_id = ?", (expense_id,))

        for payer in payers:
            conn.execute(
                """
                INSERT INTO expense_payers (expense_id, user_id, amount_cents)
                VALUES (?, ?, ?)
            """,
                (expense_id, payer["user_id"], payer["amount_cents"]),
            )

        for split in splits:
            conn.execute(
                """
                INSERT INTO expense_splits (expense_id, user_id, share_value, owed_amount_cents)
                VALUES (?, ?, ?, ?)
            """,
                (
                    expense_id,
                    split["user_id"],
                    split["share_value"],
                    split["owed_amount_cents"],
                ),
            )

    return get_expense_by_id(expense_id)


def delete_expense(expense_id):
    """Delete an expense (cascades to payers and splits)."""
    with get_db() as conn:
        conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))


def create_settlement(
    group_id,
    paid_by,
    paid_to,
    amount_cents,
    currency,
    note,
    settlement_date,
    created_by,
):
    """Create a settlement record."""
    settlement_id = generate_uuid()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO settlements (id, group_id, paid_by, paid_to, amount_cents, currency, note, settlement_date, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                settlement_id,
                group_id,
                paid_by,
                paid_to,
                amount_cents,
                currency,
                note,
                settlement_date,
                created_by,
            ),
        )
    return settlement_id


def get_group_settlements(group_id):
    """Get all settlements for a group."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT s.*,
                   payer.display_name as payer_display_name, payer.username as payer_username, payer.email as payer_email,
                   receiver.display_name as receiver_display_name, receiver.username as receiver_username, receiver.email as receiver_email
            FROM settlements s
            JOIN users payer ON s.paid_by = payer.id
            JOIN users receiver ON s.paid_to = receiver.id
            WHERE s.group_id = ?
            ORDER BY s.settlement_date DESC, s.created_at DESC
            """,
            (group_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_settlement_by_id(settlement_id):
    """Get a settlement by ID with payer and receiver info."""
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT s.*,
                   payer.display_name as payer_display_name, payer.username as payer_username, payer.email as payer_email,
                   receiver.display_name as receiver_display_name, receiver.username as receiver_username, receiver.email as receiver_email
            FROM settlements s
            JOIN users payer ON s.paid_by = payer.id
            JOIN users receiver ON s.paid_to = receiver.id
            WHERE s.id = ?
            """,
            (settlement_id,),
        ).fetchone()
        return dict(row) if row else None


def update_settlement(
    settlement_id,
    paid_by,
    paid_to,
    amount_cents,
    currency,
    note,
    settlement_date,
    updated_by,
):
    """Update a settlement."""
    with get_db() as conn:
        conn.execute(
            """
            UPDATE settlements
            SET paid_by = ?, paid_to = ?, amount_cents = ?, currency = ?,
                note = ?, settlement_date = ?, updated_by = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                paid_by,
                paid_to,
                amount_cents,
                currency,
                note,
                settlement_date,
                updated_by,
                settlement_id,
            ),
        )


def delete_settlement(settlement_id):
    """Delete a settlement."""
    with get_db() as conn:
        conn.execute("DELETE FROM settlements WHERE id = ?", (settlement_id,))


def is_admin(user_id):
    """Check if user is an admin."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT is_admin FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return row and row["is_admin"]


def get_all_users(search=None):
    """Get all users, optionally filtered by search."""
    with get_db() as conn:
        if search:
            rows = conn.execute(
                """
                SELECT * FROM users
                WHERE email LIKE ? OR username LIKE ? OR display_name LIKE ?
                ORDER BY created_at DESC
                """,
                (f"%{search}%", f"%{search}%", f"%{search}%"),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
        return [dict(row) for row in rows]


def get_all_groups(search=None):
    """Get all groups, optionally filtered by search."""
    with get_db() as conn:
        if search:
            rows = conn.execute(
                """
                SELECT g.*,
                       (SELECT COUNT(*) FROM group_members WHERE group_id = g.id) as member_count,
                       (SELECT COUNT(*) FROM expenses WHERE group_id = g.id) as expense_count
                FROM groups g
                WHERE g.name LIKE ?
                ORDER BY g.created_at DESC
                """,
                (f"%{search}%",),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT g.*,
                       (SELECT COUNT(*) FROM group_members WHERE group_id = g.id) as member_count,
                       (SELECT COUNT(*) FROM expenses WHERE group_id = g.id) as expense_count
                FROM groups g
                ORDER BY g.created_at DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]


def get_user_groups_admin(user_id):
    """Get all groups a user belongs to (for admin view)."""
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT g.*, gm.is_manager, gm.joined_at
            FROM groups g
            JOIN group_members gm ON g.id = gm.group_id
            WHERE gm.user_id = ?
            ORDER BY gm.joined_at DESC
            """,
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_system_stats():
    """Get system-wide statistics."""
    with get_db() as conn:
        stats = {}
        stats["users"] = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        stats["groups"] = conn.execute("SELECT COUNT(*) FROM groups").fetchone()[0]
        stats["expenses"] = conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
        stats["settlements"] = conn.execute("SELECT COUNT(*) FROM settlements").fetchone()[0]
        stats["events"] = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        return stats


def get_all_events(event_type=None, aggregate_type=None, limit=100):
    """Get events with optional filters."""
    with get_db() as conn:
        query = "SELECT * FROM events WHERE 1=1"
        params = []

        if event_type:
            query += " AND event_type = ?"
            params.append(event_type)
        if aggregate_type:
            query += " AND aggregate_type = ?"
            params.append(aggregate_type)

        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)

        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]
