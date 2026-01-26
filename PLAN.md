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

## Phase 10: Event Sourcing & Activity Feed
Goal: Implement event sourcing architecture and activity feed.

- [ ] Add events table to schema
- [ ] Create events.py module (append event, helpers)
- [ ] Migrate existing writes to emit events:
  - [ ] user_created, user_updated
  - [ ] group_created, group_updated
  - [ ] member_joined, member_left, member_removed
  - [ ] member_invited, invite_accepted, invite_declined, invite_cancelled
  - [ ] expense_created, expense_updated, expense_deleted
  - [ ] settlement_created, settlement_updated, settlement_deleted
- [ ] Add manager system (is_manager column, promote/step-down)
  - [ ] member_promoted, manager_stepped_down events
- [ ] Activity feed: query events table for group
- [ ] Display activity in group view

## Phase 11: Polish
Goal: Error handling, edge cases, QR codes.

- [ ] Error pages (400, 403, 404, 500)
- [ ] QR code for invite link
- [ ] Input validation (all fields)
- [ ] CSRF protection
- [ ] Responsive testing

---

## Current Status
**Phase 9 complete. Starting Phase 10 (Activity Feed).**
