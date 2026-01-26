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

## Phase 12: Admin Panel ✅
Goal: Read-only admin panel for system oversight.

- [x] Add is_admin column to users table
- [x] Admin middleware (check is_admin, 403 if not)
- [x] Admin link in nav (visible to admins only)
- [x] Dashboard with system stats (`/admin`)
- [x] Users list with search (`/admin/users`)
- [x] User detail (`/admin/users/<id>`)
- [x] Groups list with search (`/admin/groups`)
- [x] Group detail (`/admin/groups/<id>`)
- [x] Events log with filters (`/admin/events`)

---

## Current Status
**Phase 12 complete.**

---

## Phase 13: Multiple Payers ✅
Goal: Support expenses paid by multiple people.

- [x] "Split payment" toggle on expense form
- [x] Multiple payers UI (add/remove payers, individual amounts)
- [x] Total calculated from payer amounts
- [x] "Single payer" link to collapse back
- [x] Update expense creation/editing to handle multiple payers

## Phase 14: Settlement Management ✅
Goal: Full CRUD for settlements.

- [x] Settlement detail page (`/settlements/<id>`)
- [x] Edit settlement form (`/settlements/<id>/edit`)
- [x] Update settlement (`POST /settlements/<id>`)
- [x] Delete settlement (`POST /settlements/<id>/delete`)
- [ ] Show exchange rate in settlement form (deferred)

## Phase 15: Two-Press Delete ✅
Goal: Safer deletion with confirmation.

- [x] Two-press delete for expenses (first press shows "Confirm", second deletes)
- [x] Two-press delete for settlements
- [x] Client-side JS for state management

## Phase 16: HTMX Partials ✅
Goal: Partial page updates without full reload.

- [x] `GET /groups/<id>/balances` partial
- [x] `GET /groups/<id>/expenses-list` partial
- [x] `GET /groups/<id>/activity` partial
- [x] Wire up HTMX in templates (refresh button for balances)

## Phase 17: Timezone Handling ✅
Goal: Proper UTC storage with local display.

- [x] Store all timestamps as UTC (already done - SQLite default)
- [x] Client-side JS to convert UTC → local on display
- [x] Forms use `datetime-local` input type (browser handles conversion)

## Phase 18: Session Optimization ✅
Goal: Cache user_id in session to reduce DB lookups.

- [x] Store user_id in session after first lookup
- [x] Check session before DB lookup on each request
- [x] Invalidate session cache if user not found

## Phase 19: Event Sourcing Writes
Goal: True event sourcing where events drive state.

- [ ] Refactor writes to: validate → insert event → update materialized tables
- [ ] Event handlers that update materialized tables from events
- [ ] Ensure consistency between events and materialized state

---

## Future Phases

### Phase 20: Pagination
- [ ] Paginate expenses list in group view
- [ ] Paginate activity feed
- [ ] Paginate admin lists (users, groups, events)

### Phase 21: CSV Export
- [ ] Export group expenses as CSV
- [ ] Export group balances as CSV

### Phase 22: Telegram Integration
- [ ] Store telegram handle on user profile
- [ ] Telegram bot for notifications
- [ ] Notify on new expenses, settlements, invites

### Phase 23: Public Auth
- [ ] Passkeys/WebAuthn support
- [ ] OAuth providers (Google, GitHub)
- [ ] Magic link email login
- [ ] Telegram Login
