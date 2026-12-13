# FinC Data Model

Table names are plural snake_case. `transaction` is a SQL reserved word, so the ledger table is
`ledger_transactions`. Money, quantity, and FX precision are defined in `SYSTEM_DESIGN.md`
section 3.2.

## Users and ledger core

```sql
users(
  id uuid pk, email text unique, password_hash text, display_name text,
  is_active bool default true, is_admin bool default false,
  created_at timestamptz, updated_at timestamptz
)

user_settings(
  user_id uuid pk -> users,
  locale text not null default 'en',          -- BCP 47, e.g. en, zh-Hans
  timezone text not null default 'UTC',       -- IANA, e.g. Asia/Shanghai
  display_currency char(3) null,              -- cross-ledger dashboard; null = ledger base
  theme_mode text not null default 'system',  -- light, dark, system
  date_format text null,                      -- client preference, not used by the API
  fiscal_year_start_month int not null default 1,
  dashboard_widgets jsonb not null default '[]',
  created_at timestamptz, updated_at timestamptz
)

refresh_sessions(
  id uuid pk, user_id uuid -> users, family_id uuid not null,
  token_hash text unique not null, expires_at timestamptz not null,
  revoked_at timestamptz null, created_at timestamptz, last_used_at timestamptz null,
  user_agent text null, ip inet null
)

ledgers(
  id uuid pk, owner_id uuid -> users, name text not null, base_currency char(3) not null,
  archived_at timestamptz null, created_at timestamptz, updated_at timestamptz
)

ledger_access(
  ledger_id uuid -> ledgers, user_id uuid -> users,
  role text check (owner, editor, viewer), created_at timestamptz,
  primary key (ledger_id, user_id)
)

accounts(
  id uuid pk, ledger_id uuid -> ledgers, parent_id uuid null -> accounts,
  name text not null, type text check (asset, liability, income, expense, equity),
  subtype text null,                          -- cash, bank, credit_card, receivable, payable,
                                              -- broker_cash, category, investment_clearing, ...
  currency char(3) null,                      -- required for asset/liability/equity; null for
                                              -- income/expense categories
  contact_id uuid null -> contacts,           -- for receivable/payable accounts
  icon text null, color text null, sort_order int not null default 0,
  archived_at timestamptz null, created_at timestamptz, updated_at timestamptz,
  unique (ledger_id, parent_id, name) nulls not distinct
)

ledger_transactions(
  id uuid pk,                                 -- client-generated UUID for idempotency
  ledger_id uuid -> ledgers,
  date date not null,                         -- local calendar date, not a timestamp
  description text not null, payee text null, note text null,
  kind text check (standard, transfer, split, investment, reversal, refund),
  recurring_rule_id uuid null -> recurring_rules, scheduled_date date null,
  voided_at timestamptz null, reversal_of_id uuid null -> ledger_transactions,
  refund_of_id uuid null -> ledger_transactions,  -- several partial refunds may share one original
  created_at timestamptz, updated_at timestamptz,
  unique (recurring_rule_id, scheduled_date)
  -- partial unique index: unique (reversal_of_id) where reversal_of_id is not null
)

postings(
  id uuid pk, transaction_id uuid -> ledger_transactions on delete restrict,
  account_id uuid -> accounts,
  amount numeric(20,6) not null,              -- signed, debit positive, in posting currency
  currency char(3) not null,
  base_amount numeric(20,6) not null,         -- signed, ledger base currency at transaction date
  fx_rate numeric(20,10) not null default 1,  -- base per posting currency
  created_at timestamptz
)

tags(id uuid pk, ledger_id uuid -> ledgers, name text not null, color text null,
     unique (ledger_id, lower(name)))

transaction_tags(transaction_id uuid -> ledger_transactions, tag_id uuid -> tags,
                 primary key (transaction_id, tag_id))

budgets(
  id uuid pk, ledger_id uuid -> ledgers, account_id uuid -> accounts,
  amount numeric(20,6) not null, currency char(3) not null,
  period text check (monthly, yearly), start_date date not null, end_date date null,
  created_at timestamptz, updated_at timestamptz,
  unique (ledger_id, account_id, period, start_date)
)

recurring_rules(
  id uuid pk, ledger_id uuid -> ledgers, name text not null,
  rrule text not null, dtstart date not null, timezone text not null,
  template jsonb not null, template_version int not null default 1,
  next_run_date date not null, end_date date null,
  catch_up bool not null default true, active bool not null default true,
  created_at timestamptz, updated_at timestamptz
)

fx_rates(
  id uuid pk, date date not null, base_currency char(3), quote_currency char(3),
  rate numeric(20,10) check (rate > 0), source text not null, is_manual bool default false,
  fetched_at timestamptz,
  unique (date, base_currency, quote_currency, source)
)
```

## Splits and contacts

```sql
contacts(
  id uuid pk, ledger_id uuid -> ledgers, name text not null,
  email text null, phone text null, archived_at timestamptz null,
  created_at timestamptz, updated_at timestamptz
)

split_groups(id uuid pk, ledger_id uuid -> ledgers, name text not null,
             created_at timestamptz, updated_at timestamptz)

split_group_members(group_id uuid -> split_groups, contact_id uuid -> contacts,
                    primary key (group_id, contact_id))

split_details(
  id uuid pk, transaction_id uuid -> ledger_transactions, contact_id uuid -> contacts,
  receivable_account_id uuid -> accounts,
  share_amount numeric(20,6) not null, share_currency char(3) not null,
  share_type text check (equal, custom, percentage), share_percentage numeric(7,4) null,
  created_at timestamptz,
  unique (transaction_id, contact_id)
)

split_settlements(
  id uuid pk, split_detail_id uuid -> split_details,
  transaction_id uuid -> ledger_transactions,
  amount numeric(20,6) not null, currency char(3) not null, created_at timestamptz,
  unique (split_detail_id, transaction_id)
)
```

## Portfolio

```sql
broker_accounts(
  id uuid pk, ledger_id uuid -> ledgers, name text not null, broker text null,
  currency char(3) not null, ledger_cash_account_id uuid -> accounts,
  created_at timestamptz, updated_at timestamptz
)

instruments(
  id uuid pk, symbol text not null, name text not null,
  asset_class text check (equity, etf, bond, crypto, cash, reit, commodity, other),
  currency char(3) not null, exchange text null, isin text null, figi text null,
  created_at timestamptz, updated_at timestamptz,
  unique (symbol, exchange)
  -- partial unique index: unique (isin) where isin is not null
)

instrument_aliases(
  id uuid pk, instrument_id uuid -> instruments, provider text not null, symbol text not null,
  unique (provider, symbol)
)

investment_transactions(
  id uuid pk, broker_account_id uuid -> broker_accounts, instrument_id uuid -> instruments,
  type text check (buy, sell, dividend, interest, fee, deposit, withdrawal,
                   transfer_in, transfer_out, split, adjustment),
  trade_date date not null, settle_date date null,
  quantity numeric(28,10) not null default 0,  -- + buy/transfer_in, - sell/transfer_out
  price numeric(20,10) not null default 0,
  gross_amount numeric(20,6) not null default 0, -- signed cash before fees/taxes
  fees numeric(20,6) not null default 0,         -- positive
  taxes numeric(20,6) not null default 0,        -- positive
  net_amount numeric(20,6) not null default 0,   -- gross_amount - fees - taxes
  currency char(3) not null, fx_rate numeric(20,10) not null default 1,
  base_net_amount numeric(20,6) not null default 0,
  ledger_transaction_id uuid null -> ledger_transactions,
  transfer_group_id uuid null, note text null,
  created_at timestamptz, updated_at timestamptz
  -- partial unique index: unique (ledger_transaction_id) where ledger_transaction_id is not null
)

prices(
  id uuid pk, instrument_id uuid -> instruments, date date not null,
  close numeric(20,10) check (close >= 0), currency char(3) not null,
  source text not null, is_manual bool default false, fetched_at timestamptz,
  unique (instrument_id, date, source)
)

performance_snapshots(
  id uuid pk, ledger_id uuid -> ledgers, broker_account_id uuid null -> broker_accounts,
  scope text check (broker, portfolio), date date not null,
  market_value numeric(20,6), cash_value numeric(20,6), cost_basis numeric(20,6),
  net_external_flow numeric(20,6), currency char(3), is_complete bool default true,
  created_at timestamptz
)
-- partial unique indexes:
-- unique (ledger_id, date) where scope = 'portfolio'
-- unique (ledger_id, broker_account_id, date) where scope = 'broker'

target_allocations(
  id uuid pk, ledger_id uuid -> ledgers, asset_class text not null,
  target_pct numeric(7,4) check (target_pct >= 0 and target_pct <= 100),
  created_at timestamptz, updated_at timestamptz,
  unique (ledger_id, asset_class)
)
```
