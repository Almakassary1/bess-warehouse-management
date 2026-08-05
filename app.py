import csv
import io
import os
import sqlite3
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, g, abort, Response
)
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "warehouse.db")

app = Flask(__name__)
app.secret_key = os.environ.get("WMS_SECRET_KEY", "dev-secret-key-change-in-production")


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    fresh = not os.path.exists(DB_PATH)
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            name TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('admin', 'management'))
        );

        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Umum',
            unit TEXT NOT NULL DEFAULT 'pcs',
            stock_qty INTEGER NOT NULL DEFAULT 0,
            min_stock INTEGER NOT NULL DEFAULT 10,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS movements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL REFERENCES items(id),
            type TEXT NOT NULL CHECK (type IN ('IN', 'OUT')),
            qty INTEGER NOT NULL,
            note TEXT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            created_at TEXT NOT NULL
        );
        """
    )
    db.commit()

    if fresh:
        seed_db(db)
    db.close()


def seed_db(db):
    now = datetime.now()

    users = [
        ("admin", "admin123", "Admin Gudang", "admin"),
        ("management", "management123", "Tim Management", "management"),
    ]
    for username, pw, name, role in users:
        db.execute(
            "INSERT INTO users (username, password_hash, name, role) VALUES (?, ?, ?, ?)",
            (username, generate_password_hash(pw), name, role),
        )

    items = [
        ("SKU-001", "Kardus Box Kecil (20x20x20)", "Packing", "pcs", 145, 30),
        ("SKU-002", "Kardus Box Besar (40x40x40)", "Packing", "pcs", 62, 20),
        ("SKU-003", "Lakban Bening 2 inch", "Packing", "roll", 18, 20),
        ("SKU-004", "Bubble Wrap", "Packing", "roll", 9, 10),
        ("SKU-005", "Plastik Wrap Pallet", "Packing", "roll", 40, 15),
        ("SKU-006", "Label Barcode Thermal", "Labeling", "roll", 75, 25),
        ("SKU-007", "Pallet Kayu Standar", "Handling", "unit", 24, 10),
        ("SKU-008", "Sarung Tangan Gudang", "Safety", "pasang", 6, 15),
        ("SKU-009", "Cutter Box", "Tools", "pcs", 33, 10),
        ("SKU-010", "Timbangan Digital 30kg", "Tools", "unit", 3, 2),
    ]
    item_ids = {}
    for sku, name, category, unit, qty, min_stock in items:
        cur = db.execute(
            "INSERT INTO items (sku, name, category, unit, stock_qty, min_stock, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (sku, name, category, unit, qty, min_stock, now.isoformat(timespec="seconds")),
        )
        item_ids[sku] = cur.lastrowid

    admin_id = db.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()[0]

    # Seed some movement history over the past 7 days so the dashboard chart has data
    sample_moves = [
        (6, "SKU-001", "IN", 50, "Restock supplier"),
        (6, "SKU-002", "IN", 20, "Restock supplier"),
        (5, "SKU-001", "OUT", 15, "Pengiriman order #1042"),
        (5, "SKU-006", "OUT", 10, "Pengiriman order #1042"),
        (4, "SKU-003", "OUT", 5, "Pemakaian internal"),
        (4, "SKU-007", "IN", 8, "Restock supplier"),
        (3, "SKU-002", "OUT", 6, "Pengiriman order #1050"),
        (3, "SKU-009", "IN", 12, "Restock supplier"),
        (2, "SKU-004", "OUT", 4, "Pemakaian internal"),
        (2, "SKU-005", "IN", 10, "Restock supplier"),
        (1, "SKU-001", "OUT", 20, "Pengiriman order #1061"),
        (1, "SKU-008", "OUT", 9, "Pemakaian internal"),
        (0, "SKU-002", "IN", 15, "Restock supplier"),
        (0, "SKU-006", "OUT", 8, "Pengiriman order #1065"),
    ]
    for days_ago, sku, mtype, qty, note in sample_moves:
        ts = (now - timedelta(days=days_ago)).isoformat(timespec="seconds")
        db.execute(
            "INSERT INTO movements (item_id, type, qty, note, user_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (item_ids[sku], mtype, qty, note, admin_id, ts),
        )

    db.commit()


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------
def current_user():
    if "user_id" not in session:
        return None
    db = get_db()
    return db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()


@app.context_processor
def inject_user():
    return {"current_user": current_user()}


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                return redirect(url_for("login", next=request.path))
            if user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


# ---------------------------------------------------------------------------
# Routes: auth
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    if current_user():
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Selamat datang, {user['name']}!", "success")
            return redirect(request.args.get("next") or url_for("dashboard"))
        flash("Username atau password salah.", "error")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("Berhasil logout.", "success")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Routes: dashboard
# ---------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()

    total_items = db.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    total_stock = db.execute("SELECT COALESCE(SUM(stock_qty), 0) FROM items").fetchone()[0]
    low_stock_items = db.execute(
        "SELECT * FROM items WHERE stock_qty <= min_stock ORDER BY stock_qty ASC"
    ).fetchall()

    today = datetime.now().date().isoformat()
    moves_today = db.execute(
        "SELECT COUNT(*) FROM movements WHERE date(created_at) = ?", (today,)
    ).fetchone()[0]

    recent_moves = db.execute(
        """
        SELECT m.*, i.name AS item_name, i.unit AS item_unit, u.name AS user_name
        FROM movements m
        JOIN items i ON i.id = m.item_id
        JOIN users u ON u.id = m.user_id
        ORDER BY m.created_at DESC, m.id DESC
        LIMIT 8
        """
    ).fetchall()

    # last 7 days chart data
    chart_labels = []
    chart_in = []
    chart_out = []
    for i in range(6, -1, -1):
        day = (datetime.now() - timedelta(days=i)).date()
        chart_labels.append(day.strftime("%d/%m"))
        day_iso = day.isoformat()
        in_sum = db.execute(
            "SELECT COALESCE(SUM(qty),0) FROM movements WHERE type='IN' AND date(created_at)=?",
            (day_iso,),
        ).fetchone()[0]
        out_sum = db.execute(
            "SELECT COALESCE(SUM(qty),0) FROM movements WHERE type='OUT' AND date(created_at)=?",
            (day_iso,),
        ).fetchone()[0]
        chart_in.append(in_sum)
        chart_out.append(out_sum)

    # stock distribution by category (for donut chart)
    category_rows = db.execute(
        "SELECT category, COALESCE(SUM(stock_qty),0) AS total FROM items GROUP BY category ORDER BY total DESC"
    ).fetchall()
    category_labels = [r["category"] for r in category_rows]
    category_values = [r["total"] for r in category_rows]

    # top 5 most-active items (by total qty moved, IN + OUT, all-time)
    top_items = db.execute(
        """
        SELECT i.name AS item_name, i.unit AS item_unit, COALESCE(SUM(m.qty),0) AS total_moved
        FROM items i
        JOIN movements m ON m.item_id = i.id
        GROUP BY i.id
        ORDER BY total_moved DESC
        LIMIT 5
        """
    ).fetchall()
    max_moved = max([r["total_moved"] for r in top_items], default=0)

    return render_template(
        "dashboard.html",
        total_items=total_items,
        total_stock=total_stock,
        low_stock_items=low_stock_items,
        moves_today=moves_today,
        recent_moves=recent_moves,
        chart_labels=chart_labels,
        chart_in=chart_in,
        chart_out=chart_out,
        category_labels=category_labels,
        category_values=category_values,
        top_items=top_items,
        max_moved=max_moved,
    )


# ---------------------------------------------------------------------------
# Routes: items
# ---------------------------------------------------------------------------
@app.route("/items")
@login_required
def items():
    db = get_db()
    q = request.args.get("q", "").strip()
    if q:
        rows = db.execute(
            "SELECT * FROM items WHERE name LIKE ? OR sku LIKE ? ORDER BY name",
            (f"%{q}%", f"%{q}%"),
        ).fetchall()
    else:
        rows = db.execute("SELECT * FROM items ORDER BY name").fetchall()
    return render_template("items.html", items=rows, q=q)


@app.route("/items/add", methods=["POST"])
@role_required("admin")
def add_item():
    db = get_db()
    sku = request.form.get("sku", "").strip()
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "Umum").strip() or "Umum"
    unit = request.form.get("unit", "pcs").strip() or "pcs"
    min_stock = request.form.get("min_stock", "10").strip()

    if not sku or not name:
        flash("SKU dan Nama barang wajib diisi.", "error")
        return redirect(url_for("items"))

    try:
        min_stock_val = int(min_stock)
    except ValueError:
        min_stock_val = 10

    try:
        db.execute(
            "INSERT INTO items (sku, name, category, unit, stock_qty, min_stock, created_at) "
            "VALUES (?, ?, ?, ?, 0, ?, ?)",
            (sku, name, category, unit, min_stock_val, datetime.now().isoformat(timespec="seconds")),
        )
        db.commit()
        flash(f"Barang '{name}' berhasil ditambahkan.", "success")
    except sqlite3.IntegrityError:
        flash(f"SKU '{sku}' sudah terdaftar.", "error")

    return redirect(url_for("items"))


# ---------------------------------------------------------------------------
# Routes: stock in / out (admin only)
# ---------------------------------------------------------------------------
@app.route("/stock/in", methods=["GET", "POST"])
@role_required("admin")
def stock_in():
    db = get_db()
    all_items = db.execute("SELECT * FROM items ORDER BY name").fetchall()

    if request.method == "POST":
        item_id = request.form.get("item_id")
        qty = request.form.get("qty", "0")
        note = request.form.get("note", "").strip()
        user = current_user()

        try:
            qty_val = int(qty)
        except ValueError:
            qty_val = 0

        item = db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()

        if not item or qty_val <= 0:
            flash("Pilih barang dan masukkan jumlah yang valid.", "error")
        else:
            db.execute(
                "UPDATE items SET stock_qty = stock_qty + ? WHERE id = ?", (qty_val, item_id)
            )
            db.execute(
                "INSERT INTO movements (item_id, type, qty, note, user_id, created_at) "
                "VALUES (?, 'IN', ?, ?, ?, ?)",
                (item_id, qty_val, note, user["id"], datetime.now().isoformat(timespec="seconds")),
            )
            db.commit()
            flash(f"Stok masuk: {qty_val} {item['unit']} {item['name']} berhasil dicatat.", "success")
            return redirect(url_for("stock_in"))

    return render_template("stock_form.html", mode="in", all_items=all_items)


@app.route("/stock/out", methods=["GET", "POST"])
@role_required("admin")
def stock_out():
    db = get_db()
    all_items = db.execute("SELECT * FROM items ORDER BY name").fetchall()

    if request.method == "POST":
        item_id = request.form.get("item_id")
        qty = request.form.get("qty", "0")
        note = request.form.get("note", "").strip()
        user = current_user()

        try:
            qty_val = int(qty)
        except ValueError:
            qty_val = 0

        item = db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()

        if not item or qty_val <= 0:
            flash("Pilih barang dan masukkan jumlah yang valid.", "error")
        elif qty_val > item["stock_qty"]:
            flash(f"Stok tidak cukup. Stok tersedia: {item['stock_qty']} {item['unit']}.", "error")
        else:
            db.execute(
                "UPDATE items SET stock_qty = stock_qty - ? WHERE id = ?", (qty_val, item_id)
            )
            db.execute(
                "INSERT INTO movements (item_id, type, qty, note, user_id, created_at) "
                "VALUES (?, 'OUT', ?, ?, ?, ?)",
                (item_id, qty_val, note, user["id"], datetime.now().isoformat(timespec="seconds")),
            )
            db.commit()
            flash(f"Stok keluar: {qty_val} {item['unit']} {item['name']} berhasil dicatat.", "success")
            return redirect(url_for("stock_out"))

    return render_template("stock_form.html", mode="out", all_items=all_items)


# ---------------------------------------------------------------------------
# Routes: history / koreksi (admin only) - edit & delete a movement entry
# ---------------------------------------------------------------------------
@app.route("/history")
@role_required("admin")
def history():
    db = get_db()

    item_id = request.args.get("item_id", "")
    mtype = request.args.get("type", "")
    date_from = request.args.get("date_from", "")
    date_to = request.args.get("date_to", "")

    query = """
        SELECT m.*, i.name AS item_name, i.sku AS item_sku, i.unit AS item_unit, u.name AS user_name
        FROM movements m
        JOIN items i ON i.id = m.item_id
        JOIN users u ON u.id = m.user_id
        WHERE 1=1
    """
    params = []

    if item_id:
        query += " AND m.item_id = ?"
        params.append(item_id)
    if mtype in ("IN", "OUT"):
        query += " AND m.type = ?"
        params.append(mtype)
    if date_from:
        query += " AND date(m.created_at) >= ?"
        params.append(date_from)
    if date_to:
        query += " AND date(m.created_at) <= ?"
        params.append(date_to)

    query += " ORDER BY m.created_at DESC, m.id DESC LIMIT 300"

    logs = db.execute(query, params).fetchall()
    all_items = db.execute("SELECT * FROM items ORDER BY name").fetchall()

    return render_template(
        "history.html",
        logs=logs,
        all_items=all_items,
        item_id=item_id,
        mtype=mtype,
        date_from=date_from,
        date_to=date_to,
    )


@app.route("/movements/<int:mid>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit_movement(mid):
    db = get_db()
    movement = db.execute("SELECT * FROM movements WHERE id = ?", (mid,)).fetchone()
    if movement is None:
        abort(404)
    all_items = db.execute("SELECT * FROM items ORDER BY name").fetchall()

    if request.method == "POST":
        new_item_id = request.form.get("item_id")
        new_type = request.form.get("type")
        new_qty = request.form.get("qty", "0")
        new_note = request.form.get("note", "").strip()

        try:
            new_qty_val = int(new_qty)
        except ValueError:
            new_qty_val = 0

        target_item = db.execute("SELECT * FROM items WHERE id = ?", (new_item_id,)).fetchone()

        if not target_item or new_type not in ("IN", "OUT") or new_qty_val <= 0:
            flash("Data koreksi tidak valid.", "error")
            return redirect(url_for("edit_movement", mid=mid))

        # Step 1: reverse the original effect on the original item
        old_item = db.execute("SELECT * FROM items WHERE id = ?", (movement["item_id"],)).fetchone()
        reverted_stock = old_item["stock_qty"] - movement["qty"] if movement["type"] == "IN" \
            else old_item["stock_qty"] + movement["qty"]
        db.execute("UPDATE items SET stock_qty = ? WHERE id = ?", (reverted_stock, old_item["id"]))

        # Step 2: apply the new effect on the (possibly different) target item
        current_target_stock = db.execute(
            "SELECT stock_qty FROM items WHERE id = ?", (new_item_id,)
        ).fetchone()[0]
        final_stock = current_target_stock + new_qty_val if new_type == "IN" \
            else current_target_stock - new_qty_val

        if final_stock < 0:
            db.rollback()
            flash(f"Perubahan dibatalkan: stok akan menjadi minus ({final_stock}).", "error")
            return redirect(url_for("edit_movement", mid=mid))

        db.execute("UPDATE items SET stock_qty = ? WHERE id = ?", (final_stock, new_item_id))
        db.execute(
            "UPDATE movements SET item_id = ?, type = ?, qty = ?, note = ? WHERE id = ?",
            (new_item_id, new_type, new_qty_val, new_note, mid),
        )
        db.commit()
        flash("Data pergerakan berhasil dikoreksi.", "success")
        return redirect(url_for("history"))

    return render_template("edit_movement.html", movement=movement, all_items=all_items)


@app.route("/movements/<int:mid>/delete", methods=["POST"])
@role_required("admin")
def delete_movement(mid):
    db = get_db()
    movement = db.execute("SELECT * FROM movements WHERE id = ?", (mid,)).fetchone()
    if movement is None:
        abort(404)
    item = db.execute("SELECT * FROM items WHERE id = ?", (movement["item_id"],)).fetchone()

    reverted_stock = item["stock_qty"] - movement["qty"] if movement["type"] == "IN" \
        else item["stock_qty"] + movement["qty"]

    if reverted_stock < 0:
        flash("Tidak bisa dihapus: akan membuat stok minus.", "error")
        return redirect(url_for("history"))

    db.execute("UPDATE items SET stock_qty = ? WHERE id = ?", (reverted_stock, item["id"]))
    db.execute("DELETE FROM movements WHERE id = ?", (mid,))
    db.commit()
    flash(f"Log '{item['name']}' dihapus dan stok telah dikembalikan.", "success")
    return redirect(url_for("history"))


# ---------------------------------------------------------------------------
# Routes: tracking log (management only, read-only)
# ---------------------------------------------------------------------------
@app.route("/tracking")
@role_required("management")
def tracking():
    db = get_db()

    item_id = request.args.get("item_id", "")
    mtype = request.args.get("type", "")
    date_from = request.args.get("date_from", "")
    date_to = request.args.get("date_to", "")

    query = """
        SELECT m.*, i.name AS item_name, i.sku AS item_sku, i.unit AS item_unit, u.name AS user_name
        FROM movements m
        JOIN items i ON i.id = m.item_id
        JOIN users u ON u.id = m.user_id
        WHERE 1=1
    """
    params = []

    if item_id:
        query += " AND m.item_id = ?"
        params.append(item_id)
    if mtype in ("IN", "OUT"):
        query += " AND m.type = ?"
        params.append(mtype)
    if date_from:
        query += " AND date(m.created_at) >= ?"
        params.append(date_from)
    if date_to:
        query += " AND date(m.created_at) <= ?"
        params.append(date_to)

    query += " ORDER BY m.created_at DESC, m.id DESC LIMIT 300"

    logs = db.execute(query, params).fetchall()
    all_items = db.execute("SELECT * FROM items ORDER BY name").fetchall()

    return render_template(
        "tracking.html",
        logs=logs,
        all_items=all_items,
        item_id=item_id,
        mtype=mtype,
        date_from=date_from,
        date_to=date_to,
    )


# ---------------------------------------------------------------------------
# CSV export (available to both roles for the log view they're allowed to see)
# ---------------------------------------------------------------------------
def _filtered_movements(item_id, mtype, date_from, date_to):
    db = get_db()
    query = """
        SELECT m.*, i.name AS item_name, i.sku AS item_sku, i.unit AS item_unit, u.name AS user_name
        FROM movements m
        JOIN items i ON i.id = m.item_id
        JOIN users u ON u.id = m.user_id
        WHERE 1=1
    """
    params = []
    if item_id:
        query += " AND m.item_id = ?"
        params.append(item_id)
    if mtype in ("IN", "OUT"):
        query += " AND m.type = ?"
        params.append(mtype)
    if date_from:
        query += " AND date(m.created_at) >= ?"
        params.append(date_from)
    if date_to:
        query += " AND date(m.created_at) <= ?"
        params.append(date_to)
    query += " ORDER BY m.created_at DESC, m.id DESC LIMIT 5000"
    return db.execute(query, params).fetchall()


def _csv_response(rows, filename):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Waktu", "SKU", "Nama Barang", "Tipe", "Jumlah", "Satuan", "Dicatat Oleh", "Catatan"])
    for m in rows:
        writer.writerow([
            m["created_at"],
            m["item_sku"],
            m["item_name"],
            "Masuk" if m["type"] == "IN" else "Keluar",
            m["qty"],
            m["item_unit"],
            m["user_name"],
            m["note"] or "",
        ])
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/tracking/export")
@role_required("management")
def tracking_export():
    rows = _filtered_movements(
        request.args.get("item_id", ""),
        request.args.get("type", ""),
        request.args.get("date_from", ""),
        request.args.get("date_to", ""),
    )
    fname = f"tracking-log-{datetime.now().strftime('%Y%m%d-%H%M')}.csv"
    return _csv_response(rows, fname)


@app.route("/history/export")
@role_required("admin")
def history_export():
    rows = _filtered_movements(
        request.args.get("item_id", ""),
        request.args.get("type", ""),
        request.args.get("date_from", ""),
        request.args.get("date_to", ""),
    )
    fname = f"riwayat-barang-{datetime.now().strftime('%Y%m%d-%H%M')}.csv"
    return _csv_response(rows, fname)


# ---------------------------------------------------------------------------
@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", code=403, message="Anda tidak punya akses ke halaman ini."), 403


@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="Halaman tidak ditemukan."), 404


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    debug_mode = os.environ.get("FLASK_DEBUG", "1") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug_mode)
else:
    init_db()