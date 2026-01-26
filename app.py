"""Heist - Expense Splitting App."""
import os
from flask import Flask, render_template, request, g, redirect, url_for, abort
from flask_session import Session
from flask_wtf.csrf import CSRFProtect

import db

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-prod")

# Server-side sessions (filesystem)
app.config["SESSION_TYPE"] = "filesystem"
app.config["SESSION_FILE_DIR"] = "/tmp/heist_sessions"
app.config["SESSION_PERMANENT"] = True
app.config["SESSION_USE_SIGNER"] = True
Session(app)

# CSRF protection
csrf = CSRFProtect(app)


@app.before_request
def authenticate():
    """Authenticate user from exe.dev headers or session."""
    # Skip for static files
    if request.path.startswith("/static/"):
        return
    
    # Check exe.dev headers
    email = request.headers.get("X-ExeDev-Email")
    
    if not email:
        # No auth headers - reject request
        abort(401)
    
    # Get or create user
    user = db.get_or_create_user(email)
    g.user = user


@app.context_processor
def inject_user():
    """Make user available in all templates."""
    return {"current_user": getattr(g, "user", None)}


# Routes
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
        
        # Validate username
        if username:
            import re
            if len(username) < 3 or len(username) > 30:
                error = "Username must be 3-30 characters"
            elif not re.match(r'^[a-zA-Z0-9_]+$', username):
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
    
    # Validation
    if not name:
        return render_template("group_new.html", error="Group name is required")
    if len(name) > 100:
        return render_template("group_new.html", error="Group name must be 100 characters or less")
    if default_currency not in ("EUR", "GBP", "USD"):
        return render_template("group_new.html", error="Invalid currency")
    
    group = db.create_group(name, default_currency, g.user["id"])
    return redirect(url_for("view_group", group_id=group["id"]))


@app.route("/groups/<group_id>")
def view_group(group_id):
    """View a single group."""
    group = db.get_group_by_id(group_id)
    if not group:
        abort(404)
    
    # Check membership
    if not db.is_group_member(group_id, g.user["id"]):
        abort(403)
    
    members = db.get_group_members(group_id)
    is_creator = group["created_by"] == g.user["id"]
    
    return render_template("group.html", group=group, members=members, is_creator=is_creator)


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
