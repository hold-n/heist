# Heist - Expense Splitting App

## Specification

## Overview

A web application for tracking shared expenses among groups of users. Users can create groups, add expenses, track who owes whom, and settle debts.

## Tech Stack

- **Backend**: Python with Flask, served via Gunicorn + systemd
- **Package management**: uv (no pip/conda)
- **Linting**: ruff
- **Type checking**: ty
- **Database**: SQLite with raw SQL (no ORM)
- **Architecture**: Hybrid event sourcing (events are source of truth, materialized tables for reads)
- **Frontend**: HTMX (latest) + minimal CSS
- **Auth**: exe.dev headers (`X-ExeDev-UserID`, `X-ExeDev-Email`)
- **Sessions**: Server-side (filesystem-backed), cookie holds session ID only

## Authentication

**Current implementation (exe.dev private mode):**

exe.dev proxy provides headers on every request:
- `X-ExeDev-UserID`: Stable unique user identifier  
- `X-ExeDev-Email`: User's email address

On each request:
1. Read exe.dev headers
2. Lookup user by email in DB
3. If not found, create user record (UUID, email from header)
4. Store user ID in server-side session
5. Attach user to request context

No login page needed - if someone can access the app, they're authenticated.

**Sessions:**
- Server-side, filesystem-backed (Flask-Session)
- Cookie holds only session ID (not data)
- Session stores: `user_id`

**Why sessions?**
Even though exe.dev headers arrive on every request, we use sessions because:
1. **Database efficiency**: Avoid looking up user by email on every request. Session caches `user_id`.
2. **Future-proofing**: When we add other auth methods (passkeys, OAuth), sessions provide consistent user identification regardless of auth method.
3. **Request context**: Easy access to current user throughout request handling.

Without sessions, we'd query the DB on every request to map email → user_id. With sessions, we do this once per session.

For local development, use mitmdump to inject test headers:
```bash
mitmdump \
  --mode reverse:http://localhost:8000 \
  --listen-port 3000 \
  --set modify_headers='/~q/X-Exedev-Email/user@example.com' \
  --set modify_headers='/~q/X-Exedev-Userid/usr1234'
```

Special exe.dev URLs:
- Logout: POST `https://chimera-purple.exe.xyz/__exe.dev/logout`

**Future auth options (for public access, no user secrets stored):**
- Passkeys/WebAuthn - browser stores private key, we store only public key
- OAuth providers (Google, GitHub, exe.dev) - we store only provider user ID
- Magic link to email - no secret stored, link contains signed token
- Telegram Login - we store only Telegram user ID, bot token on server for verification

## Implementation Checklist

### Setup
- [ ] Project structure, pyproject.toml (uv)
- [ ] Database schema (schema.sql) with events table + materialized tables
- [ ] Database connection helper (db.py)
- [ ] Event store helpers (append event, update materialized tables)
- [ ] Flask app with middleware for auth (app.py)
- [ ] Server-side sessions (Flask-Session, filesystem, no expiry)
- [ ] Gunicorn config
- [ ] systemd service file
- [ ] Base HTML template with nav header (logo, username link)
- [ ] CSS (flat, minimal, responsive)
- [ ] Error pages (400, 403, 404, 500)

### Auth & Users
- [ ] Read exe.dev headers on each request
- [ ] Auto-create user from email if not exists
- [ ] Store user_id in session
- [ ] Profile page (`/profile`)
- [ ] User can set/change username (unique)
- [ ] User can set display name

### Groups
- [ ] Create group (name, default currency)
- [ ] View group list
- [ ] View single group (balances, expenses, activity)
- [ ] Group settings page (managers only)
- [ ] Rename group
- [ ] Change default currency
- [ ] Generate invite link
- [ ] Display invite QR code
- [ ] Join via invite link
- [ ] Invite user by username or email (creates pending invite, or shows notification if duplicate)
- [ ] Accept/decline invite
- [ ] Cancel pending invite (managers)
- [ ] Leave group (if balance zero and not manager)
- [ ] Remove member (managers only, if balance zero)
- [ ] Promote member to manager
- [ ] Step down as manager (not if last manager)

### Expenses
- [ ] Create expense form (separate page)
- [ ] Single payer mode (default): amount + paid by dropdown
- [ ] "Split payment" toggle to expand multiple payers mode
- [ ] Multiple payers: add/remove payers, individual amounts
- [ ] Currency input (defaults to group currency)
- [ ] Description input
- [ ] Date picker (default: today)
- [ ] Participant checkboxes (default: all)
- [ ] Split type: equal
- [ ] Split type: percentage
- [ ] Split type: shares
- [ ] Split type: exact amounts
- [ ] Live preview of split
- [ ] Validation (percentages sum to 100, exact sums to total)
- [ ] Edit expense
- [ ] Delete expense (two-press confirmation)
- [ ] Expense detail view

### Settlements
- [ ] Create settlement form
- [ ] From/to user selection
- [ ] Amount + currency
- [ ] Date picker
- [ ] Optional note
- [ ] Show current exchange rate
- [ ] Edit settlement
- [ ] Delete settlement (two-press confirmation)

### Balances
- [ ] Calculate per-currency balances
- [ ] Display per-currency balances ("You owe Bob: €30, $10")
- [ ] Simplification algorithm (convert to EUR, minimize transactions)
- [ ] Display simplified "settle up" suggestions

### Exchange Rates
- [ ] Fetch rates from ECB
- [ ] Cache rates in DB
- [ ] Refresh daily (or on-demand if stale)
- [ ] API endpoint for current rates

### Activity Feed
- [ ] Display activity feed in group view (query events table)

### Admin Panel
- [ ] is_admin flag on users table
- [ ] Admin middleware (check is_admin, return 403 if not)
- [ ] Admin link in nav (visible to admins only)
- [ ] Dashboard with system stats
- [ ] Users list with search
- [ ] User detail (info, groups, activity)
- [ ] Groups list with search
- [ ] Group detail (info, members, expenses, balances)
- [ ] Events log with filters

### UI/UX
- [ ] Responsive layout (mobile + desktop)
- [ ] Inter font
- [ ] Dark purple accent (#5B21B6)
- [ ] Muted red/green for balances
- [ ] No modals - all forms on separate pages
- [ ] No shadows, flat design
- [ ] Elements stay put, only get disabled
- [ ] Empty states with same UI structure
- [ ] Currency display: amount + symbol ("50.00 €")
- [ ] Date display: YYYY-MM-DD HH:MM
- [ ] Timezone conversion (UTC storage, client-side JS converts to/from local TZ)

---

## Core Concepts

### Users
- Separate entity with random primary ID (UUID)
- Unique username (user-chosen, for discovery/adding to groups)
- Optional email, telegram (for notifications only, not auth)
- Currently auto-created from exe.dev email header on first access
- Can belong to multiple groups

**Adding users to groups:**
- By username or email → sends group invite, user must accept
- Invite link → user clicks to join directly (as regular member, not manager)
- QR code → displays invite link as QR, scannable to join

### Groups
- Named collection of users
- Has one or more managers (creator becomes first manager)
- Has a magic invite link for others to join
- Has a default currency (EUR, GBP, or USD)
- Groups are retained indefinitely (no deletion)

### Group Membership
- Managers can invite members by username or email (must exist in DB - i.e., must have logged in once)
- Invited user must accept the invite to join
- Managers can generate magic invite links for anyone to join
- Members can leave if their balance is zero (managers cannot leave, must step down first)
- Managers can remove non-manager members if their balance is zero
- Managers can promote members to manager
- Managers can step down (only if not the last manager)

### Expenses
- **Payers**: One or more people who paid (must be group members), each with their own amount
- **Total amount**: Sum of all payer contributions (positive)
- **Currency**: EUR (default), GBP, USD
- **Description**: What the expense was for
- **Date**: When the expense occurred
- **Participants**: Subset of group members (defaults to all)
- **Split type**: How to divide the expense
  - Equal: Split evenly among participants
  - Percentage: Each participant pays a percentage (must sum to 100%)
  - Shares: Integer shares (e.g., 1:2:1 ratio)
  - Exact amounts: Specify exact amount per participant (must sum to total)
- Anyone in the group can create/edit/delete expenses
- Editing/deleting recalculates all balances

**Example: Poker night**
```
Expense: "Poker night" - €160 total
Paid by: Alice €20, Bob €20, Carol €20, Dave €20, Eve €20, Frank €40
Split (percentage): Alice 50%, Bob 30%, Carol 20%

Result:
- Alice: paid €20, owes €80 → owed €60 by others
- Bob: paid €20, owes €48 → owed €28 by others  
- Carol: paid €20, owes €32 → owed €12 by others
- Dave: paid €20, owes €0 → owes €20
- Eve: paid €20, owes €0 → owes €20
- Frank: paid €40, owes €0 → owes €40
```

### Settlements
- Record of one user paying another to settle debt
- Has amount, currency, date, and optional note
- Reduces debt between two users
- Anyone in the group can create/edit/delete settlements

### Debt Graph
- Per-currency directed graph of who owes whom
- Stored precisely - exact debt in each currency at all times
- Example: Alice owes Bob €30, Carol owes Alice $20

### Simplification
- For **display** and **settlement suggestions** only
- Convert all debts to EUR using reference exchange rates
- Minimize number of transactions needed to settle all debts
- Original per-currency debts remain stored and accurate
- Recalculated on demand, not stored

### Exchange Rates
- Source: European Central Bank daily XML feed (free, no API key)
- Cached on backend, refresh if older than 24 hours
- If ECB unavailable, use stale cached rates (show "rates as of DATE" warning)
- Base currency: EUR; supported: EUR, GBP, USD
- Used for simplification and settlement display

## UI Screens

### 1. Groups List (`/`)
- List of user's groups (cards or rows)
- Each shows: group name, member count, your net balance (simplified)
- "Create group" button always visible (not hidden when empty)
- Pending invites section (if any) - accept/decline buttons
- Click group → go to group view

### 2. Group View (`/groups/<id>`)
Single scrollable page with sections:

**Header**
- Group name
- Member avatars/names
- Settings link (for managers)
- "Leave group" button (if balance is zero and not a manager)

**Your Balances**
- Per-currency balances with each member
- "You owe Bob: €30, $10" or "Bob owes you: €20"
- Color: muted red for owe, muted green for owed

**Settle Up Section**
- Simplified suggestions: "Pay Bob €45 to settle all debts"
- "Record settlement" button

**Expenses Section**
- "Add expense" button
- List of expenses (most recent first)
- Each shows: description, amount, who paid, date, split summary
- Click → go to expense detail/edit page

**Activity Feed Section**
- Chronological feed (most recent first)
- Shows: expense added/edited/deleted, settlement added/edited/deleted, member joined/left/removed/promoted, manager stepped down
- Who did it and when

### 3. Create Group (`/groups/new`)
- Group name input
- Default currency dropdown (EUR, GBP, USD)
- Submit → creates group, redirects to group view

### 4. Group Settings (`/groups/<id>/settings`)
- Only accessible by managers
- Rename group
- Change default currency
- Invite member by username or email (sends invite, must accept)
- If user already member or has pending invite, show notification (no duplicate invite)
- Magic invite link (copy button)
- QR code for invite link
- Pending invites list (can cancel)
- Members list with:
  - "Promote to manager" button (for non-managers)
  - "Remove" button (for non-managers with zero balance)
- Manager list with "Step down" button (disabled if last manager)

### 5. Join Group (`/invite/<token>`)
- Shows group name
- "Join" button
- After join → redirect to group view

### 6. Expense Form (`/groups/<id>/expenses/new`, `/expenses/<id>/edit`)
Separate page (no modals):
- Description input
- Currency dropdown (defaults to group's default currency)
- Date/time picker (defaults to now)
- **Paid by section** (default: single payer mode):
  - Amount input
  - "Paid by" dropdown (defaults to current user)
  - "Split payment..." link to expand multiple payers
  - **Multiple payers mode** (when expanded):
    - Amount input hidden (total is sum of payer amounts)
    - List of payers, each with name dropdown + amount input
    - "Add payer" button
    - Total shown (calculated from payer amounts)
    - "Single payer" link to collapse back (restores amount input)
- Split type tabs: Equal | Percentage | Shares | Exact
- Participant checkboxes (all checked by default)
- Per split type:
  - Equal: just checkboxes
  - Percentage: checkbox + percentage input per person (must sum to 100)
  - Shares: checkbox + shares input per person
  - Exact: checkbox + amount input per person (must sum to total)
- Live preview of who owes what
- Submit / Cancel buttons
- For edit: Delete button (two-press: first press changes to "Confirm delete", second press deletes)

### 7. Settlement Form (`/groups/<id>/settlements/new`, `/settlements/<id>/edit`)
Separate page:
- "Who paid" dropdown
- "Who received" dropdown
- Amount input
- Currency dropdown
- Date picker
- Note input (optional)
- Current exchange rate shown (informational, for cross-currency context)
- Submit / Cancel buttons
- For edit: Delete button (two-press confirmation)

### 8. Settlement Detail (`/settlements/<id>`)
- Full settlement details
- Who paid, who received, amount, date, note
- Edit button
- Back to group link

### 9. Expense Detail (`/expenses/<id>`)
- Full expense details
- Who paid, amount, date, description
- Split breakdown (who owes what)
- Edit button
- Back to group link

### 10. User Profile (`/profile`)
- View/edit username (unique, for discovery)
- View/edit display name
- View email (from exe.dev, read-only for now)
- Future: telegram handle for notifications
- Back link to groups list

### 11. Admin Panel (`/admin`) - admins only

**Dashboard (`/admin`)**
- System stats: total users, groups, expenses, settlements
- Link to users, groups, events

**Users list (`/admin/users`)**
- List all users with email, username, created_at
- Search by email or username
- Click → user detail

**User detail (`/admin/users/<id>`)**
- User info (email, username, display_name, created_at)
- List of groups they belong to
- Recent activity (events by this user)

**Groups list (`/admin/groups`)**
- List all groups with name, member count, created_at
- Search by name
- Click → group detail

**Group detail (`/admin/groups/<id>`)**
- Group info (name, currency, created_at)
- Members list (with manager status)
- Recent expenses and settlements
- Balances summary

**Events log (`/admin/events`)**
- Chronological list of all events (most recent first)
- Filter by event type, aggregate type
- Search by aggregate_id

## UI Design Principles

### Navigation
- **Persistent header**: Always visible, contains:
  - App name/logo (links to groups list)
  - Current user's username (links to profile)
  - Admin link (only visible to admins)
- **Back buttons**: On form pages and detail pages, link back to parent
- **No breadcrumbs**: Keep it simple
- **No hamburger menus**: Content scrolls, nav stays visible

### Layout
- **Minimal**: No unnecessary elements
- **Flat**: No shadows, no gradients
- **Persistent**: Elements stay put, never disappear - only get disabled
- **No modals**: All forms on separate pages
- **Responsive**: Single column on mobile, wider on desktop
- **Scroll-based navigation on mobile**: No hamburger menus

### Colors
- **Background**: White or very light gray
- **Text**: Near-black (#1a1a1a)
- **Accent**: Dark purple (#5B21B6) for buttons, links, interactive elements
- **Positive balance**: Muted green (#166534) - classy, not flashy
- **Negative balance**: Muted red (#991B1B) - classy, not flashy
- **Borders**: Light gray (#e5e5e5)
- **Disabled**: Gray (#9ca3af)

### Typography
- **Font**: Inter (widely available, clean sans-serif)
- **Fallback**: system-ui, -apple-system, sans-serif
- **Sizes**: 14px base, 16px for important text, 12px for secondary

### Spacing
- Consistent 8px grid
- Generous padding in touch targets (min 44px height on mobile)

### Currency Display
- Amount followed by symbol: "50.00 €", "30.00 £", "25.00 $"

### Empty States
- Same UI as populated state
- Buttons always visible
- Text like "No expenses yet" where list would be

### Animations
- Minimal or none
- Subtle transitions on hover states (0.15s)
- No sliding, fading, or disappearing elements

### Loading & Rendering
- **Server-side rendering**: Full pages rendered on server, no progressive loading
- **No spinners**: Aim to avoid loading states entirely
- **HTMX for partials**: Only for refreshing sections without full page reload
- **Client-side JS**: Minimal, for timezone conversion, split preview, two-press delete, multiple payers toggle. No build step.

## Database Schema

```sql
-- Enable foreign key enforcement (must be done on each connection)
PRAGMA foreign_keys = ON;

-- EVENT LOG (source of truth)
CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    event_type TEXT NOT NULL,
    aggregate_type TEXT NOT NULL,  -- 'user' or 'group'
    aggregate_id TEXT NOT NULL,    -- user_id or group_id (group events include expenses, settlements, membership)
    payload TEXT NOT NULL,         -- JSON with full event data
    actor_id TEXT,                 -- user who triggered the event (null for system events)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_events_aggregate ON events(aggregate_type, aggregate_id);
CREATE INDEX idx_events_type ON events(event_type);

-- Event types:
-- user_created, user_updated
-- group_created, group_updated
-- member_joined, member_left, member_removed, member_promoted, manager_stepped_down
-- member_invited, invite_accepted, invite_declined, invite_cancelled
-- expense_created, expense_updated, expense_deleted
-- settlement_created, settlement_updated, settlement_deleted

-- MATERIALIZED TABLES (derived from events, for fast reads)

-- Users (our own entity, currently auto-created from exe.dev headers)
CREATE TABLE users (
    id TEXT PRIMARY KEY,  -- UUID
    username TEXT UNIQUE,  -- user-chosen, for discovery (nullable until set)
    email TEXT UNIQUE,  -- from exe.dev header, nullable in future
    display_name TEXT,
    telegram TEXT,  -- for future notifications
    is_admin BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Groups
CREATE TABLE groups (
    id TEXT PRIMARY KEY,  -- UUID
    name TEXT NOT NULL,
    default_currency TEXT NOT NULL DEFAULT 'EUR',
    invite_token TEXT UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Group membership
CREATE TABLE group_members (
    group_id TEXT REFERENCES groups(id),
    user_id TEXT REFERENCES users(id),
    is_manager BOOLEAN NOT NULL DEFAULT FALSE,
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (group_id, user_id)
);

-- Group invites (when inviting by username/email)
CREATE TABLE group_invites (
    id TEXT PRIMARY KEY,  -- UUID
    group_id TEXT REFERENCES groups(id),
    invited_user_id TEXT REFERENCES users(id),
    invited_by TEXT REFERENCES users(id),
    status TEXT NOT NULL DEFAULT 'pending',  -- 'pending', 'accepted', 'declined'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    responded_at TIMESTAMP
);

-- Expenses
CREATE TABLE expenses (
    id TEXT PRIMARY KEY,  -- UUID
    group_id TEXT REFERENCES groups(id),
    total_amount_cents INTEGER NOT NULL,  -- sum of all payer contributions
    currency TEXT NOT NULL DEFAULT 'EUR',
    description TEXT,
    expense_date TIMESTAMP NOT NULL,  -- UTC, includes time
    split_type TEXT NOT NULL, -- 'equal', 'percentage', 'shares', 'exact'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT REFERENCES users(id),
    updated_at TIMESTAMP,
    updated_by TEXT REFERENCES users(id)
);

-- Expense payers (who paid and how much)
CREATE TABLE expense_payers (
    expense_id TEXT REFERENCES expenses(id) ON DELETE CASCADE,
    user_id TEXT REFERENCES users(id),
    amount_cents INTEGER NOT NULL,  -- how much this person paid
    PRIMARY KEY (expense_id, user_id)
);

-- Expense participants and their share
CREATE TABLE expense_splits (
    expense_id TEXT REFERENCES expenses(id) ON DELETE CASCADE,
    user_id TEXT REFERENCES users(id),
    share_value INTEGER NOT NULL, -- percentage*100, shares count, or cents depending on split_type
    owed_amount_cents INTEGER NOT NULL, -- calculated amount this user owes in cents
    PRIMARY KEY (expense_id, user_id)
);

-- Settlements (one user pays another)
CREATE TABLE settlements (
    id TEXT PRIMARY KEY,  -- UUID
    group_id TEXT REFERENCES groups(id),
    paid_by TEXT REFERENCES users(id),
    paid_to TEXT REFERENCES users(id),
    amount_cents INTEGER NOT NULL,  -- stored as cents
    currency TEXT NOT NULL DEFAULT 'EUR',
    note TEXT,
    settlement_date TIMESTAMP NOT NULL,  -- UTC, includes time
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by TEXT REFERENCES users(id),
    updated_at TIMESTAMP,
    updated_by TEXT REFERENCES users(id)
);

-- Activity feed: query events table filtered by aggregate_id (group_id)
-- No separate activity_log table needed

-- Exchange rate cache
CREATE TABLE exchange_rates (
    currency TEXT PRIMARY KEY,
    rate_to_eur REAL NOT NULL,  -- exchange rates are OK as float
    fetched_at TIMESTAMP NOT NULL
);
```

## URL Routes

### Pages (return HTML)
```
GET  /                          → Groups list
GET  /groups/new                → Create group form
POST /groups                    → Create group (redirect to group view)
GET  /groups/<id>               → Group view
GET  /groups/<id>/settings      → Group settings (managers only)
POST /groups/<id>/settings      → Update group settings
GET  /groups/<id>/expenses/new  → New expense form
POST /groups/<id>/expenses      → Create expense (redirect to group)
GET  /expenses/<id>             → Expense detail
GET  /expenses/<id>/edit        → Edit expense form
POST /expenses/<id>             → Update expense (redirect to group)
POST /expenses/<id>/delete      → Delete expense (redirect to group)
GET  /groups/<id>/settlements/new → New settlement form
POST /groups/<id>/settlements   → Create settlement (redirect to group)
GET  /settlements/<id>          → Settlement detail
GET  /settlements/<id>/edit     → Edit settlement form
POST /settlements/<id>          → Update settlement (redirect to group)
POST /settlements/<id>/delete   → Delete settlement (redirect to group)
GET  /invite/<token>            → Join group page
POST /invite/<token>/join       → Join group (redirect to group)
POST /groups/<id>/leave         → Leave group (redirect to groups list)
POST /groups/<id>/members/<uid>/remove → Remove member (managers only)
POST /groups/<id>/members/<uid>/promote → Promote to manager (managers only)
POST /groups/<id>/step-down            → Step down as manager (not if last manager)
POST /groups/<id>/invite              → Send invite to user by username or email (managers only)
POST /invites/<id>/accept               → Accept group invite
POST /invites/<id>/decline              → Decline group invite
POST /invites/<id>/cancel               → Cancel pending invite (managers only)
GET  /profile                           → User profile page
POST /profile                           → Update profile (username, display_name)

# Admin (read-only, admins only)
GET  /admin                     → Admin dashboard
GET  /admin/users               → Users list
GET  /admin/users/<id>          → User detail
GET  /admin/groups              → Groups list
GET  /admin/groups/<id>         → Group detail
GET  /admin/events              → Events log
```

### HTMX Partials (return HTML fragments)
```
GET /groups/<id>/balances       → Balances section
GET /groups/<id>/expenses-list  → Expenses list section
GET /groups/<id>/activity       → Activity feed section
```

### API (return JSON)
```
GET /api/exchange-rates         → Current cached rates
```

## Debt Calculation Algorithm

### Per-Currency Balance Calculation
For each currency in a group:
1. For each expense in that currency:
   - Each payer is owed `(their_contribution - their_share)` if positive
   - Each payer owes `(their_share - their_contribution)` if negative
   - Non-payer participants owe their full share to the payers (distributed proportionally)
2. For each settlement in that currency:
   - Reduce debt from `paid_by` to `paid_to` by amount
3. Result: directed graph of debts per currency

**Detailed calculation:**
```
For each participant:
  net = amount_paid - amount_owed
  if net > 0: they are owed money (creditor)
  if net < 0: they owe money (debtor)

Debt assignment:
  Debtors owe creditors proportionally to creditor's net position
```

**Rounding:**
- All calculations in cents (integers)
- When splitting, distribute remainder cents one-by-one to participants (first N participants get +1 cent)
- Example: €10.00 split 3 ways = 334 + 333 + 333 cents

### Simplification Algorithm (for display/settlement suggestions)
1. Convert all per-currency debts to EUR using current exchange rates
2. Calculate net balance for each user (positive = owed money, negative = owes money)
3. Greedily match largest creditor with largest debtor
4. Repeat until all balanced
5. Return simplified list of "A pays B €X" transactions

## File Structure

```
heist/
├── app.py              # Flask app, routes, middleware
├── db.py               # Database connection, raw SQL queries
├── events.py           # Event store: append events, update materialized tables
├── balance.py          # Balance calculation, simplification
├── exchange.py         # ECB rate fetching, caching
├── schema.sql          # Database schema (events + materialized tables)
├── static/
│   └── style.css       # Minimal CSS
├── templates/
│   ├── base.html       # Base template with nav
│   ├── groups.html     # Groups list
│   ├── group.html      # Group view
│   ├── group_new.html  # Create group
│   ├── group_settings.html
│   ├── expense.html    # Expense detail
│   ├── expense_form.html # Create/edit expense
│   ├── settlement.html   # Settlement detail
│   ├── settlement_form.html  # Create/edit settlement
│   ├── invite.html     # Join group
│   ├── profile.html    # User profile
│   ├── partials/
│   │   ├── balances.html
│   │   ├── expenses_list.html
│   │   └── activity.html
│   └── admin/
│       ├── dashboard.html
│       ├── users.html
│       ├── user_detail.html
│       ├── groups.html
│       ├── group_detail.html
│       └── events.html
├── pyproject.toml      # uv project config & dependencies
├── uv.lock             # lockfile
├── gunicorn.conf.py
└── heist.service       # systemd unit file
```

## Event Sourcing

**Architecture:** Hybrid event sourcing
- `events` table is the source of truth (immutable, append-only)
- Materialized tables (users, groups, expenses, etc.) are derived views for fast reads

**Write path:**
1. Validate the action
2. Insert event into `events` table
3. Update materialized tables

**Read path:** Query materialized tables directly (fast)

**Activity feed:** Query `events` table filtered by group_id

**Benefits:**
- Full audit trail: can reconstruct what happened and when
- Can rebuild state from events if needed
- Can answer "what was the state at time X?" by replaying events

## Date & Time Handling

- All timestamps stored as **UTC** in database
- All API/form communication uses **UTC**
- Display format: `YYYY-MM-DD HH:MM` in user's local timezone
- Conversion happens **client-side** via JavaScript:
  - On display: UTC → local timezone (as late as possible)
  - On input: local timezone → UTC (as soon as possible)
- Date/time inputs: HTML `datetime-local` input, JS converts to UTC before submit
- No timezone stored on server - browser handles conversion

## Security

- All routes require exe.dev headers (middleware rejects if missing, returns 401)
- Exception: `/invite/<token>` page is viewable without auth (but joining requires auth)
- Users can only access groups they belong to
- Only group managers can access settings, add/remove members, promote managers
- Admin routes require is_admin=TRUE (return 403 otherwise)
- Admin users set manually via database (no API)
- SQL injection prevented via parameterized queries
- CSRF protection: include `<input type="hidden" name="csrf_token" value="{{ csrf_token }}">` in all forms, validate on POST
- Invite tokens are random UUIDs (unguessable)
- Sessions don't expire (rely on exe.dev auth)

## Input Validation

- **Username**: 3-30 characters, alphanumeric + underscore only
- **Display name**: max 100 characters
- **Group name**: max 100 characters
- **Expense description**: max 500 characters
- **Settlement note**: max 500 characters
- **Amount**: max 999,999,999.99 (stored as cents, max INTEGER safe)
- All text fields trimmed of leading/trailing whitespace

## Error Handling

- Standard error pages for 400, 403, 404, 500
- Form validation errors shown inline
- Duplicate invite attempt shows notification (not error)

## Development Setup

```bash
cd heist

# Install dependencies with uv
uv sync

# Initialize database
uv run python -c "from db import init_db; init_db()"

# Terminal 1: Run Gunicorn
uv run gunicorn -b 127.0.0.1:8000 app:app --reload

# Terminal 2: Run mitmdump for auth headers
mitmdump \
  --mode reverse:http://localhost:8000 \
  --listen-port 3000 \
  --set modify_headers='/~q/X-Exedev-Email/test@example.com' \
  --set modify_headers='/~q/X-Exedev-Userid/testuser123'

# Access at http://localhost:3000

# Lint & type check
uvx ruff check .
uvx ty check .
```

## Production Setup

```bash
sudo cp heist.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable heist
sudo systemctl start heist

# Access at https://chimera-purple.exe.xyz:8000/
```

## Implementation Order

1. **Foundation**: Project setup, DB schema (events + materialized tables), event store helpers, Flask app with auth middleware, base template, error pages
2. **Users & Groups**: Auto-create users (via events), profile page, groups list, create group, group view
3. **Expenses**: Create/edit/delete expense (via events), single payer, equal split
4. **Split Types**: Percentage, shares, exact amounts, live preview, multiple payers
5. **Balances & Settlements**: Balance calculation, display, settlement form (via events), simplification
6. **Exchange Rates**: ECB fetching, caching, multi-currency display
7. **Group Management**: Settings, invites (via events), invite links, QR codes, leave/remove
8. **Activity Feed**: Query and display events for group
9. **Admin Panel**: Dashboard, users list, groups list, events log, search
10. **Polish**: Validation, error handling, mobile testing, production deployment

## TODO / Future Enhancements

- [ ] Pagination on expenses and activity feed
- [ ] CSV export of expenses and balances
- [ ] Email notifications (optional)
- [ ] Recurring expenses
- [ ] Telegram integration for notifications
- [ ] Public access with proper auth (no user secrets stored):
  - Passkeys/WebAuthn (primary) - browser stores key, we store only public key
  - OAuth providers (Google, GitHub, exe.dev) - we store only provider ID
  - Telegram Login - we store only Telegram user ID
  - Magic link to email (fallback)
