# FinC Data Model

Table names are plural snake_case. Users own private asset, liability, equity, and portfolio
accounts. Books own transactions, income/expense categories, budgets, recurring rules, contacts,
and tags. Private accounts own their billing profile; credit card accounts own a card profile and
rebate rules. Money, quantity, and FX precision are defined in `SYSTEM_DESIGN.md` section 3.2.

Each diagram shows the complete column list, keys, and foreign-key relationships for its section.
Shared reference tables repeat where a foreign key needs them; self-referencing links are noted in
the diagram cards.

## Identity, books, and currencies

![FinC identity, books, and currencies data model](diagrams/data-model-identity-access.png)

## Accounts, transactions, and postings

![FinC accounts, transactions, and postings data model](diagrams/data-model-ledger-core.png)

## Budgets, recurrence, and FX

![FinC budgets, recurrence, and FX data model](diagrams/data-model-planning.png)

## Account billing, credit cards, and rebates

Statements and rebate estimates are derived from postings and these rules; no statement or rebate
snapshot table is stored.

![FinC account billing, credit cards, and rebates data model](diagrams/data-model-billing-cards.png)

## Splits and contacts

![FinC splits and contacts data model](diagrams/data-model-splits.png)

## Portfolio

### Trading and market data

![FinC portfolio trading and market data model](diagrams/data-model-portfolio-trading.png)

### Performance and rebalancing

![FinC portfolio performance and allocation data model](diagrams/data-model-performance.png)
