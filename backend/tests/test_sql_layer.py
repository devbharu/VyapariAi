import pytest

from vyapari.sql.executor import SqlExecutionError, SqlRejected, Statement

SALE = [
    Statement("INSERT INTO sales(customer_id, payment_mode) VALUES ((SELECT id FROM customers WHERE name=?), 'credit')", ("Ramesh",)),
    Statement(
        "INSERT INTO sale_items(sale_id, product_id, qty, unit_price) "
        "VALUES ((SELECT MAX(id) FROM sales), (SELECT id FROM products WHERE name=?), ?, ?)",
        ("Rice", 5, 60),
    ),
]


def test_sale_updates_stock_total_and_credit(executor):
    executor.run_write_plan(SALE)
    stock = executor.run_read(Statement("SELECT stock_qty FROM products WHERE name='Rice'")).rows[0][0]
    total = executor.run_read(Statement("SELECT total FROM sales")).rows[0][0]
    owed = executor.run_read(Statement("SELECT credit_balance FROM customers WHERE name='Ramesh'")).rows[0][0]
    assert (stock, total, owed) == (95, 300, 300)


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE products",
        "DELETE FROM products",
        "INSERT INTO products(name) VALUES ('x')",
        "UPDATE products SET sell_price = 1",
        "PRAGMA table_info(products)",
        "SELECT * FROM audit_log",
        "SELECT * FROM sqlite_master",
        "SELECT load_extension('x')",
        "ATTACH DATABASE 'x.db' AS x",
    ],
)
def test_reads_reject_everything_but_safe_selects(executor, sql):
    with pytest.raises((SqlRejected, SqlExecutionError)):
        executor.run_read(Statement(sql))


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM sales",
        "UPDATE products SET stock_qty = 9999",
        "UPDATE customers SET credit_balance = 0",
        "INSERT INTO audit_log(transcript) VALUES ('x')",
        "DROP TABLE sales",
        "PRAGMA foreign_keys = OFF",
        "CREATE TABLE evil(x)",
        "ATTACH DATABASE 'x.db' AS x",
    ],
)
def test_writes_reject_dangerous_statements(executor, sql):
    with pytest.raises((SqlRejected, SqlExecutionError)):
        executor.run_write_plan([Statement(sql)])


def test_allowed_update_works(executor):
    executor.run_write_plan([Statement("UPDATE products SET sell_price = ? WHERE name = ?", (62, "Rice"))])
    assert executor.run_read(Statement("SELECT sell_price FROM products WHERE name='Rice'")).rows[0][0] == 62


def test_unknown_product_rolls_back_whole_plan(executor):
    bad = [SALE[0], Statement(
        "INSERT INTO sale_items(sale_id, product_id, qty, unit_price) "
        "VALUES ((SELECT MAX(id) FROM sales), (SELECT id FROM products WHERE name=?), 1, 1)", ("Nope",))]
    with pytest.raises(SqlExecutionError):
        executor.run_write_plan(bad)
    assert executor.run_read(Statement("SELECT COUNT(*) FROM sales")).rows[0][0] == 0


def test_row_cap_and_param_types(executor):
    res = executor.run_read(Statement("SELECT name FROM products"))
    assert len(res.rows) == 5 and res.truncated
    with pytest.raises(SqlRejected):
        executor.run_read(Statement("SELECT ?", ([1],)))


def test_credit_sale_needs_customer(executor):
    with pytest.raises(SqlExecutionError):
        executor.run_write_plan([Statement("INSERT INTO sales(payment_mode) VALUES ('credit')")])
