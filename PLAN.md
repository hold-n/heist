# Heist - Delivery Plan

## Approach
Small incremental deliveries. Each phase results in a working app.

---

## Phase 1: Foundation & Auth ✅
Goal: App runs, authenticates users, shows empty groups list.

- [x] Project structure (app.py, db.py, requirements.txt)
- [x] Database schema (schema.sql)
- [x] DB connection helper with foreign keys enabled
- [x] Flask app with exe.dev auth middleware
- [x] Flask-Session (filesystem)
- [x] Auto-create user from headers
- [x] Base template with nav header
- [x] Minimal CSS (Inter font, purple accent)
- [x] Groups list page (empty state)
- [x] Gunicorn config
- [x] systemd service
- [x] Deploy & verify

## Phase 2: User Profile ✅
Goal: Users can set username and display name.

- [x] Profile page (`/profile`)
- [x] Update username (unique, validated)
- [x] Update display name
- [x] Show email (read-only)

## Phase 3: Groups CRUD ✅
Goal: Users can create groups and view them.

- [x] Create group form (`/groups/new`)
- [x] Create group POST handler
- [x] Group view page (`/groups/<id>`)
- [x] Groups list shows user's groups
- [x] Membership check middleware

## Phase 4: Group Membership ✅
Goal: Users can join/leave groups, creator can manage members.

- [x] Group settings page (creator only)
- [x] Generate invite link
- [x] Join via invite link (`/invite/<token>`)
- [x] Leave group (if balance zero)
- [x] Invite by username/email
- [x] Accept/decline invites
- [x] Pending invites on groups list
- [x] Remove member (creator, if balance zero)
- [x] Cancel pending invite

## Phase 5: Expenses (Equal Split) ✅
Goal: Users can add expenses with equal split.

- [x] Expense form page (`/groups/<id>/expenses/new`)
- [x] Create expense (equal split only)
- [x] Expense detail page
- [x] Expenses list in group view
- [x] Edit expense
- [x] Delete expense (two-press confirm)

## Phase 6: Balances ✅
Goal: Show who owes whom per currency.

- [x] Balance calculation (per-currency)
- [x] Display balances in group view
- [x] Color coding (red/green)

## Phase 7: Settlements ✅
Goal: Users can record settlements.

- [x] Settlement form
- [x] Create settlement
- [x] Settlements affect balances
- [ ] Show in activity feed (Phase 10)

## Phase 8: Advanced Splits ✅
Goal: All split types working.

- [x] Percentage split
- [x] Shares split
- [x] Exact amounts split
- [x] Live preview (client-side JS)
- [x] Validation

## Phase 9: Exchange Rates & Simplification ✅
Goal: Multi-currency support with settlement suggestions.

- [x] Fetch ECB rates
- [x] Cache in DB
- [x] API endpoint for rates
- [x] Simplification algorithm
- [x] "Settle up" suggestions

## Phase 10: Event Sourcing & Activity Feed ✅
Goal: Implement event sourcing architecture and activity feed.

- [x] Add events table to schema
- [x] Create events.py module (append event, helpers)
- [x] Emit events for key actions:
  - [x] group_created
  - [x] member_joined, member_left, member_removed
  - [x] member_invited, invite_accepted, invite_declined, invite_cancelled
  - [x] expense_created, expense_updated, expense_deleted
  - [x] settlement_created
  - [x] member_promoted, manager_stepped_down
- [x] Add manager system (is_manager column, promote/step-down)
- [x] Activity feed: query events table for group
- [x] Display activity in group view

## Phase 11: Polish ✅
Goal: Error handling, edge cases, QR codes.

- [x] Error pages (401, 403, 404, 500)
- [x] QR code for invite link
- [x] Input validation (key fields)
- [x] CSRF protection (Flask-WTF)
- [x] Integration tests (12 tests)

---

## Phase 12: Admin Panel
Goal: Read-only admin panel for system oversight.

- [ ] Add is_admin column to users table
- [ ] Admin middleware (check is_admin, 403 if not)
- [ ] Admin link in nav (visible to admins only)
- [ ] Dashboard with system stats (`/admin`)
- [ ] Users list with search (`/admin/users`)
- [ ] User detail (`/admin/users/<id>`)
- [ ] Groups list with search (`/admin/groups`)
- [ ] Group detail (`/admin/groups/<id>`)
- [ ] Events log with filters (`/admin/events`)

---

## Current Status
**Phase 11 complete. Starting Phase 12 (Admin Panel).**
