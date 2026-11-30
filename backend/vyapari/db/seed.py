"""Demo data so a fresh install has something to talk about."""
from __future__ import annotations

from .database import Database

PRODUCTS = [
    # name, aliases, unit, cost, sell, reorder, opening stock
    ("Rice", "akki, chawal, ಅಕ್ಕಿ, चावल, arisi", "kg", 52, 60, 20, 100),
    ("Sugar", "sakkare, chini, ಸಕ್ಕರೆ, चीनी", "kg", 38, 44, 15, 60),
    ("Toor Dal", "togari bele, arhar dal, ತೊಗರಿ ಬೇಳೆ, तुअर दाल", "kg", 120, 140, 10, 40),
    ("Wheat Flour", "godhi hittu, atta, ಗೋಧಿ ಹಿಟ್ಟು, आटा", "kg", 34, 42, 15, 50),
    ("Sunflower Oil", "enne, tel, ಎಣ್ಣೆ, तेल", "litre", 118, 135, 8, 30),
    ("Tea Powder", "chai patti, chaha, ಟೀ ಪುಡಿ, चाय पत्ती", "kg", 360, 420, 3, 10),
    ("Salt", "uppu, namak, ಉಪ್ಪು, नमक", "kg", 14, 20, 10, 40),
    ("Biscuits", "biscuit, ಬಿಸ್ಕತ್ತು, बिस्कुट", "pack", 8, 10, 24, 120),
]
CUSTOMERS = [("Ramesh", "9800000001"), ("Lakshmi", "9800000002"), ("Manjunath", "9800000003")]


def seed(db: Database) -> dict:
    conn = db.connect_trusted()
    try:
        prod_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if prod_count:
            cust_count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
            return {"seeded": False, "products": prod_count, "customers": cust_count}
        for name, aliases, unit, cost, sell, reorder, stock in PRODUCTS:
            cur = conn.execute(
                "INSERT INTO products(name, aliases, unit, cost_price, sell_price, reorder_level) VALUES (?,?,?,?,?,?)",
                (name, aliases, unit, cost, sell, reorder),
            )
            conn.execute(
                "INSERT INTO stock_movements(product_id, delta, reason) VALUES (?,?, 'purchase')",
                (cur.lastrowid, stock),
            )
        conn.executemany("INSERT INTO customers(name, phone) VALUES (?,?)", CUSTOMERS)
        conn.commit()
        return {"seeded": True, "products": len(PRODUCTS), "customers": len(CUSTOMERS)}
    finally:
        conn.close()


def clear(db: Database) -> dict:
    """Remove all shop records from vyapari.db (leaving connected apps intact)."""
    conn = db.connect_trusted()
    try:
        for table in (
            "sale_items",
            "stock_movements",
            "credit_ledger",
            "sales",
            "expenses",
            "products",
            "customers",
            "audit_log",
        ):
            conn.execute(f"DELETE FROM {table}")
        conn.commit()
        return {"cleared": True}
    finally:
        conn.close()
