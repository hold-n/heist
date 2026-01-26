"""Event store for hybrid event sourcing."""

import json
from db import get_db


def append_event(
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    payload: dict,
    actor_id: str | None = None,
) -> int:
    """
    Append an event to the event store.

    Returns the event ID.
    """
    with get_db() as conn:
        cursor = conn.execute(
            """
            INSERT INTO events (event_type, aggregate_type, aggregate_id, payload, actor_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (event_type, aggregate_type, aggregate_id, json.dumps(payload), actor_id),
        )
        return cursor.lastrowid


def get_group_events(group_id: str, limit: int = 50) -> list[dict]:
    """
    Get recent events for a group (for activity feed).

    Returns events in reverse chronological order.
    """
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT e.*, u.display_name as actor_display_name, u.username as actor_username, u.email as actor_email
            FROM events e
            LEFT JOIN users u ON e.actor_id = u.id
            WHERE e.aggregate_type = 'group' AND e.aggregate_id = ?
            ORDER BY e.created_at DESC, e.id DESC
            LIMIT ?
            """,
            (group_id, limit),
        ).fetchall()

        events = []
        for row in rows:
            event = dict(row)
            event["payload"] = json.loads(event["payload"])
            events.append(event)
        return events


def format_event_message(event: dict, member_lookup: dict) -> str:
    """Format an event into a human-readable message for the activity feed."""
    event_type = event["event_type"]
    payload = event["payload"]
    actor_name = (
        event.get("actor_display_name")
        or event.get("actor_username")
        or event.get("actor_email")
        or "Someone"
    )

    # Helper to get user name from ID
    def get_name(user_id: str) -> str:
        if user_id in member_lookup:
            m = member_lookup[user_id]
            return (
                m.get("display_name")
                or m.get("username")
                or m.get("email")
                or "Unknown"
            )
        return payload.get("user_name", payload.get("user_email", "Unknown"))

    messages = {
        "group_created": lambda: f"{actor_name} created the group",
        "group_updated": lambda: f"{actor_name} updated group settings",
        "member_joined": lambda: f"{get_name(payload.get('user_id', ''))} joined the group",
        "member_left": lambda: f"{get_name(payload.get('user_id', ''))} left the group",
        "member_removed": lambda: f"{actor_name} removed {get_name(payload.get('user_id', ''))} from the group",
        "member_promoted": lambda: f"{actor_name} promoted {get_name(payload.get('user_id', ''))} to manager",
        "manager_stepped_down": lambda: f"{actor_name} stepped down as manager",
        "member_invited": lambda: f"{actor_name} invited {get_name(payload.get('user_id', ''))}",
        "invite_accepted": lambda: f"{get_name(payload.get('user_id', ''))} accepted the invite",
        "invite_declined": lambda: f"{get_name(payload.get('user_id', ''))} declined the invite",
        "invite_cancelled": lambda: f"{actor_name} cancelled invite for {get_name(payload.get('user_id', ''))}",
        "expense_created": lambda: f"{actor_name} added expense: {payload.get('description', 'Expense')} ({payload.get('amount', '?')})",
        "expense_updated": lambda: f"{actor_name} updated expense: {payload.get('description', 'Expense')}",
        "expense_deleted": lambda: f"{actor_name} deleted expense: {payload.get('description', 'Expense')}",
        "settlement_created": lambda: f"{actor_name} recorded a settlement: {get_name(payload.get('paid_by', ''))} paid {get_name(payload.get('paid_to', ''))} {payload.get('amount', '?')}",
        "settlement_updated": lambda: f"{actor_name} updated a settlement",
        "settlement_deleted": lambda: f"{actor_name} deleted a settlement",
    }

    formatter = messages.get(event_type)
    if formatter:
        try:
            return formatter()
        except Exception:
            return f"{actor_name} performed {event_type}"
    return f"{actor_name} performed {event_type}"
