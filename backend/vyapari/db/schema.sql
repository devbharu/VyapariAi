-- Business tables. Derived columns (stock_qty, credit_balance, sales.total)
-- are maintained by triggers so the LLM only ever writes plain facts.

CREATE TABLE IF NOT EXISTS products (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL UNIQUE COLLATE NOCASE,
    aliases       TEXT NOT NULL DEFAULT '',
    unit          TEXT NOT NULL DEFAULT 'pcs',
    stock_qty     REAL NOT NULL DEFAULT 0,
    cost_price    REAL,
    sell_price    REAL,
    reorder_level REAL NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS customers (
    id             INTEGER PRIMARY KEY,
    name           TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone          TEXT,
    credit_balance REAL NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS sales (
    id           INTEGER PRIMARY KEY,
    customer_id  INTEGER REFERENCES customers(id),
    payment_mode TEXT NOT NULL DEFAULT 'cash' CHECK (payment_mode IN ('cash','upi','credit')),
    total        REAL NOT NULL DEFAULT 0,
    sold_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    CHECK (payment_mode <> 'credit' OR customer_id IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS sale_items (
    id         INTEGER PRIMARY KEY,
    sale_id    INTEGER NOT NULL REFERENCES sales(id),
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty        REAL NOT NULL CHECK (qty > 0),
    unit_price REAL NOT NULL CHECK (unit_price >= 0),
    line_total REAL GENERATED ALWAYS AS (qty * unit_price) STORED
);

CREATE TABLE IF NOT EXISTS expenses (
    id       INTEGER PRIMARY KEY,
    category TEXT NOT NULL,
    amount   REAL NOT NULL CHECK (amount > 0),
    note     TEXT,
    spent_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS stock_movements (
    id         INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id),
    delta      REAL NOT NULL CHECK (delta <> 0),
    reason     TEXT NOT NULL CHECK (reason IN ('sale','purchase','adjustment','wastage')),
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS credit_ledger (
    id          INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    amount      REAL NOT NULL CHECK (amount <> 0),
    kind        TEXT NOT NULL CHECK (kind IN ('sale','payment','adjustment')),
    note        TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- Trusted-only table: never exposed to the LLM.
CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY,
    session_id TEXT,
    mode       TEXT,
    language   TEXT,
    transcript TEXT,
    kind       TEXT,
    statements TEXT,
    status     TEXT,
    error      TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE INDEX IF NOT EXISTS idx_sales_sold_at ON sales(sold_at);
CREATE INDEX IF NOT EXISTS idx_sale_items_sale ON sale_items(sale_id);
CREATE INDEX IF NOT EXISTS idx_expenses_spent_at ON expenses(spent_at);
CREATE INDEX IF NOT EXISTS idx_ledger_customer ON credit_ledger(customer_id);
CREATE INDEX IF NOT EXISTS idx_stock_movements_product ON stock_movements(product_id);
CREATE INDEX IF NOT EXISTS idx_audit_log_created_at ON audit_log(created_at);

CREATE TRIGGER IF NOT EXISTS trg_sale_item_effects AFTER INSERT ON sale_items
BEGIN
    UPDATE sales SET total = total + NEW.qty * NEW.unit_price WHERE id = NEW.sale_id;
    INSERT INTO stock_movements(product_id, delta, reason) VALUES (NEW.product_id, -NEW.qty, 'sale');
    INSERT INTO credit_ledger(customer_id, amount, kind, note)
        SELECT customer_id, NEW.qty * NEW.unit_price, 'sale', 'sale #' || NEW.sale_id
        FROM sales WHERE id = NEW.sale_id AND payment_mode = 'credit';
END;

CREATE TRIGGER IF NOT EXISTS trg_stock_movement_apply AFTER INSERT ON stock_movements
BEGIN
    UPDATE products SET stock_qty = stock_qty + NEW.delta WHERE id = NEW.product_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_credit_ledger_apply AFTER INSERT ON credit_ledger
BEGIN
    UPDATE customers SET credit_balance = credit_balance + NEW.amount WHERE id = NEW.customer_id;
END;
