from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parent / "pharmacy.db"


class ConflictError(Exception):
    """Raised when deleting a record that has linked sales history without force=True."""


@contextmanager
def db_session():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                brand_name TEXT NOT NULL UNIQUE,
                composition TEXT DEFAULT '',
                units_per_pack INTEGER NOT NULL DEFAULT 10,
                rack_code TEXT DEFAULT '',
                reorder_level INTEGER NOT NULL DEFAULT 20
            );

            CREATE TABLE IF NOT EXISTS stock_batches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                batch_no TEXT NOT NULL,
                expiry_date TEXT NOT NULL, -- YYYY-MM-DD
                mrp REAL NOT NULL CHECK(mrp >= 0),
                ptr REAL NOT NULL CHECK(ptr >= 0),
                qty_remaining INTEGER NOT NULL CHECK(qty_remaining >= 0),
                FOREIGN KEY (product_id) REFERENCES products(id),
                UNIQUE(product_id, batch_no)
            );

            CREATE INDEX IF NOT EXISTS idx_batches_fefo
                ON stock_batches(product_id, expiry_date);

            CREATE TABLE IF NOT EXISTS daily_sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_date TEXT NOT NULL, -- YYYY-MM-DD
                product_id INTEGER NOT NULL,
                batch_id INTEGER NOT NULL,
                qty_sold INTEGER NOT NULL CHECK(qty_sold > 0),
                unit_price REAL NOT NULL,
                unit_ptr REAL NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (product_id) REFERENCES products(id),
                FOREIGN KEY (batch_id) REFERENCES stock_batches(id)
            );

            CREATE INDEX IF NOT EXISTS idx_sales_date
                ON daily_sales(sale_date);
        """)


def add_stock(
    brand_name: str,
    batch_no: str,
    expiry_date: str,
    qty: int,
    mrp: float,
    ptr: float,
    composition: str = "",
    rack_code: str = "",
    units_per_pack: int = 10,
    reorder_level: int = 20,
) -> dict:
    brand_clean = brand_name.strip()
    batch_clean = batch_no.strip().upper()
    if not brand_clean or not batch_clean:
        raise ValueError("Brand name and batch number are required.")

    with db_session() as conn:
        existing = conn.execute(
            "SELECT id FROM products WHERE LOWER(brand_name) = LOWER(?)",
            (brand_clean,),
        ).fetchone()

        if existing:
            product_id = existing["id"]
            conn.execute(
                """
                UPDATE products
                SET composition = CASE WHEN ? != '' THEN ? ELSE composition END,
                    rack_code = CASE WHEN ? != '' THEN ? ELSE rack_code END,
                    reorder_level = ?
                WHERE id = ?
                """,
                (
                    composition.strip(),
                    composition.strip(),
                    rack_code.strip(),
                    rack_code.strip(),
                    reorder_level,
                    product_id,
                ),
            )
        else:
            cur = conn.execute(
                """
                INSERT INTO products (brand_name, composition, units_per_pack, rack_code, reorder_level)
                VALUES (?, ?, ?, ?, ?)
                """,
                (brand_clean, composition.strip(), units_per_pack, rack_code.strip(), reorder_level),
            )
            product_id = cur.lastrowid

        existing_batch = conn.execute(
            "SELECT id FROM stock_batches WHERE product_id = ? AND batch_no = ?",
            (product_id, batch_clean),
        ).fetchone()

        if existing_batch:
            conn.execute(
                """
                UPDATE stock_batches
                SET qty_remaining = qty_remaining + ?,
                    expiry_date = ?,
                    mrp = ?,
                    ptr = ?
                WHERE id = ?
                """,
                (qty, expiry_date, mrp, ptr, existing_batch["id"]),
            )
            batch_id = existing_batch["id"]
        else:
            cur = conn.execute(
                """
                INSERT INTO stock_batches (product_id, batch_no, expiry_date, mrp, ptr, qty_remaining)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (product_id, batch_clean, expiry_date, mrp, ptr, qty),
            )
            batch_id = cur.lastrowid

    return {
        "product_id": product_id,
        "batch_id": batch_id,
        "brand_name": brand_clean,
        "batch_no": batch_clean,
    }


def update_product(
    product_id: int,
    brand_name: str,
    composition: str,
    rack_code: str,
    reorder_level: int,
) -> dict:
    brand_clean = brand_name.strip()
    if not brand_clean:
        raise ValueError("Brand name cannot be empty.")

    with db_session() as conn:
        existing = conn.execute(
            "SELECT id FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        if not existing:
            raise ValueError("Medicine not found.")

        duplicate = conn.execute(
            "SELECT id FROM products WHERE LOWER(brand_name) = LOWER(?) AND id != ?",
            (brand_clean, product_id),
        ).fetchone()
        if duplicate:
            raise ValueError(f"Another medicine named '{brand_clean}' already exists.")

        conn.execute(
            """
            UPDATE products
            SET brand_name = ?, composition = ?, rack_code = ?, reorder_level = ?
            WHERE id = ?
            """,
            (brand_clean, composition.strip(), rack_code.strip(), reorder_level, product_id),
        )

    return {"product_id": product_id, "brand_name": brand_clean}


def delete_product(product_id: int, force: bool = False) -> dict:
    with db_session() as conn:
        prod = conn.execute(
            "SELECT id, brand_name FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        if not prod:
            raise ValueError("Medicine not found.")

        sales_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM daily_sales WHERE product_id = ?", (product_id,)
        ).fetchone()["cnt"]

        if sales_count > 0 and not force:
            raise ConflictError(
                f"'{prod['brand_name']}' has {sales_count} recorded sale(s). Confirm force delete to remove the medicine, its batches, and those sales."
            )

        conn.execute("DELETE FROM daily_sales WHERE product_id = ?", (product_id,))
        conn.execute("DELETE FROM stock_batches WHERE product_id = ?", (product_id,))
        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))

    return {"deleted_product_id": product_id, "brand_name": prod["brand_name"]}


def update_batch(
    batch_id: int,
    batch_no: str,
    expiry_date: str,
    qty_remaining: int,
    mrp: float,
    ptr: float,
) -> dict:
    batch_clean = batch_no.strip().upper()
    if not batch_clean:
        raise ValueError("Batch number cannot be empty.")

    with db_session() as conn:
        row = conn.execute(
            "SELECT id, product_id FROM stock_batches WHERE id = ?", (batch_id,)
        ).fetchone()
        if not row:
            raise ValueError("Stock batch not found.")

        duplicate = conn.execute(
            "SELECT id FROM stock_batches WHERE product_id = ? AND batch_no = ? AND id != ?",
            (row["product_id"], batch_clean, batch_id),
        ).fetchone()
        if duplicate:
            raise ValueError(f"Batch '{batch_clean}' already exists for this medicine.")

        conn.execute(
            """
            UPDATE stock_batches
            SET batch_no = ?, expiry_date = ?, qty_remaining = ?, mrp = ?, ptr = ?
            WHERE id = ?
            """,
            (batch_clean, expiry_date, qty_remaining, mrp, ptr, batch_id),
        )

    return {"batch_id": batch_id, "batch_no": batch_clean}


def delete_batch(batch_id: int, force: bool = False) -> dict:
    with db_session() as conn:
        batch = conn.execute(
            "SELECT id, batch_no FROM stock_batches WHERE id = ?", (batch_id,)
        ).fetchone()
        if not batch:
            raise ValueError("Stock batch not found.")

        sales_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM daily_sales WHERE batch_id = ?", (batch_id,)
        ).fetchone()["cnt"]

        if sales_count > 0 and not force:
            raise ConflictError(
                f"Batch '{batch['batch_no']}' has {sales_count} recorded sale(s). Confirm force delete to remove this batch and its linked sales."
            )

        conn.execute("DELETE FROM daily_sales WHERE batch_id = ?", (batch_id,))
        conn.execute("DELETE FROM stock_batches WHERE id = ?", (batch_id,))

    return {"deleted_batch_id": batch_id, "batch_no": batch["batch_no"]}


def record_sale_fefo(product_id: int, qty_to_sell: int, sale_date: str | None = None) -> dict:
    today = date.today().isoformat()
    effective_date = sale_date or today

    with db_session() as conn:
        product = conn.execute(
            "SELECT id, brand_name FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        if not product:
            raise ValueError("Selected medicine was not found.")

        batches = conn.execute(
            """
            SELECT id, batch_no, expiry_date, mrp, ptr, qty_remaining
            FROM stock_batches
            WHERE product_id = ?
              AND qty_remaining > 0
              AND expiry_date >= ?
            ORDER BY expiry_date ASC, id ASC
            """,
            (product_id, today),
        ).fetchall()

        total_available = sum(b["qty_remaining"] for b in batches)
        if total_available < qty_to_sell:
            raise ValueError(
                f"Only {total_available} non-expired units available for {product['brand_name']}."
            )

        remaining = qty_to_sell
        allocations = []
        total_revenue = 0.0
        total_cost = 0.0

        for batch in batches:
            if remaining == 0:
                break
            take = min(batch["qty_remaining"], remaining)
            conn.execute(
                "UPDATE stock_batches SET qty_remaining = qty_remaining - ? WHERE id = ?",
                (take, batch["id"]),
            )
            conn.execute(
                """
                INSERT INTO daily_sales (sale_date, product_id, batch_id, qty_sold, unit_price, unit_ptr)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (effective_date, product_id, batch["id"], take, batch["mrp"], batch["ptr"]),
            )
            total_revenue += take * batch["mrp"]
            total_cost += take * batch["ptr"]
            allocations.append({
                "batch_no": batch["batch_no"],
                "expiry_date": batch["expiry_date"],
                "qty_deducted": take,
            })
            remaining -= take

    return {
        "brand_name": product["brand_name"],
        "qty_sold": qty_to_sell,
        "revenue": round(total_revenue, 2),
        "gross_profit": round(total_revenue - total_cost, 2),
        "allocations": allocations,
    }


def undo_sale(sale_id: int) -> dict:
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, batch_id, qty_sold FROM daily_sales WHERE id = ?", (sale_id,)
        ).fetchone()
        if not row:
            raise ValueError("Sale entry not found.")

        conn.execute(
            "UPDATE stock_batches SET qty_remaining = qty_remaining + ? WHERE id = ?",
            (row["qty_sold"], row["batch_id"]),
        )
        conn.execute("DELETE FROM daily_sales WHERE id = ?", (sale_id,))

    return {"undone_sale_id": sale_id, "restored_qty": row["qty_sold"]}


def get_dashboard_data(target_date: str | None = None) -> dict:
    today_dt = date.today()
    today_str = today_dt.isoformat()
    report_date = target_date or today_str
    cutoff_90 = (today_dt + timedelta(days=90)).isoformat()

    with db_session() as conn:
        sales_rows = conn.execute(
            """
            SELECT s.id, s.sale_date, s.qty_sold, s.unit_price, s.unit_ptr, s.created_at,
                   p.brand_name, b.batch_no
            FROM daily_sales s
            JOIN products p ON p.id = s.product_id
            JOIN stock_batches b ON b.id = s.batch_id
            WHERE s.sale_date = ?
            ORDER BY s.id DESC
            """,
            (report_date,),
        ).fetchall()

        today_sales = []
        total_units = 0
        total_revenue = 0.0
        total_cost = 0.0
        for r in sales_rows:
            rev = round(r["qty_sold"] * r["unit_price"], 2)
            cost = round(r["qty_sold"] * r["unit_ptr"], 2)
            total_units += r["qty_sold"]
            total_revenue += rev
            total_cost += cost
            today_sales.append({
                "id": r["id"],
                "brand_name": r["brand_name"],
                "batch_no": r["batch_no"],
                "qty_sold": r["qty_sold"],
                "unit_price": r["unit_price"],
                "revenue": rev,
                "profit": round(rev - cost, 2),
                "time": r["created_at"][11:16] if len(r["created_at"]) >= 16 else "",
            })

        prod_rows = conn.execute(
            "SELECT id, brand_name, composition, units_per_pack, rack_code, reorder_level FROM products ORDER BY brand_name ASC"
        ).fetchall()

        # Include 0-qty batches so users can still edit, refill, or delete them
        batch_rows = conn.execute(
            """
            SELECT id, product_id, batch_no, expiry_date, mrp, ptr, qty_remaining
            FROM stock_batches
            ORDER BY expiry_date ASC, id ASC
            """
        ).fetchall()

        batches_by_product: dict[int, list[dict]] = {}
        for b in batch_rows:
            batches_by_product.setdefault(b["product_id"], []).append(dict(b))

        products = []
        low_stock = []
        for p in prod_rows:
            p_batches = batches_by_product.get(p["id"], [])
            valid_batches = [
                b for b in p_batches if b["qty_remaining"] > 0 and b["expiry_date"] >= today_str
            ]
            valid_qty = sum(b["qty_remaining"] for b in valid_batches)
            earliest_exp = valid_batches[0]["expiry_date"] if valid_batches else None
            is_low = valid_qty <= p["reorder_level"]

            item = {
                "id": p["id"],
                "brand_name": p["brand_name"],
                "composition": p["composition"],
                "rack_code": p["rack_code"],
                "reorder_level": p["reorder_level"],
                "valid_stock": valid_qty,
                "earliest_expiry": earliest_exp,
                "is_low_stock": is_low,
                "batches": p_batches,
            }
            products.append(item)
            if is_low:
                low_stock.append(item)

        alert_rows = conn.execute(
            """
            SELECT b.id, b.batch_no, b.expiry_date, b.qty_remaining, b.mrp, b.ptr,
                   p.brand_name, p.rack_code
            FROM stock_batches b
            JOIN products p ON p.id = b.product_id
            WHERE b.qty_remaining > 0 AND b.expiry_date <= ?
            ORDER BY b.expiry_date ASC
            """,
            (cutoff_90,),
        ).fetchall()

        expiry_alerts = []
        total_risk_value = 0.0
        for a in alert_rows:
            exp_dt = date.fromisoformat(a["expiry_date"])
            days_left = (exp_dt - today_dt).days
            risk_value = round(a["qty_remaining"] * a["ptr"], 2)
            total_risk_value += risk_value

            if days_left < 0:
                level = "EXPIRED"
            elif days_left <= 30:
                level = "CRITICAL"
            elif days_left <= 60:
                level = "ACTION"
            else:
                level = "RETURN_WINDOW"

            expiry_alerts.append({
                "batch_id": a["id"],
                "brand_name": a["brand_name"],
                "rack_code": a["rack_code"],
                "batch_no": a["batch_no"],
                "expiry_date": a["expiry_date"],
                "days_left": days_left,
                "qty_remaining": a["qty_remaining"],
                "ptr": a["ptr"],
                "capital_at_risk": risk_value,
                "risk_level": level,
            })

    return {
        "report_date": report_date,
        "summary": {
            "total_units_sold": total_units,
            "total_revenue": round(total_revenue, 2),
            "gross_profit": round(total_revenue - total_cost, 2),
            "expiry_risk_value": round(total_risk_value, 2),
            "expiry_alert_count": len(expiry_alerts),
            "low_stock_count": len(low_stock),
        },
        "today_sales": today_sales,
        "products": products,
        "expiry_alerts": expiry_alerts,
        "low_stock": low_stock,
    }