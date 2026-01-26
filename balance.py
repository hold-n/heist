"""Balance calculation for groups."""

from db import get_db


def calculate_balances(group_id: str) -> dict:
    """
    Calculate per-currency balances for a group.

    Returns:
        {
            'EUR': {
                'user_id_1': 1500,   # positive = owed money (creditor)
                'user_id_2': -1500,  # negative = owes money (debtor)
            },
            'GBP': {...}
        }
    """
    with get_db() as conn:
        # Get all expenses for this group
        expenses = conn.execute(
            "SELECT id, currency FROM expenses WHERE group_id = ?",
            (group_id,),
        ).fetchall()

        # Accumulate per-user, per-currency balances
        balances: dict[str, dict[str, int]] = {}

        for expense in expenses:
            expense_id = expense["id"]
            currency = expense["currency"]

            if currency not in balances:
                balances[currency] = {}

            # Get payers (what they paid)
            payers = conn.execute(
                "SELECT user_id, amount_cents FROM expense_payers WHERE expense_id = ?",
                (expense_id,),
            ).fetchall()

            # Get splits (what each person owes)
            splits = conn.execute(
                "SELECT user_id, owed_amount_cents FROM expense_splits WHERE expense_id = ?",
                (expense_id,),
            ).fetchall()

            # For each payer: they paid X
            for payer in payers:
                user_id = payer["user_id"]
                amount = payer["amount_cents"]
                balances[currency][user_id] = (
                    balances[currency].get(user_id, 0) + amount
                )

            # For each split participant: they owe X
            for split in splits:
                user_id = split["user_id"]
                amount = split["owed_amount_cents"]
                balances[currency][user_id] = (
                    balances[currency].get(user_id, 0) - amount
                )

        # Get all settlements for this group
        settlements = conn.execute(
            "SELECT paid_by, paid_to, amount_cents, currency FROM settlements WHERE group_id = ?",
            (group_id,),
        ).fetchall()

        for settlement in settlements:
            currency = settlement["currency"]
            if currency not in balances:
                balances[currency] = {}

            paid_by = settlement["paid_by"]
            paid_to = settlement["paid_to"]
            amount = settlement["amount_cents"]

            # paid_by gave money to paid_to
            # So paid_by is now owed more (or owes less)
            # And paid_to owes more (or is owed less)
            balances[currency][paid_by] = balances[currency].get(paid_by, 0) + amount
            balances[currency][paid_to] = balances[currency].get(paid_to, 0) - amount

        # Remove zero balances
        for currency in list(balances.keys()):
            balances[currency] = {
                uid: bal for uid, bal in balances[currency].items() if bal != 0
            }
            if not balances[currency]:
                del balances[currency]

        return balances


def get_user_balance_in_group(group_id: str, user_id: str) -> dict:
    """
    Get a specific user's balance in a group.

    Returns:
        {
            'EUR': 1500,  # positive = owed money
            'GBP': -200,  # negative = owes money
        }
    """
    all_balances = calculate_balances(group_id)
    user_balances = {}
    for currency, balances in all_balances.items():
        if user_id in balances:
            user_balances[currency] = balances[user_id]
    return user_balances


def format_amount(cents: int, currency: str) -> str:
    """Format cents as currency string."""
    symbols = {"EUR": "€", "GBP": "£", "USD": "$"}
    symbol = symbols.get(currency, currency + " ")
    amount = abs(cents) / 100
    return f"{symbol}{amount:.2f}"


def simplify_debts(group_id: str) -> list[dict]:
    """
    Calculate simplified settlement suggestions.

    Returns list of:
        {'from_id': user_id, 'to_id': user_id, 'amount_cents': int, 'currency': 'EUR'}
    """
    from exchange import convert_to_eur

    balances = calculate_balances(group_id)

    # Convert all balances to EUR
    net_balances: dict[str, int] = {}
    for currency, user_balances in balances.items():
        for user_id, amount in user_balances.items():
            eur_amount = convert_to_eur(amount, currency)
            net_balances[user_id] = net_balances.get(user_id, 0) + eur_amount

    # Remove zero balances
    net_balances = {uid: bal for uid, bal in net_balances.items() if bal != 0}

    if not net_balances:
        return []

    # Separate creditors (positive) and debtors (negative)
    creditors = [(uid, bal) for uid, bal in net_balances.items() if bal > 0]
    debtors = [(uid, -bal) for uid, bal in net_balances.items() if bal < 0]

    # Sort by amount descending
    creditors.sort(key=lambda x: x[1], reverse=True)
    debtors.sort(key=lambda x: x[1], reverse=True)

    # Greedily match
    settlements = []
    i, j = 0, 0

    while i < len(creditors) and j < len(debtors):
        creditor_id, credit = creditors[i]
        debtor_id, debt = debtors[j]

        amount = min(credit, debt)
        if amount > 0:
            settlements.append(
                {
                    "from_id": debtor_id,
                    "to_id": creditor_id,
                    "amount_cents": amount,
                    "currency": "EUR",
                }
            )

        # Update remaining amounts
        creditors[i] = (creditor_id, credit - amount)
        debtors[j] = (debtor_id, debt - amount)

        if creditors[i][1] == 0:
            i += 1
        if debtors[j][1] == 0:
            j += 1

    return settlements
