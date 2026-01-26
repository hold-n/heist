"""Heist - Expense Splitting App."""

import io
import logging
import os
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

import qrcode
from flask import (
    Flask,
    Response,
    abort,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_session import Session
from flask_wtf.csrf import CSRFProtect
from qrcode.image.svg import SvgImage

import balance as bal
import db
import events
import exchange

# Set up logging with file rotation
log_dir = Path(__file__).parent / "logs"
log_dir.mkdir(exist_ok=True)

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# File handler with rotation (10MB max, keep 5 backups)
file_handler = RotatingFileHandler(
    log_dir / "app.log",
    maxBytes=10 * 1024 * 1024,  # 10MB
    backupCount=5,
)
file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger.addHandler(file_handler)

# Also log to stderr for systemd/journald
stream_handler = logging.StreamHandler()
stream_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger.addHandler(stream_handler)

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-prod")

app.config["SESSION_TYPE"] = "filesystem"
app.config["SESSION_FILE_DIR"] = "/tmp/heist_sessions"
app.config["SESSION_PERMANENT"] = True
app.config["SESSION_USE_SIGNER"] = True
Session(app)

csrf = CSRFProtect(app)


@app.before_request
def authenticate():
    """Authenticate user from exe.dev headers or session."""
    if request.path.startswith("/static/"):
        return

    email = request.headers.get("X-ExeDev-Email")

    if not email:
        abort(401)

    # Check if user_id cached in session matches email
    cached_user_id = session.get("user_id")
    cached_email = session.get("user_email")

    if cached_user_id and cached_email == email:
        user = db.get_user_by_id(cached_user_id)
        if user:
            g.user = user
            return

    # No cache hit, do full lookup
    user = db.get_or_create_user(email)
    g.user = user

    # Cache user_id in session
    session["user_id"] = user["id"]
    session["user_email"] = email
    logger.info("User authenticated: %s", email)


@app.context_processor
def inject_user():
    """Make user available in all templates."""
    return {"current_user": getattr(g, "user", None)}


@app.route("/")
def index():
    """Groups list page."""
    groups = db.get_user_groups(g.user["id"])
    pending_invites = db.get_pending_invites(g.user["id"])
    return render_template("groups.html", groups=groups, pending_invites=pending_invites)


@app.route("/profile", methods=["GET", "POST"])
def profile():
    """User profile page."""
    error = None
    success = None

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        display_name = request.form.get("display_name", "").strip()

        if username:
            if len(username) < 3 or len(username) > 30:
                error = "Username must be 3-30 characters"
            elif not re.match(r"^[a-zA-Z0-9_]+$", username):
                error = "Username can only contain letters, numbers, and underscores"
            else:
                # Check if username is taken by another user
                existing = db.get_user_by_username(username)
                if existing and existing["id"] != g.user["id"]:
                    error = "Username is already taken"

        # Validate display name
        if not error and display_name and len(display_name) > 100:
            error = "Display name must be 100 characters or less"

        if not error:
            db.update_user(g.user["id"], username=username, display_name=display_name)
            g.user = db.get_user_by_id(g.user["id"])
            success = "Profile updated"

    return render_template("profile.html", error=error, success=success)


@app.route("/groups/new")
def new_group():
    """Create group form."""
    return render_template("group_new.html")


@app.route("/groups", methods=["POST"])
def create_group():
    """Create a new group."""
    name = request.form.get("name", "").strip()
    default_currency = request.form.get("default_currency", "EUR")

    if not name:
        return render_template("group_new.html", error="Group name is required")
    if len(name) > 100:
        return render_template("group_new.html", error="Group name must be 100 characters or less")
    if default_currency not in ("EUR", "GBP", "USD"):
        return render_template("group_new.html", error="Invalid currency")

    group = db.create_group(name, default_currency, g.user["id"])
    logger.info("Group created: %s by %s", group["id"], g.user["email"])
    events.append_event(
        event_type="group_created",
        aggregate_type="group",
        aggregate_id=group["id"],
        payload={"name": name, "default_currency": default_currency},
        actor_id=g.user["id"],
    )

    return redirect(url_for("view_group", group_id=group["id"]))


@app.route("/groups/<group_id>")
def view_group(group_id):
    """View a single group."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)

    if not db.is_group_member(group_id, g.user["id"]):
        abort(403)

    members = db.get_group_members(group_id)
    expenses = db.get_group_expenses(group_id)
    settlements = db.get_group_settlements(group_id)
    is_manager = db.is_group_manager(group_id, g.user["id"])

    # Calculate balances
    balances = bal.calculate_balances(group_id)
    user_balance = bal.get_user_balance_in_group(group_id, g.user["id"])
    member_lookup = {m["id"]: m for m in members}

    # Get simplified settlement suggestions
    suggestions = bal.simplify_debts(group_id)

    # Get activity feed
    activity = events.get_group_events(group_id, limit=20)

    return render_template(
        "group.html",
        group=group,
        members=members,
        expenses=expenses,
        settlements=settlements,
        is_manager=is_manager,
        balances=balances,
        user_balance=user_balance,
        member_lookup=member_lookup,
        suggestions=suggestions,
        format_amount=bal.format_amount,
        activity=activity,
        format_event=events.format_event_message,
    )


@app.route("/groups/<group_id>/balances")
def group_balances_partial(group_id):
    """Partial: group balances section."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)
    if not db.is_group_member(group_id, g.user["id"]):
        abort(403)

    members = db.get_group_members(group_id)
    balances = bal.calculate_balances(group_id)
    user_balance = bal.get_user_balance_in_group(group_id, g.user["id"])
    suggestions = bal.simplify_debts(group_id)
    member_lookup = {m["id"]: m for m in members}

    return render_template(
        "partials/balances.html",
        balances=balances,
        user_balance=user_balance,
        suggestions=suggestions,
        member_lookup=member_lookup,
        format_amount=bal.format_amount,
    )


@app.route("/groups/<group_id>/expenses-list")
def group_expenses_partial(group_id):
    """Partial: expenses list."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)
    if not db.is_group_member(group_id, g.user["id"]):
        abort(403)

    expenses = db.get_group_expenses(group_id)
    return render_template(
        "partials/expenses_list.html",
        expenses=expenses,
        format_amount=bal.format_amount,
    )


@app.route("/groups/<group_id>/activity")
def group_activity_partial(group_id):
    """Partial: activity feed."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)
    if not db.is_group_member(group_id, g.user["id"]):
        abort(403)

    members = db.get_group_members(group_id)
    member_lookup = {m["id"]: m for m in members}
    activity = events.get_group_events(group_id, limit=20)
    for event in activity:
        event["formatted_message"] = events.format_event_message(event, member_lookup)

    return render_template("partials/activity.html", activity=activity)


@app.route("/groups/<group_id>/settings", methods=["GET", "POST"])
def group_settings(group_id):
    """Group settings page (creator only)."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)

    if not db.is_group_member(group_id, g.user["id"]):
        abort(403)
    if not db.is_group_manager(group_id, g.user["id"]):
        abort(403)

    error = None
    success = None

    if request.method == "POST":
        action = request.form.get("action")

        if action == "update_settings":
            name = request.form.get("name", "").strip()
            default_currency = request.form.get("default_currency", "EUR")

            if not name:
                error = "Group name is required"
            elif len(name) > 100:
                error = "Group name must be 100 characters or less"
            elif default_currency not in ("EUR", "GBP", "USD"):
                error = "Invalid currency"
            else:
                db.update_group(group_id, name=name, default_currency=default_currency)
                group = db.get_group_by_id(group_id)
                success = "Settings updated"

        elif action == "regenerate_invite":
            db.regenerate_invite_token(group_id)
            group = db.get_group_by_id(group_id)
            success = "New invite link generated"

        elif action == "invite_user":
            identifier = request.form.get("identifier", "").strip()
            if not identifier:
                error = "Please enter a username or email"
            else:
                # Find user by username or email
                user = db.get_user_by_username(identifier) or db.get_user_by_email(identifier)
                if not user:
                    error = "User not found. They need to log in at least once first."
                elif db.is_group_member(group_id, user["id"]):
                    error = "User is already a member"
                elif db.get_pending_invite_for_user(group_id, user["id"]):
                    error = "User already has a pending invite"
                else:
                    db.create_invite(group_id, user["id"], g.user["id"])
                    success = f"Invite sent to {user['display_name'] or user['email']}"

                    events.append_event(
                        event_type="member_invited",
                        aggregate_type="group",
                        aggregate_id=group_id,
                        payload={
                            "user_id": user["id"],
                            "user_email": user["email"],
                            "user_name": user["display_name"] or user["username"],
                        },
                        actor_id=g.user["id"],
                    )

    members = db.get_group_members(group_id)
    pending_invites = db.get_group_pending_invites(group_id)
    invite_url = url_for("join_group", token=group["invite_token"], _external=True)

    return render_template(
        "group_settings.html",
        group=group,
        members=members,
        pending_invites=pending_invites,
        invite_url=invite_url,
        error=error,
        success=success,
    )


@app.route("/invite/<token>")
def join_group(token):
    """Join group page."""
    group = db.get_group_by_invite_token(token)
    if not group:
        abort(404)

    already_member = db.is_group_member(group["id"], g.user["id"])
    return render_template("invite.html", group=group, token=token, already_member=already_member)


@app.route("/invite/<token>/join", methods=["POST"])
def join_group_action(token):
    """Join group via invite link."""
    group = db.get_group_by_invite_token(token)
    if not group:
        abort(404)

    db.add_group_member(group["id"], g.user["id"])

    events.append_event(
        event_type="member_joined",
        aggregate_type="group",
        aggregate_id=group["id"],
        payload={"user_id": g.user["id"], "user_email": g.user["email"]},
        actor_id=g.user["id"],
    )

    return redirect(url_for("view_group", group_id=group["id"]))


@app.route("/groups/<group_id>/invite-qr.svg")
def group_invite_qr(group_id):
    """Generate QR code SVG for group invite link."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)
    if not db.is_group_member(group_id, g.user["id"]):
        abort(403)

    invite_url = request.url_root.rstrip("/") + url_for("join_group", token=group["invite_token"])

    qr = qrcode.QRCode(version=1, box_size=10, border=2)
    qr.add_data(invite_url)
    qr.make(fit=True)

    img = qr.make_image(image_factory=SvgImage)
    buf = io.BytesIO()
    img.save(buf)
    buf.seek(0)

    return Response(buf.getvalue(), mimetype="image/svg+xml")


@app.route("/groups/<group_id>/leave", methods=["POST"])
def leave_group(group_id):
    """Leave a group."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)

    if not db.is_group_member(group_id, g.user["id"]):
        abort(403)

    # Managers cannot leave, they must step down first
    if db.is_group_manager(group_id, g.user["id"]):
        return redirect(url_for("view_group", group_id=group_id))

    # TODO: Check balance is zero before allowing leave
    db.remove_group_member(group_id, g.user["id"])

    events.append_event(
        event_type="member_left",
        aggregate_type="group",
        aggregate_id=group_id,
        payload={"user_id": g.user["id"], "user_email": g.user["email"]},
        actor_id=g.user["id"],
    )

    return redirect(url_for("index"))


@app.route("/groups/<group_id>/members/<user_id>/remove", methods=["POST"])
def remove_member(group_id, user_id):
    """Remove a member from group (managers only)."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)

    if not db.is_group_manager(group_id, g.user["id"]):
        abort(403)

    # Cannot remove managers
    if db.is_group_manager(group_id, user_id):
        return redirect(url_for("group_settings", group_id=group_id))

    removed_user = db.get_user_by_id(user_id)

    # TODO: Check balance is zero before allowing removal
    db.remove_group_member(group_id, user_id)

    events.append_event(
        event_type="member_removed",
        aggregate_type="group",
        aggregate_id=group_id,
        payload={
            "user_id": user_id,
            "user_email": removed_user["email"] if removed_user else None,
        },
        actor_id=g.user["id"],
    )
    return redirect(url_for("group_settings", group_id=group_id))


@app.route("/groups/<group_id>/members/<user_id>/promote", methods=["POST"])
def promote_member(group_id, user_id):
    """Promote a member to manager."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)

    if not db.is_group_manager(group_id, g.user["id"]):
        abort(403)

    # Cannot promote if already manager
    if db.is_group_manager(group_id, user_id):
        return redirect(url_for("group_settings", group_id=group_id))

    promoted_user = db.get_user_by_id(user_id)
    db.promote_to_manager(group_id, user_id)

    events.append_event(
        event_type="member_promoted",
        aggregate_type="group",
        aggregate_id=group_id,
        payload={
            "user_id": user_id,
            "user_email": promoted_user["email"] if promoted_user else None,
        },
        actor_id=g.user["id"],
    )

    return redirect(url_for("group_settings", group_id=group_id))


@app.route("/groups/<group_id>/step-down", methods=["POST"])
def step_down(group_id):
    """Step down as manager."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)

    if not db.is_group_manager(group_id, g.user["id"]):
        abort(403)

    if not db.step_down_as_manager(group_id, g.user["id"]):
        # Can't step down if last manager
        return redirect(url_for("group_settings", group_id=group_id))

    events.append_event(
        event_type="manager_stepped_down",
        aggregate_type="group",
        aggregate_id=group_id,
        payload={"user_id": g.user["id"]},
        actor_id=g.user["id"],
    )

    return redirect(url_for("view_group", group_id=group_id))


@app.route("/invites/<invite_id>/accept", methods=["POST"])
def accept_invite(invite_id):
    """Accept a group invite."""
    invite = db.get_invite_by_id(invite_id)
    if not invite:
        abort(404)

    if invite["invited_user_id"] != g.user["id"]:
        abort(403)

    db.accept_invite(invite_id)

    events.append_event(
        event_type="invite_accepted",
        aggregate_type="group",
        aggregate_id=invite["group_id"],
        payload={"user_id": g.user["id"], "user_email": g.user["email"]},
        actor_id=g.user["id"],
    )

    return redirect(url_for("view_group", group_id=invite["group_id"]))


@app.route("/invites/<invite_id>/decline", methods=["POST"])
def decline_invite(invite_id):
    """Decline a group invite."""
    invite = db.get_invite_by_id(invite_id)
    if not invite:
        abort(404)

    if invite["invited_user_id"] != g.user["id"]:
        abort(403)

    db.decline_invite(invite_id)

    events.append_event(
        event_type="invite_declined",
        aggregate_type="group",
        aggregate_id=invite["group_id"],
        payload={"user_id": g.user["id"], "user_email": g.user["email"]},
        actor_id=g.user["id"],
    )

    return redirect(url_for("index"))


@app.route("/invites/<invite_id>/cancel", methods=["POST"])
def cancel_invite(invite_id):
    """Cancel a pending invite (managers only)."""
    invite = db.get_invite_by_id(invite_id)
    if not invite:
        abort(404)

    group = db.get_group_by_id(invite["group_id"])
    if not db.is_group_manager(group["id"], g.user["id"]):
        abort(403)

    invited_user = db.get_user_by_id(invite["invited_user_id"])

    db.cancel_invite(invite_id)

    events.append_event(
        event_type="invite_cancelled",
        aggregate_type="group",
        aggregate_id=group["id"],
        payload={
            "user_id": invite["invited_user_id"],
            "user_email": invited_user["email"] if invited_user else None,
        },
        actor_id=g.user["id"],
    )

    return redirect(url_for("group_settings", group_id=invite["group_id"]))


def calculate_splits(split_type, amount_cents, participant_ids, form, members):
    """Calculate split amounts based on split type. Returns (splits, error)."""
    splits = []
    error = None
    num_participants = len(participant_ids)

    if split_type == "equal":
        base_share = amount_cents // num_participants
        remainder = amount_cents % num_participants
        for i, uid in enumerate(participant_ids):
            owed = base_share + (1 if i < remainder else 0)
            splits.append({"user_id": uid, "share_value": 1, "owed_amount_cents": owed})

    elif split_type == "percentage":
        total_pct = 0
        pct_values = []
        for uid in participant_ids:
            pct_str = form.get(f"split_{uid}", "0")
            try:
                pct = float(pct_str)
                pct_values.append((uid, pct))
                total_pct += pct
            except ValueError:
                error = "Invalid percentage value"
                return [], error

        if abs(total_pct - 100) > 0.01:
            error = f"Percentages must sum to 100% (got {total_pct:.1f}%)"
            return [], error

        distributed = 0
        for i, (uid, pct) in enumerate(pct_values):
            if i == len(pct_values) - 1:
                owed = amount_cents - distributed
            else:
                owed = round(amount_cents * pct / 100)
                distributed += owed
            # Store percentage * 100 for precision
            splits.append(
                {
                    "user_id": uid,
                    "share_value": int(pct * 100),
                    "owed_amount_cents": owed,
                }
            )

    elif split_type == "shares":
        total_shares = 0
        share_values = []
        for uid in participant_ids:
            share_str = form.get(f"split_{uid}", "0")
            try:
                share = float(share_str)
                if share < 0:
                    error = "Shares must be non-negative"
                    return [], error
                share_values.append((uid, share))
                total_shares += share
            except ValueError:
                error = "Invalid share value"
                return [], error

        if total_shares == 0:
            error = "Total shares must be greater than 0"
            return [], error

        distributed = 0
        for i, (uid, share) in enumerate(share_values):
            if i == len(share_values) - 1:
                owed = amount_cents - distributed
            else:
                owed = round(amount_cents * share / total_shares)
                distributed += owed
            splits.append(
                {
                    "user_id": uid,
                    "share_value": int(share * 100),
                    "owed_amount_cents": owed,
                }
            )

    elif split_type == "exact":
        total_exact = 0
        exact_values = []
        for uid in participant_ids:
            exact_str = form.get(f"split_{uid}", "0")
            try:
                exact = float(exact_str)
                exact_cents = round(exact * 100)
                exact_values.append((uid, exact_cents))
                total_exact += exact_cents
            except ValueError:
                error = "Invalid amount"
                return [], error

        if total_exact != amount_cents:
            diff = (amount_cents - total_exact) / 100
            error = f"Exact amounts must sum to total (difference: {diff:+.2f})"
            return [], error

        for uid, exact_cents in exact_values:
            splits.append(
                {
                    "user_id": uid,
                    "share_value": exact_cents,
                    "owed_amount_cents": exact_cents,
                }
            )

    return splits, error


@app.route("/groups/<group_id>/expenses/new", methods=["GET", "POST"])
def new_expense(group_id):
    """Create new expense form."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)
    if not db.is_group_member(group_id, g.user["id"]):
        abort(403)

    members = db.get_group_members(group_id)
    error = None

    if request.method == "POST":
        description = request.form.get("description", "").strip()
        amount_str = request.form.get("amount", "").strip()
        currency = request.form.get("currency", group["default_currency"])
        expense_date = request.form.get("expense_date", "")
        multi_payer = request.form.get("multi_payer") == "true"
        paid_by = request.form.get("paid_by", g.user["id"])
        payer_ids = request.form.getlist("payers") if multi_payer else [paid_by]
        participant_ids = request.form.getlist("participants")
        split_type = request.form.get("split_type", "equal")

        if not description:
            error = "Description is required"
        elif len(description) > 500:
            error = "Description must be 500 characters or less"
        elif not amount_str:
            error = "Amount is required"
        elif currency not in ("EUR", "GBP", "USD"):
            error = "Invalid currency"
        elif not participant_ids:
            error = "Select at least one participant"
        elif split_type not in ("equal", "percentage", "shares", "exact"):
            error = "Invalid split type"
        elif multi_payer and not payer_ids:
            error = "Select at least one payer"
        else:
            try:
                amount = float(amount_str)
                if amount <= 0:
                    error = "Amount must be positive"
                elif amount > 999999999.99:
                    error = "Amount too large"
                else:
                    amount_cents = round(amount * 100)
            except ValueError:
                error = "Invalid amount"

        payers = []
        if not error and multi_payer:
            total_paid = 0
            for payer_id in payer_ids:
                payer_amount_str = request.form.get(f"payer_amount_{payer_id}", "0")
                try:
                    payer_amount = float(payer_amount_str)
                    payer_amount_cents = round(payer_amount * 100)
                    if payer_amount_cents > 0:
                        payers.append({"user_id": payer_id, "amount_cents": payer_amount_cents})
                        total_paid += payer_amount_cents
                except ValueError:
                    pass
            if not payers:
                error = "Enter at least one payer amount"
            elif total_paid != amount_cents:
                error = f"Payer amounts ({total_paid / 100:.2f}) must equal total ({amount_cents / 100:.2f})"
        elif not error:
            payers = [{"user_id": paid_by, "amount_cents": amount_cents}]

        if not error:
            splits, error = calculate_splits(
                split_type, amount_cents, participant_ids, request.form, members
            )

        if not error:
            new_expense = db.create_expense(
                group_id=group_id,
                total_amount_cents=amount_cents,
                currency=currency,
                description=description,
                expense_date=expense_date or None,
                split_type=split_type,
                payers=payers,
                splits=splits,
                created_by=g.user["id"],
            )
            logger.info(
                "Expense created: %s in group %s by %s",
                new_expense["id"],
                group_id,
                g.user["email"],
            )
            events.append_event(
                event_type="expense_created",
                aggregate_type="group",
                aggregate_id=group_id,
                payload={
                    "expense_id": new_expense["id"],
                    "description": description,
                    "amount": bal.format_amount(amount_cents, currency),
                },
                actor_id=g.user["id"],
            )

            return redirect(url_for("view_group", group_id=group_id))

    return render_template(
        "expense_form.html",
        group=group,
        members=members,
        expense=None,
        error=error,
        current_user=g.user,
    )


@app.route("/expenses/<expense_id>")
def view_expense(expense_id):
    """View expense detail."""
    expense = db.get_expense_by_id(expense_id)
    if not expense:
        abort(404)

    if not db.is_group_member(expense["group_id"], g.user["id"]):
        abort(403)

    group = db.get_group_by_id(expense["group_id"])
    return render_template("expense.html", expense=expense, group=group)


@app.route("/expenses/<expense_id>/edit", methods=["GET", "POST"])
def edit_expense(expense_id):
    """Edit expense form."""
    expense = db.get_expense_by_id(expense_id)
    if not expense:
        abort(404)

    group = db.get_group_by_id(expense["group_id"])
    if not db.is_group_member(group["id"], g.user["id"]):
        abort(403)

    members = db.get_group_members(group["id"])
    error = None

    if request.method == "POST":
        description = request.form.get("description", "").strip()
        amount_str = request.form.get("amount", "").strip()
        currency = request.form.get("currency", group["default_currency"])
        expense_date = request.form.get("expense_date", "")
        multi_payer = request.form.get("multi_payer") == "true"
        paid_by = request.form.get("paid_by", g.user["id"])
        payer_ids = request.form.getlist("payers") if multi_payer else [paid_by]
        participant_ids = request.form.getlist("participants")
        split_type = request.form.get("split_type", "equal")

        if not description:
            error = "Description is required"
        elif len(description) > 500:
            error = "Description must be 500 characters or less"
        elif not amount_str:
            error = "Amount is required"
        elif currency not in ("EUR", "GBP", "USD"):
            error = "Invalid currency"
        elif not participant_ids:
            error = "Select at least one participant"
        elif split_type not in ("equal", "percentage", "shares", "exact"):
            error = "Invalid split type"
        elif multi_payer and not payer_ids:
            error = "Select at least one payer"
        else:
            try:
                amount = float(amount_str)
                if amount <= 0:
                    error = "Amount must be positive"
                elif amount > 999999999.99:
                    error = "Amount too large"
                else:
                    amount_cents = round(amount * 100)
            except ValueError:
                error = "Invalid amount"

        payers = []
        if not error and multi_payer:
            total_paid = 0
            for payer_id in payer_ids:
                payer_amount_str = request.form.get(f"payer_amount_{payer_id}", "0")
                try:
                    payer_amount = float(payer_amount_str)
                    payer_amount_cents = round(payer_amount * 100)
                    if payer_amount_cents > 0:
                        payers.append({"user_id": payer_id, "amount_cents": payer_amount_cents})
                        total_paid += payer_amount_cents
                except ValueError:
                    pass
            if not payers:
                error = "Enter at least one payer amount"
            elif total_paid != amount_cents:
                error = f"Payer amounts ({total_paid / 100:.2f}) must equal total ({amount_cents / 100:.2f})"
        elif not error:
            payers = [{"user_id": paid_by, "amount_cents": amount_cents}]

        if not error:
            splits, error = calculate_splits(
                split_type, amount_cents, participant_ids, request.form, members
            )

        if not error:
            db.update_expense(
                expense_id=expense_id,
                total_amount_cents=amount_cents,
                currency=currency,
                description=description,
                expense_date=expense_date or None,
                split_type=split_type,
                payers=payers,
                splits=splits,
                updated_by=g.user["id"],
            )

            events.append_event(
                event_type="expense_updated",
                aggregate_type="group",
                aggregate_id=expense["group_id"],
                payload={
                    "expense_id": expense_id,
                    "description": description,
                    "amount": bal.format_amount(amount_cents, currency),
                },
                actor_id=g.user["id"],
            )

            return redirect(url_for("view_expense", expense_id=expense_id))

    return render_template(
        "expense_form.html",
        group=group,
        members=members,
        expense=expense,
        error=error,
        current_user=g.user,
    )


@app.route("/expenses/<expense_id>/delete", methods=["POST"])
def delete_expense(expense_id):
    """Delete expense."""
    expense = db.get_expense_by_id(expense_id)
    if not expense:
        abort(404)

    if not db.is_group_member(expense["group_id"], g.user["id"]):
        abort(403)

    group_id = expense["group_id"]
    description = expense["description"]
    amount = bal.format_amount(expense["total_amount_cents"], expense["currency"])

    db.delete_expense(expense_id)

    events.append_event(
        event_type="expense_deleted",
        aggregate_type="group",
        aggregate_id=group_id,
        payload={
            "expense_id": expense_id,
            "description": description,
            "amount": amount,
        },
        actor_id=g.user["id"],
    )

    return redirect(url_for("view_group", group_id=group_id))


@app.route("/groups/<group_id>/settlements/new", methods=["GET", "POST"])
def new_settlement(group_id):
    """Create a new settlement."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)
    if not db.is_group_member(group_id, g.user["id"]):
        abort(403)

    members = db.get_group_members(group_id)

    if request.method == "POST":
        paid_by = request.form.get("paid_by")
        paid_to = request.form.get("paid_to")
        amount_str = request.form.get("amount", "0")
        currency = request.form.get("currency", group["default_currency"])
        note = request.form.get("note", "").strip()
        settlement_date = request.form.get("settlement_date")

        error = None
        if not paid_by or not paid_to:
            error = "Please select both payer and receiver"
        elif paid_by == paid_to:
            error = "Payer and receiver must be different"
        elif not amount_str:
            error = "Please enter an amount"
        else:
            try:
                amount = float(amount_str)
                if amount <= 0:
                    error = "Amount must be positive"
                amount_cents = round(amount * 100)
            except ValueError:
                error = "Invalid amount"

        if error:
            return render_template(
                "settlement_form.html",
                group=group,
                members=members,
                error=error,
            )

        settlement_id = db.create_settlement(
            group_id=group_id,
            paid_by=paid_by,
            paid_to=paid_to,
            amount_cents=amount_cents,
            currency=currency,
            note=note,
            settlement_date=settlement_date,
            created_by=g.user["id"],
        )
        logger.info(
            "Settlement created: %s in group %s by %s",
            settlement_id,
            group_id,
            g.user["email"],
        )
        events.append_event(
            event_type="settlement_created",
            aggregate_type="group",
            aggregate_id=group_id,
            payload={
                "settlement_id": settlement_id,
                "paid_by": paid_by,
                "paid_to": paid_to,
                "amount": bal.format_amount(amount_cents, currency),
            },
            actor_id=g.user["id"],
        )

        return redirect(url_for("view_group", group_id=group_id))

    return render_template(
        "settlement_form.html",
        group=group,
        members=members,
    )


@app.route("/settlements/<settlement_id>")
def view_settlement(settlement_id):
    """View settlement detail."""
    settlement = db.get_settlement_by_id(settlement_id)
    if not settlement:
        abort(404)

    if not db.is_group_member(settlement["group_id"], g.user["id"]):
        abort(403)

    group = db.get_group_by_id(settlement["group_id"])
    return render_template(
        "settlement.html",
        settlement=settlement,
        group=group,
        format_amount=bal.format_amount,
    )


@app.route("/settlements/<settlement_id>/edit", methods=["GET", "POST"])
def edit_settlement(settlement_id):
    """Edit settlement form."""
    settlement = db.get_settlement_by_id(settlement_id)
    if not settlement:
        abort(404)

    group = db.get_group_by_id(settlement["group_id"])
    if not db.is_group_member(group["id"], g.user["id"]):
        abort(403)

    members = db.get_group_members(group["id"])
    error = None

    if request.method == "POST":
        paid_by = request.form.get("paid_by")
        paid_to = request.form.get("paid_to")
        amount_str = request.form.get("amount", "").strip()
        currency = request.form.get("currency", group["default_currency"])
        note = request.form.get("note", "").strip()
        settlement_date = request.form.get("settlement_date")

        if not paid_by or not paid_to:
            error = "Select both payer and receiver"
        elif paid_by == paid_to:
            error = "Payer and receiver must be different"
        elif not amount_str:
            error = "Amount is required"
        elif currency not in ("EUR", "GBP", "USD"):
            error = "Invalid currency"
        else:
            try:
                amount = float(amount_str)
                if amount <= 0:
                    error = "Amount must be positive"
                elif amount > 999999999.99:
                    error = "Amount too large"
                else:
                    amount_cents = round(amount * 100)
            except ValueError:
                error = "Invalid amount"

        if not error:
            db.update_settlement(
                settlement_id=settlement_id,
                paid_by=paid_by,
                paid_to=paid_to,
                amount_cents=amount_cents,
                currency=currency,
                note=note,
                settlement_date=settlement_date,
                updated_by=g.user["id"],
            )

            events.append_event(
                event_type="settlement_updated",
                aggregate_type="group",
                aggregate_id=group["id"],
                payload={
                    "settlement_id": settlement_id,
                    "amount": bal.format_amount(amount_cents, currency),
                },
                actor_id=g.user["id"],
            )

            return redirect(url_for("view_settlement", settlement_id=settlement_id))

    return render_template(
        "settlement_form.html",
        group=group,
        members=members,
        settlement=settlement,
        error=error,
    )


@app.route("/settlements/<settlement_id>/delete", methods=["POST"])
def delete_settlement(settlement_id):
    """Delete settlement."""
    settlement = db.get_settlement_by_id(settlement_id)
    if not settlement:
        abort(404)

    if not db.is_group_member(settlement["group_id"], g.user["id"]):
        abort(403)

    group_id = settlement["group_id"]
    db.delete_settlement(settlement_id)

    events.append_event(
        event_type="settlement_deleted",
        aggregate_type="group",
        aggregate_id=group_id,
        payload={"settlement_id": settlement_id},
        actor_id=g.user["id"],
    )

    return redirect(url_for("view_group", group_id=group_id))


@app.route("/api/exchange-rates")
def api_exchange_rates():
    """Get current exchange rates."""
    rates = exchange.get_cached_rates()
    supported = {
        "EUR": rates.get("EUR", 1.0),
        "GBP": rates.get("GBP"),
        "USD": rates.get("USD"),
    }
    return jsonify({"rates": supported, "base": "EUR"})


def require_admin():
    """Check if current user is admin, abort 403 if not."""
    if not g.user or not db.is_admin(g.user["id"]):
        abort(403)


@app.route("/admin")
def admin_dashboard():
    """Admin dashboard with system stats."""
    require_admin()
    stats = db.get_system_stats()
    return render_template("admin/dashboard.html", stats=stats)


@app.route("/admin/users")
def admin_users():
    """Admin users list."""
    require_admin()
    search = request.args.get("q", "").strip()
    users = db.get_all_users(search if search else None)
    return render_template("admin/users.html", users=users, search=search)


@app.route("/admin/users/<user_id>")
def admin_user_detail(user_id):
    """Admin user detail view."""
    require_admin()
    user = db.get_user_by_id(user_id)
    if not user:
        abort(404)
    groups = db.get_user_groups_admin(user_id)
    user_events = db.get_all_events(aggregate_type="user", limit=20)
    user_events = [e for e in user_events if e["actor_id"] == user_id][:20]
    return render_template("admin/user_detail.html", user=user, groups=groups, events=user_events)


@app.route("/admin/groups")
def admin_groups():
    """Admin groups list."""
    require_admin()
    search = request.args.get("q", "").strip()
    groups = db.get_all_groups(search if search else None)
    return render_template("admin/groups.html", groups=groups, search=search)


@app.route("/admin/groups/<group_id>")
def admin_group_detail(group_id):
    """Admin group detail view."""
    require_admin()
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)
    members = db.get_group_members(group_id)
    expenses = db.get_group_expenses(group_id)
    settlements = db.get_group_settlements(group_id)
    balances = bal.calculate_balances(group_id)
    return render_template(
        "admin/group_detail.html",
        group=group,
        members=members,
        expenses=expenses,
        settlements=settlements,
        balances=balances,
        format_amount=bal.format_amount,
    )


@app.route("/admin/events")
def admin_events():
    """Admin events log."""
    require_admin()
    event_type = request.args.get("type", "").strip()
    aggregate_type = request.args.get("agg", "").strip()
    events_list = db.get_all_events(
        event_type=event_type if event_type else None,
        aggregate_type=aggregate_type if aggregate_type else None,
        limit=200,
    )
    return render_template(
        "admin/events.html",
        events=events_list,
        event_type=event_type,
        aggregate_type=aggregate_type,
    )


@app.errorhandler(401)
def unauthorized(e):
    return render_template("errors/401.html"), 401


@app.errorhandler(403)
def forbidden(e):
    return render_template("errors/403.html"), 403


@app.errorhandler(404)
def not_found(e):
    return render_template("errors/404.html"), 404


@app.errorhandler(500)
def server_error(e):
    return render_template("errors/500.html"), 500


if __name__ == "__main__":
    db.init_db()
    app.run(debug=True, port=8000)
