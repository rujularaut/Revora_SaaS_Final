"""Migration c4e8b1f6d3a7 on a database of its own that looks like one in use: customers with every
kind of subscription, invoice, payment, dispute and coupon. Nothing may change but what the
migration says it changes, and the downgrade has to take exactly that back."""
import asyncio
import json
import os
import subprocess
import sys
import uuid

import asyncpg
import pytest

from tests.conftest import BACKEND, SERVER, _admin_sql

BEFORE, AFTER = "a1c7e3f9b2d4", "c4e8b1f6d3a7"

USERS = {  # id: (status, plan, trial ends in days, renews in days)
    1: ("trial", "starter", 9, None), 2: ("trial", "starter", -9, None), 3: ("active", "growth", -30, 12),
    4: ("trial", "starter", -30, None), 5: ("trial", "starter", -30, None), 6: ("trial", "starter", -30, None),
    7: ("trial", "starter", -30, None), 8: ("trial", "starter", -30, None), 9: ("trial", "starter", -30, None),
    10: ("trial", "starter", -30, None), 11: ("trial", "starter", 5, None),
}
INVOICES = [  # id, user, plan, cycle, status, verified, start, end (days from now), dispute, refunded, coupon
    (1, 3, "growth", "monthly", "Paid", False, None, None, None, 0, None),  # marked as paid by an old version
    (2, 4, "starter", "monthly", "Paid", True, -10, 20, None, 0, None),
    (3, 4, "starter", "monthly", "Paid", True, 20, 50, None, 0, None),  # paid in advance
    (4, 5, "growth", "monthly", "Paid", True, -100, -70, "open", 0, None),  # an old dispute ...
    (5, 5, "growth", "monthly", "Paid", True, -5, 25, None, 0, "WELCOME50"),  # ... and an unrelated plan
    (6, 6, "scale", "annual", "Paid", True, -50, 315, "under_review", 0, "ANNUAL20"),  # the running plan is disputed
    (7, 7, "growth", "monthly", "Paid", True, -10, 20, "closed", 0, None),  # the smaller of two running plans
    (8, 7, "scale", "monthly", "Paid", True, -3, 27, None, 0, None),
    (9, 8, "growth", "monthly", "Paid", True, -4, 26, "lost", 0, None),
    (10, 8, "growth", "monthly", "refunded", True, -40, -10, None, 499900, None),
    (11, 9, "growth", "monthly", "Paid", True, -4, 26, "won", 100000, None),
    (12, 10, "growth", "monthly", "review", True, None, None, "open", 0, None),  # not accepted
    (13, 11, "growth", "monthly", "created", False, None, None, None, 0, None),
    (14, 11, "growth", "monthly", "failed", False, None, None, None, 0, "SAVE"),
    (15, 9, "growth", "monthly", "Paid", True, 26, 56, "open", 0, None),  # disputed before it begins
]
COUPONS = [  # code, percent, cycles, active
    ("ANNUAL20", 20, ["annual"], True), ("FOUNDER100", 100, None, False), ("SCALEFAST", 15, None, False),
    ("WELCOME50", 50, ["monthly"], True), ("YEARLY5", 5, ["annual"], True), ("YEAROFF", 5, ["annual"], False),
    ("BOTH", 5, ["monthly", "annual"], True), ("SAVE", 10, None, True),
]


def migrate(url, *args):
    result = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, capture_output=True, text=True,
                            env={**os.environ, "DATABASE_URL": url})
    assert result.returncode == 0, result.stderr[-3000:]
    return result.stderr


class Database:
    def __init__(self):
        self.name = f"tickreply_test_{uuid.uuid4().hex[:10]}"
        self.url = f"postgresql+asyncpg://{SERVER}/{self.name}"

    def __call__(self, *statements):
        async def run():
            connection = await asyncpg.connect(f"postgresql://{SERVER}/{self.name}")
            try:
                for statement in statements:
                    rows = await connection.fetch(statement)
                return [dict(r) for r in rows]
            finally:
                await connection.close()
        return asyncio.run(run())

    def rows(self):
        """Every row of every table."""
        tables = [r["t"] for r in self("SELECT table_name t FROM information_schema.tables WHERE table_schema = 'public' "
                                       "AND table_type = 'BASE TABLE' AND table_name <> 'alembic_version'")]
        return {t: sorted((json.loads(r["j"]) for r in self(f'SELECT to_jsonb(x)::text j FROM "{t}" x')), key=str) for t in tables}

    def schema(self):
        return (
            self("SELECT table_name, column_name, data_type, is_nullable, column_default, character_maximum_length FROM information_schema.columns "
                 "WHERE table_schema = 'public' ORDER BY 1, 2"),
            self("SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' ORDER BY 1"),
            self("SELECT conrelid::regclass::text t, conname, pg_get_constraintdef(oid) d FROM pg_constraint "
                 "WHERE connamespace = 'public'::regnamespace ORDER BY 1, 2"),
        )


def value(x):
    if x is None:
        return "NULL"
    return str(x) if isinstance(x, (int, bool)) else f"'{x}'"


def day(days):
    return "NULL" if days is None else f"now() + interval '{days} days'"


def seed(db):
    statements = [
        "INSERT INTO plans (id, name, slug, price_inr, price_usd, locations_limit, reviews_limit, features, is_active) VALUES "
        "('s', 'Starter', 'starter', 1999, 29, 1, 500, '[\"a\"]', true), ('g', 'Growth', 'growth', 4999, 69, 5, 2500, '[]', true), "
        "('p', 'Pro', 'scale', 9999, 139, 20, 10000, '[]', true)"]
    for id_, (status, plan, trial, renews) in USERS.items():
        statements.append(
            "INSERT INTO users (id, session_key, email, hashed_password, full_name, phone, role, is_active, is_verified, subscription_status, "
            "current_plan_slug, trial_ends_at, subscription_renews_at, created_at, updated_at) VALUES "
            f"({id_}, 'key-{id_}', 'u{id_}@example.com', 'x', 'User {id_}', '+9198765432{id_:02}', 'USER', true, true, '{status}', '{plan}', "
            f"{day(trial)}, {day(renews)}, now(), now())")
        statements.append(f"INSERT INTO businesses (id, user_id, category, name, created_at, updated_at) VALUES ({id_}, {id_}, 'Cafe', 'B{id_}', now(), now())")
        statements.append("INSERT INTO locations (id, business_id, name, address, city, country, rating, total_reviews, "
                          "negative_reviews, pending_replies, auto_reply_mode, status, created_at, updated_at) "
                          f"VALUES ({id_}, {id_}, 'L', 'x', 'Pune', 'India', 5, 1, 0, 0, 'Safe', 'x', now(), now())")
    for id_, user, plan, cycle, status, verified, start, end, dispute, refunded, coupon in INVOICES:
        price = {"starter": 199900, "growth": 499900, "scale": 999900}[plan] * (12 * 80 // 100 if cycle == "annual" else 1)
        discount = price // 2 if coupon == "WELCOME50" else 0
        paid = price - discount
        statements.append(
            "INSERT INTO billing_invoices (id, created_at, updated_at, invoice_number, user_id, business_id, plan_name, plan_slug, "
            "billing_cycle, currency, amount, amount_paise, coupon_applied, discount_amount, payment_method, status, razorpay_order_id, "
            "razorpay_payment_id, paid_at, verified_at, amount_paid_paise, amount_refunded_paise, dispute_id, dispute_status, period_start, "
            f"period_end) VALUES ({id_}, now(), now(), 'INV-{id_}', {user}, {user}, '{plan}', '{plan}', '{cycle}', 'INR', {paid / 100}, "
            # The oldest invoices have no amount in paise.
            f"{'NULL' if id_ == 1 else paid}, {value(coupon)}, {discount / 100}, 'Razorpay', '{status}', 'order_{id_}', "
            f"{value(f'pay_{id_}' if verified else None)}, {day(start)}, {'now()' if verified else 'NULL'}, {paid if verified else 'NULL'}, "
            f"{refunded}, {value(f'disp_{id_}' if dispute else None)}, {value(dispute)}, {day(start)}, {day(end)})")
        if verified:
            statements.append(f"INSERT INTO payment_events VALUES ('evt_{id_}', 'payment.captured', 'pay_{id_}', 'paid', now())")
    for code, percent, cycles, active in COUPONS:
        statements.append(
            "INSERT INTO coupons (id, code, discount_type, discount_percent, billing_cycles, first_purchase_only, is_active, discount_text, "
            f"valid_till, uses_count) VALUES ('{code}', '{code}', 'percent', {percent}, {value(json.dumps(cycles) if cycles else None)}, "
            f"false, {active}, 'note', '', 7)")
    # Business 4 added two reviews by hand and has three from Google, which the old version counted.
    # Of the reviews of business 5, two were deleted with a location: they stay counted.
    for id_, business, google in [(1, 4, None), (2, 4, None), (3, 4, "g3"), (4, 4, "g4"), (5, 4, "g5"), (6, 5, None)]:
        copies = "now(), now(), now()" if google else "NULL, NULL, NULL"
        statements.append(
            "INSERT INTO reviews (id, business_id, location_id, reviewer_name, rating, text, google_review_id, google_location_name, "
            "google_created_at, google_updated_at, google_synced_at, reply_status, "
            "user_action, ai_draft, sentiment, review_date, avatar_initials, created_at, updated_at) "
            f"VALUES ({id_}, {business}, {business}, 'Ann', 5, 'Good', {value(google)}, {value(google and 'locations/1')}, {copies}, 'x', '', '', '', '', 'A', now(), now())")
    statements.append("INSERT INTO monthly_usage SELECT b, date_trunc('month', now() AT TIME ZONE 'UTC')::date, n "
                      "FROM (VALUES (4, 5), (5, 3)) v (b, n)")
    db(*statements)


@pytest.fixture
def db():
    database = Database()
    asyncio.run(_admin_sql(f'CREATE DATABASE "{database.name}"'))
    try:
        migrate(database.url, "upgrade", BEFORE)
        yield database
    finally:
        asyncio.run(_admin_sql(f'DROP DATABASE "{database.name}" WITH (FORCE)'))


NEW_TABLES = {"upgrade_credits", "billing_disputes", "billing_history", "billing_migration_changes"}


def test_only_the_intended_rows_change_and_the_downgrade_takes_them_back(db):
    seed(db)
    old, schema = db.rows(), db.schema()
    log = migrate(db.url, "upgrade", AFTER)
    new = db.rows()

    month = str(db("SELECT month FROM monthly_usage LIMIT 1")[0]["month"])
    changes = {(c["kind"], c["record_id"], c["name"], c["before"], c["after"]) for c in new["billing_migration_changes"]}
    assert changes == {
        ("plan", "s", "starter", "sold", "renewals only"),
        ("coupon", "ANNUAL20", "ANNUAL20", "active", "off"), ("coupon", "YEARLY5", "YEARLY5", "active", "off"),
        ("usage", "4", month, "5", "2"),
        ("account", "6", "invoice 6", "running", "paused"),
    }
    assert "5 records change their state" in log and "account 6 (invoice 6): running -> paused" in log
    assert "@example.com" not in log

    # Compared value by value: every old column of every old row.
    assert set(new) - set(old) == NEW_TABLES and set(old) <= set(new)
    differences = set()
    for table, rows in old.items():
        assert len(rows) == len(new[table]), table
        key = next((k for k in ("id", "event_id", "identifier", "business_id") if rows and k in rows[0]), None)
        after = {r[key]: r for r in new[table]} if key else {}
        for row in rows:
            differences |= {(table, row[key], column) for column in row if row[column] != after[row[key]][column]}
    assert differences == {("plans", "s", "is_active"), ("coupons", "ANNUAL20", "is_active"), ("coupons", "YEARLY5", "is_active"),
                           ("monthly_usage", 4, "reviews")}

    # The new columns.
    invoices = {i["id"]: i for i in new["billing_invoices"]}
    assert all(i["base_paise"] == (i["amount_paise"] or 499900) + i["discount_amount"] * 100 for i in invoices.values())
    assert all((i["credit_paise"], i["extra_seconds"], i["ended_at"], i["location_ids"]) == (0, 0, None, None) for i in invoices.values())
    assert {id_ for id_, i in invoices.items() if i["disputed_since"]} == {4, 6, 7, 12, 15}
    assert {d["dispute_id"]: d["status"] for d in new["billing_disputes"]} == {
        f"disp_{i[0]}": i[8] for i in INVOICES if i[8]}
    assert all(u["billing_held_since"] is None for u in new["users"])

    migrate(db.url, "downgrade", BEFORE)
    restored = db.rows()
    # The paused plan of account 6 gets back the moments between the two migrations.
    paused = next(i for i in restored["billing_invoices"] if i["id"] == 6)
    original = next(i for i in old["billing_invoices"] if i["id"] == 6)
    assert paused["period_end"] > original["period_end"]
    paused["period_end"] = original["period_end"]
    for table in old:
        assert sorted(restored[table], key=str) == sorted(old[table], key=str), table
    assert db.schema() == schema

    # And once more, to the same result.
    migrate(db.url, "upgrade", AFTER)
    assert {(c["kind"], c["record_id"]) for c in db.rows()["billing_migration_changes"]} == {(c[0], c[1]) for c in changes}


def test_access_of_every_account_after_the_migration(db):
    seed(db)
    migrate(db.url, "upgrade", AFTER)
    code = """
import asyncio, json
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.core.subscription import get_entitlement
from app.models.user import User
async def main():
    async with AsyncSessionLocal() as db:
        found = {}
        for user in (await db.execute(select(User).order_by(User.id))).scalars().all():
            e = await get_entitlement(db, user)
            found[user.id] = [e.plan.slug, e.kind, e.has_access, e.on_hold]
        print(json.dumps(found))
asyncio.run(main())
"""
    result = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, env={**os.environ, "DATABASE_URL": db.url})
    assert result.returncode == 0, result.stderr[-2000:]
    assert {int(k): tuple(v) for k, v in json.loads(result.stdout.strip().splitlines()[-1]).items()} == {
        1: ("starter", "trial", True, False),
        2: ("starter", "trial", False, False),
        3: ("growth", "unverified", True, False),
        4: ("starter", "paid", True, False),
        5: ("growth", "paid", True, False),  # only an old payment is disputed
        6: ("scale", "paid", False, True),  # the only account that is paused
        7: ("scale", "paid", True, False),  # disputed is the smaller plan, which it does not run on
        8: ("starter", "trial", False, False),  # one payment lost, the other refunded: nothing is paid
        9: ("growth", "paid", True, False),  # disputed is a period that has not begun
        10: ("starter", "trial", False, False),
        11: ("starter", "trial", True, False),
    }


def test_downgrade_after_use_revives_no_plan_and_keeps_other_changes(db):
    seed(db)
    db("UPDATE plans SET is_active = false WHERE slug = 'starter'")  # Somebody had switched it off before
    migrate(db.url, "upgrade", AFTER)
    db(  # Used for a while: a cancelled plan, one that was used for an upgrade and one that was waiting
        "UPDATE billing_invoices SET ended_at = now(), end_reason = 'cancelled' WHERE id = 5",
        "UPDATE billing_invoices SET ended_at = now(), end_reason = 'upgraded' WHERE id IN (2, 3)",
        "UPDATE users SET billing_held_since = now() - interval '3 days' WHERE id = 6",
        "UPDATE monthly_usage SET reviews = reviews + 1 WHERE business_id = 4",
        "INSERT INTO billing_history (user_id, invoice_id, occurred_at, event, details) VALUES (5, 5, now(), 'ended', '{}')",
    )
    end = db("SELECT period_end e FROM billing_invoices WHERE id = 6")[0]["e"]
    migrate(db.url, "downgrade", BEFORE)
    assert db("SELECT id FROM billing_invoices WHERE id IN (2, 3, 5) AND period_end > now()") == []
    given_back = db("SELECT period_end e FROM billing_invoices WHERE id = 6")[0]["e"] - end
    assert 3 * 86400 <= given_back.total_seconds() < 3 * 86400 + 60
    assert db("SELECT is_active a FROM plans WHERE slug = 'starter'") == [{"a": False}]
    assert db("SELECT reviews n FROM monthly_usage WHERE business_id = 4") == [{"n": 6}]
    assert {r["code"] for r in db("SELECT code FROM coupons WHERE is_active")} == {c[0] for c in COUPONS if c[3]}
    assert (len(db("SELECT 1 FROM users")), len(db("SELECT 1 FROM billing_invoices"))) == (len(USERS), len(INVOICES))


def test_empty_database(db):
    schema = db.schema()
    assert "0 records change their state" in migrate(db.url, "upgrade", AFTER)
    migrate(db.url, "downgrade", BEFORE)
    assert db.schema() == schema
