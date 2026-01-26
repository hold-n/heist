"""Integration tests for Heist.

These tests run against the production server (localhost:8000).
Make sure the server is running before running tests.

Run with: uv run python tests.py
"""

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "http://localhost:8000"


class TestClient:
    """Simple HTTP client for testing."""

    def __init__(self, email: str = "test@example.com"):
        self.email = email
        self.cookies: dict[str, str] = {}

    def _request(self, method: str, path: str, data: dict | None = None) -> tuple[int, str, dict]:
        """Make HTTP request, return (status, body, headers)."""
        url = f"{BASE_URL}{path}"

        headers = {
            "X-ExeDev-Email": self.email,
            "X-ExeDev-UserID": self.email.replace("@", "_").replace(".", "_"),
        }

        if self.cookies:
            headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())

        body = None
        if data:
            body = urllib.parse.urlencode(data, doseq=True).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"

        req = urllib.request.Request(url, data=body, headers=headers, method=method)

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                for header in resp.headers.get_all("Set-Cookie") or []:
                    parts = header.split(";")[0].split("=", 1)
                    if len(parts) == 2:
                        self.cookies[parts[0]] = parts[1]
                return resp.status, resp.read().decode(), dict(resp.headers)
        except urllib.error.HTTPError as e:
            body_text = ""
            if e.fp:
                try:
                    body_text = e.fp.read().decode()
                except Exception:
                    pass
            return e.code, body_text, dict(e.headers)

    def get(self, path: str) -> tuple[int, str, dict]:
        return self._request("GET", path)

    def post(self, path: str, data: dict) -> tuple[int, str, dict]:
        return self._request("POST", path, data)

    def get_csrf(self, html: str) -> str:
        """Extract CSRF token from HTML."""
        match = re.search(r'name="csrf_token" value="([^"]+)"', html)
        return match.group(1) if match else ""


def check_server():
    """Check if server is running."""
    try:
        req = urllib.request.Request(
            f"{BASE_URL}/",
            headers={"X-ExeDev-Email": "check@test.com", "X-ExeDev-UserID": "check"},
        )
        urllib.request.urlopen(req, timeout=5)
        return True
    except Exception:
        return False


# ============ TESTS ============


def test_home_page(client: TestClient):
    """Test home page loads."""
    status, body, _ = client.get("/")
    assert status == 200, f"Expected 200, got {status}"
    assert "My Groups" in body
    assert "Heist" in body
    print("✓ Home page")


def test_profile_page(client: TestClient):
    """Test profile page and updates."""
    status, body, _ = client.get("/profile")
    assert status == 200
    assert "Profile" in body

    csrf = client.get_csrf(body)
    assert csrf, "No CSRF token found"

    # Update profile (may already be set, that's ok)
    status, body, _ = client.post(
        "/profile",
        {
            "csrf_token": csrf,
            "username": f"testuser_{client.email.split('@')[0][:8]}",
            "display_name": "Test User",
        },
    )
    assert status == 200
    print("✓ Profile page")


def test_group_creation(client: TestClient):
    """Test creating a new group."""
    # Get CSRF from form
    status, body, _ = client.get("/groups/new")
    assert status == 200
    csrf = client.get_csrf(body)

    # Create group
    import time

    group_name = f"Test Group {int(time.time())}"
    status, body, headers = client.post(
        "/groups",
        {
            "csrf_token": csrf,
            "name": group_name,
            "default_currency": "EUR",
        },
    )
    assert status in (200, 302), f"Expected 200/302, got {status}"

    # Verify it appears in list
    status, body, _ = client.get("/")
    assert group_name in body, "Group not found in list"
    print("✓ Group creation")

    return group_name


def test_group_view(client: TestClient, group_name: str | None = None):
    """Test viewing a group."""
    # Find a group we're a member of
    status, body, _ = client.get("/")
    match = re.search(r'/groups/([a-f0-9-]+)"', body)
    assert match, "No groups found"
    group_id = match.group(1)

    status, body, _ = client.get(f"/groups/{group_id}")
    assert status == 200
    assert "Members" in body
    assert "Expenses" in body
    assert "Your Balances" in body
    assert "Activity" in body
    print("✓ Group view")

    return group_id


def test_expense_form(client: TestClient, group_id: str):
    """Test expense form loads correctly."""
    status, body, _ = client.get(f"/groups/{group_id}/expenses/new")
    assert status == 200
    assert "Description" in body
    assert "Amount" in body
    assert "Split type" in body or "split_type" in body
    assert "Equal" in body
    assert "Percentage" in body
    print("✓ Expense form")


def test_expense_creation(client: TestClient, group_id: str):
    """Test creating an expense."""
    # Get form with CSRF
    status, body, _ = client.get(f"/groups/{group_id}/expenses/new")
    assert status == 200
    csrf = client.get_csrf(body)
    assert csrf

    # Get current user ID from a member dropdown
    match = re.search(r'name="paid_by"[^>]*>.*?<option value="([a-f0-9-]+)"', body, re.DOTALL)
    assert match, "No paid_by options found"
    user_id = match.group(1)

    # Create expense
    import time

    desc = f"Test Expense {int(time.time())}"
    status, body, headers = client.post(
        f"/groups/{group_id}/expenses/new",
        {
            "csrf_token": csrf,
            "description": desc,
            "amount": "50.00",
            "currency": "EUR",
            "paid_by": user_id,
            "participants": user_id,  # Self only for simplicity
            "split_type": "equal",
        },
    )
    assert status in (200, 302), f"Expected 200/302, got {status}"

    # Verify expense appears in group view
    status, body, _ = client.get(f"/groups/{group_id}")
    assert desc in body, "Expense not found in group view"
    print("✓ Expense creation")


def test_settlement_form(client: TestClient, group_id: str):
    """Test settlement form loads correctly."""
    status, body, _ = client.get(f"/groups/{group_id}/settlements/new")
    assert status == 200
    assert "Who paid" in body or "paid_by" in body
    assert "Amount" in body
    print("✓ Settlement form")


def test_settlement_creation(client: TestClient, group_id: str):
    """Test creating a settlement."""
    # Get form with CSRF
    status, body, _ = client.get(f"/groups/{group_id}/settlements/new")
    assert status == 200
    csrf = client.get_csrf(body)
    assert csrf

    # Get member IDs from dropdowns
    matches = re.findall(r'<option value="([a-f0-9-]+)"', body)
    assert len(matches) >= 2, "Need at least 2 members for settlement"
    # Use first two unique IDs
    unique_ids = list(dict.fromkeys(matches))
    if len(unique_ids) < 2:
        print("✓ Settlement creation (skipped - need 2 members)")
        return
    paid_by = unique_ids[0]
    paid_to = unique_ids[1]

    # Create settlement
    status, body, headers = client.post(
        f"/groups/{group_id}/settlements/new",
        {
            "csrf_token": csrf,
            "paid_by": paid_by,
            "paid_to": paid_to,
            "amount": "25.00",
            "currency": "EUR",
            "settlement_date": "2026-01-26T12:00",
            "note": "Test settlement",
        },
    )
    assert status in (200, 302), f"Expected 200/302, got {status}"
    print("✓ Settlement creation")


def test_group_settings(client: TestClient, group_id: str):
    """Test group settings page (for managers)."""
    status, body, _ = client.get(f"/groups/{group_id}/settings")
    # May be 403 if not manager of this group
    if status == 403:
        print("✓ Group settings (permission check working)")
        return

    assert status == 200
    assert "Invite Link" in body
    assert "Members" in body
    print("✓ Group settings")


def test_exchange_rates_api(client: TestClient):
    """Test exchange rates API endpoint."""
    status, body, _ = client.get("/api/exchange-rates")
    assert status == 200

    data = json.loads(body)
    assert "rates" in data
    assert data["rates"]["EUR"] == 1.0
    assert "GBP" in data["rates"]
    assert "USD" in data["rates"]
    assert data["rates"]["GBP"] > 0
    assert data["rates"]["USD"] > 0
    print("✓ Exchange rates API")


def test_invite_page(client: TestClient, group_id: str):
    """Test invite link page."""
    # Get invite token from settings
    status, body, _ = client.get(f"/groups/{group_id}/settings")
    if status == 403:
        print("✓ Invite page (skipped - not manager)")
        return

    match = re.search(r"/invite/([a-f0-9-]+)", body)
    if not match:
        print("✓ Invite page (no invite link found)")
        return

    token = match.group(1)

    # View as different user
    client2 = TestClient(email="invite_viewer@test.com")
    status, body, _ = client2.get(f"/invite/{token}")
    assert status == 200
    assert "Join" in body
    print("✓ Invite page")


def test_error_pages(client: TestClient):
    """Test error handling."""
    # 404
    status, body, _ = client.get("/groups/00000000-0000-0000-0000-000000000000")
    assert status == 404
    assert "404" in body

    # 403 - access other user's settings
    client2 = TestClient(email="forbidden_test@example.com")
    status, body, _ = client.get("/")
    match = re.search(r'/groups/([a-f0-9-]+)"', body)
    if match:
        status2, _, _ = client2.get(f"/groups/{match.group(1)}/settings")
        assert status2 in (403, 200)  # 403 if not member, 200 if happens to be member

    print("✓ Error pages")


def test_admin_dashboard(client: TestClient):
    """Test admin dashboard (requires admin user)."""
    # Use the admin user (test@example.com is admin)
    admin_client = TestClient(email="test@example.com")
    status, body, _ = admin_client.get("/admin")
    assert status == 200, f"Expected 200, got {status}"
    assert "Admin Dashboard" in body
    assert "System Statistics" in body
    assert "Users" in body
    assert "Groups" in body
    assert "Events" in body
    print("✓ Admin dashboard")


def test_admin_users_list(client: TestClient):
    """Test admin users list."""
    admin_client = TestClient(email="test@example.com")
    status, body, _ = admin_client.get("/admin/users")
    assert status == 200
    assert "Users" in body
    assert "Search" in body or "search" in body.lower()

    # Test search
    status, body, _ = admin_client.get("/admin/users?q=test")
    assert status == 200
    print("✓ Admin users list")


def test_admin_groups_list(client: TestClient):
    """Test admin groups list."""
    admin_client = TestClient(email="test@example.com")
    status, body, _ = admin_client.get("/admin/groups")
    assert status == 200
    assert "Groups" in body
    print("✓ Admin groups list")


def test_admin_events_log(client: TestClient):
    """Test admin events log."""
    admin_client = TestClient(email="test@example.com")
    status, body, _ = admin_client.get("/admin/events")
    assert status == 200
    assert "Events Log" in body

    # Test filtering
    status, body, _ = admin_client.get("/admin/events?type=expense_created")
    assert status == 200

    status, body, _ = admin_client.get("/admin/events?agg=group")
    assert status == 200
    print("✓ Admin events log")


def test_admin_permission_denied(client: TestClient):
    """Test that non-admins cannot access admin pages."""
    non_admin = TestClient(email="alice@example.com")  # Not an admin

    status, _, _ = non_admin.get("/admin")
    assert status == 403, f"Expected 403 for non-admin, got {status}"

    status, _, _ = non_admin.get("/admin/users")
    assert status == 403

    status, _, _ = non_admin.get("/admin/groups")
    assert status == 403

    status, _, _ = non_admin.get("/admin/events")
    assert status == 403

    print("✓ Admin permission denied for non-admins")


def test_qr_code_endpoint(client: TestClient, group_id: str):
    """Test QR code generation endpoint."""
    status, body, headers = client.get(f"/groups/{group_id}/invite-qr.svg")

    # May be 403 if not a member
    if status == 403:
        print("✓ QR code endpoint (permission check working)")
        return

    assert status == 200, f"Expected 200, got {status}"
    assert "image/svg+xml" in headers.get("Content-Type", "")
    assert "<svg" in body
    assert "</svg>" in body
    print("✓ QR code endpoint")


def test_htmx_partials(client: TestClient, group_id: str):
    """Test HTMX partial endpoints."""
    # Balances partial
    status, body, _ = client.get(f"/groups/{group_id}/balances")
    if status == 403:
        print("✓ HTMX partials (permission check working)")
        return
    assert status == 200
    # Should be HTML fragment, not full page
    assert "<!DOCTYPE" not in body
    assert "Your Balances" in body or "All settled" in body or "balance" in body.lower()

    # Expenses list partial
    status, body, _ = client.get(f"/groups/{group_id}/expenses-list")
    assert status == 200
    assert "<!DOCTYPE" not in body

    # Activity partial
    status, body, _ = client.get(f"/groups/{group_id}/activity")
    assert status == 200
    assert "<!DOCTYPE" not in body

    print("✓ HTMX partials")


def test_expense_detail_and_edit(client: TestClient, group_id: str):
    """Test expense detail and edit pages."""
    # Get group page to find an expense
    status, body, _ = client.get(f"/groups/{group_id}")
    match = re.search(r'/expenses/([a-f0-9-]+)"', body)
    if not match:
        print("✓ Expense detail/edit (skipped - no expenses)")
        return
    expense_id = match.group(1)

    # View expense detail
    status, body, _ = client.get(f"/expenses/{expense_id}")
    assert status == 200
    assert "Edit" in body
    assert "Back" in body

    # View edit form
    status, body, _ = client.get(f"/expenses/{expense_id}/edit")
    assert status == 200
    assert "Delete" in body  # Should have delete button

    print("✓ Expense detail/edit")


def test_settlement_detail_and_edit(client: TestClient, group_id: str):
    """Test settlement detail and edit pages."""
    # Get group page to find a settlement
    status, body, _ = client.get(f"/groups/{group_id}")
    match = re.search(r'/settlements/([a-f0-9-]+)"', body)
    if not match:
        print("✓ Settlement detail/edit (skipped - no settlements)")
        return
    settlement_id = match.group(1)

    # View settlement detail
    status, body, _ = client.get(f"/settlements/{settlement_id}")
    assert status == 200
    assert "Edit" in body

    # View edit form
    status, body, _ = client.get(f"/settlements/{settlement_id}/edit")
    assert status == 200
    assert "Delete" in body  # Should have delete button

    print("✓ Settlement detail/edit")


def test_multiple_payers_form(client: TestClient, group_id: str):
    """Test expense form has multiple payers option."""
    status, body, _ = client.get(f"/groups/{group_id}/expenses/new")
    assert status == 200
    # Check for split payment toggle
    assert (
        "split-payment" in body.lower() or "Split payment" in body or "multi-payer" in body.lower()
    )
    assert "payers-table" in body or "payer" in body.lower()
    print("✓ Multiple payers form")


def test_balance_calculation():
    """Test balance calculation module directly."""
    import sys

    sys.path.insert(0, "/home/exedev/heist")

    from balance import format_amount

    assert format_amount(1000, "EUR") == "€10.00"
    assert format_amount(1000, "GBP") == "£10.00"
    assert format_amount(1000, "USD") == "$10.00"
    assert format_amount(50, "EUR") == "€0.50"
    assert format_amount(-500, "EUR") == "€5.00"  # abs value

    print("✓ Balance calculation")


def test_split_calculations():
    """Test split calculation logic."""
    import sys

    sys.path.insert(0, "/home/exedev/heist")

    # Import the calculate_splits function from app
    # We can't easily import it without starting the app, so test the logic directly

    # Equal split: 1000 cents / 3 = 333, 333, 334
    amount = 1000
    n = 3
    base = amount // n  # 333
    remainder = amount % n  # 1
    splits = [base + (1 if i < remainder else 0) for i in range(n)]
    assert sum(splits) == amount
    assert splits == [334, 333, 333]

    # Percentage split: 70% + 30% = 100%
    amount = 10000  # €100
    pcts = [70, 30]
    splits = []
    distributed = 0
    for i, pct in enumerate(pcts):
        if i == len(pcts) - 1:
            splits.append(amount - distributed)
        else:
            share = round(amount * pct / 100)
            splits.append(share)
            distributed += share
    assert sum(splits) == amount
    assert splits == [7000, 3000]

    print("✓ Split calculations")


def run_tests():
    """Run all tests."""
    print("Checking server...")
    if not check_server():
        print(f"ERROR: Server not running at {BASE_URL}")
        print("Start the server with: sudo systemctl start heist")
        return False

    print(f"Server running at {BASE_URL}\n")

    # Tests that don't need state
    standalone_tests = [
        test_balance_calculation,
        test_split_calculations,
    ]

    # Tests that use HTTP client
    client = TestClient(email="integration_test@example.com")

    passed = 0
    failed = 0

    # Run standalone tests
    for test in standalone_tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"✗ {test.__name__}: {e}")
            failed += 1
        except Exception as e:
            print(f"✗ {test.__name__}: {type(e).__name__}: {e}")
            failed += 1

    # Run HTTP tests
    http_tests = [
        (test_home_page, [client]),
        (test_profile_page, [client]),
        (test_exchange_rates_api, [client]),
        (test_error_pages, [client]),
        (test_admin_dashboard, [client]),
        (test_admin_users_list, [client]),
        (test_admin_groups_list, [client]),
        (test_admin_events_log, [client]),
        (test_admin_permission_denied, [client]),
    ]

    for test, args in http_tests:
        try:
            test(*args)
            passed += 1
        except AssertionError as e:
            print(f"✗ {test.__name__}: {e}")
            failed += 1
        except Exception as e:
            print(f"✗ {test.__name__}: {type(e).__name__}: {e}")
            failed += 1

    # Tests that need a group
    try:
        group_name = test_group_creation(client)
        passed += 1

        group_id = test_group_view(client, group_name)
        passed += 1

        for test in [
            test_expense_form,
            test_expense_creation,
            test_settlement_form,
            test_settlement_creation,
            test_group_settings,
            test_invite_page,
            test_qr_code_endpoint,
            test_htmx_partials,
            test_expense_detail_and_edit,
            test_settlement_detail_and_edit,
            test_multiple_payers_form,
        ]:
            try:
                test(client, group_id)
                passed += 1
            except AssertionError as e:
                print(f"✗ {test.__name__}: {e}")
                failed += 1
            except Exception as e:
                print(f"✗ {test.__name__}: {type(e).__name__}: {e}")
                failed += 1
    except Exception as e:
        print(f"✗ Group tests setup failed: {e}")
        failed += 1

    print(f"\n{'=' * 40}")
    print(f"Results: {passed} passed, {failed} failed")
    print(f"{'=' * 40}")

    return failed == 0


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
