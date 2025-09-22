from flask import Flask, render_template, request, redirect, url_for, flash
import sqlite3
from datetime import datetime

APP_DB = "kedai_cici.db"

app = Flask(__name__)
app.secret_key = "ganti_dengan_rahasia_yang_lebih_bagus"

# ------------------ Database init ------------------
def init_db():
    conn = sqlite3.connect(APP_DB)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS transaksi (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            jenis TEXT NOT NULL,         -- 'pemasukan' or 'pengeluaran'
            nama TEXT NOT NULL,
            jumlah INTEGER NOT NULL,
            harga INTEGER NOT NULL,
            total INTEGER NOT NULL,
            tanggal TEXT NOT NULL        -- YYYY-MM-DD
        )
    """)
    conn.commit()
    conn.close()

def get_db_connection():
    conn = sqlite3.connect(APP_DB)
    conn.row_factory = sqlite3.Row
    return conn

# ------------------ Routes ------------------
@app.route("/")
def index():
    conn = get_db_connection()
    c = conn.cursor()
    # totals
    c.execute("SELECT SUM(total) FROM transaksi WHERE jenis='pemasukan'")
    total_pemasukan = c.fetchone()[0] or 0
    c.execute("SELECT SUM(total) FROM transaksi WHERE jenis='pengeluaran'")
    total_pengeluaran = c.fetchone()[0] or 0
    laba = total_pemasukan - total_pengeluaran

    # latest 10 transactions
    c.execute("SELECT * FROM transaksi ORDER BY tanggal DESC, id DESC LIMIT 10")
    recent = c.fetchall()
    conn.close()
    return render_template("index.html",
                           total_pemasukan=total_pemasukan,
                           total_pengeluaran=total_pengeluaran,
                           laba=laba,
                           recent=recent)

# Add transaction (both pemasukan & pengeluaran)
@app.route("/add", methods=["POST"])
def add():
    jenis = request.form.get("jenis")
    nama = request.form.get("nama").strip()
    try:
        jumlah = int(request.form.get("jumlah"))
        harga = int(request.form.get("harga"))
    except (ValueError, TypeError):
        flash("Jumlah dan harga harus berupa angka.", "danger")
        return redirect(url_for("index"))

    # If user provides a date, use it; otherwise use today
    tanggal_input = request.form.get("tanggal")
    if tanggal_input:
        # Accepts YYYY-MM-DD from date input; attempt to parse others robustly
        try:
            # try common input formats
            parsed = datetime.strptime(tanggal_input, "%Y-%m-%d")
        except ValueError:
            try:
                parsed = datetime.strptime(tanggal_input, "%d-%m-%Y")
            except ValueError:
                flash("Format tanggal tidak valid. Gunakan format tanggal pada form.", "warning")
                return redirect(url_for("index"))
    else:
        parsed = datetime.today()
    tanggal = parsed.strftime("%Y-%m-%d")

    total = jumlah * harga

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("INSERT INTO transaksi (jenis, nama, jumlah, harga, total, tanggal) VALUES (?, ?, ?, ?, ?, ?)",
              (jenis, nama, jumlah, harga, total, tanggal))
    conn.commit()
    conn.close()
    flash("Transaksi berhasil ditambahkan.", "success")
    return redirect(url_for("index"))

# History view with optional date filter
@app.route("/history", methods=["GET"])
def history():
    tanggal = request.args.get("tanggal")  # expects YYYY-MM-DD or dd-mm-YYYY
    conn = get_db_connection()
    c = conn.cursor()
    if tanggal:
        # normalize tanggal input
        try:
            parsed = datetime.strptime(tanggal, "%Y-%m-%d")
        except ValueError:
            try:
                parsed = datetime.strptime(tanggal, "%d-%m-%Y")
            except ValueError:
                flash("Format tanggal harus YYYY-MM-DD atau DD-MM-YYYY", "warning")
                return redirect(url_for("history"))
        tanggal_norm = parsed.strftime("%Y-%m-%d")
        c.execute("SELECT * FROM transaksi WHERE tanggal = ? ORDER BY tanggal DESC, id DESC", (tanggal_norm,))
    else:
        c.execute("SELECT * FROM transaksi ORDER BY tanggal DESC, id DESC")
    rows = c.fetchall()
    conn.close()
    return render_template("history.html", rows=rows, tanggal=tanggal or "")

# Delete
@app.route("/delete/<int:tid>", methods=["POST"])
def delete(tid):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("DELETE FROM transaksi WHERE id = ?", (tid,))
    conn.commit()
    conn.close()
    flash("Transaksi terhapus.", "success")
    return redirect(url_for("history"))

# Edit
@app.route("/edit/<int:tid>", methods=["GET", "POST"])
def edit(tid):
    conn = get_db_connection()
    c = conn.cursor()
    if request.method == "POST":
        nama = request.form.get("nama").strip()
        try:
            jumlah = int(request.form.get("jumlah"))
            harga = int(request.form.get("harga"))
        except (ValueError, TypeError):
            flash("Jumlah & Harga harus angka.", "danger")
            return redirect(url_for("edit", tid=tid))

        jenis = request.form.get("jenis")
        tanggal_input = request.form.get("tanggal")
        if tanggal_input:
            try:
                parsed = datetime.strptime(tanggal_input, "%Y-%m-%d")
            except ValueError:
                try:
                    parsed = datetime.strptime(tanggal_input, "%d-%m-%Y")
                except ValueError:
                    flash("Format tanggal tidak valid.", "warning")
                    return redirect(url_for("edit", tid=tid))
        else:
            parsed = datetime.today()
        tanggal = parsed.strftime("%Y-%m-%d")
        total = jumlah * harga

        c.execute("UPDATE transaksi SET jenis=?, nama=?, jumlah=?, harga=?, total=?, tanggal=? WHERE id=?",
                  (jenis, nama, jumlah, harga, total, tanggal, tid))
        conn.commit()
        conn.close()
        flash("Transaksi berhasil diupdate.", "success")
        return redirect(url_for("history"))
    else:
        c.execute("SELECT * FROM transaksi WHERE id = ?", (tid,))
        row = c.fetchone()
        conn.close()
        if not row:
            flash("Transaksi tidak ditemukan.", "danger")
            return redirect(url_for("history"))
        return render_template("edit.html", row=row)

# Simple export CSV (history or filtered) - optional
@app.route("/export", methods=["GET"])
def export_csv():
    import csv
    from io import StringIO
    tanggal = request.args.get("tanggal")
    conn = get_db_connection()
    c = conn.cursor()
    if tanggal:
        try:
            parsed = datetime.strptime(tanggal, "%Y-%m-%d")
            tanggal_norm = parsed.strftime("%Y-%m-%d")
        except ValueError:
            try:
                parsed = datetime.strptime(tanggal, "%d-%m-%Y")
                tanggal_norm = parsed.strftime("%Y-%m-%d")
            except ValueError:
                tanggal_norm = None
    else:
        tanggal_norm = None

    if tanggal_norm:
        c.execute("SELECT * FROM transaksi WHERE tanggal = ? ORDER BY tanggal DESC, id DESC", (tanggal_norm,))
    else:
        c.execute("SELECT * FROM transaksi ORDER BY tanggal DESC, id DESC")
    rows = c.fetchall()
    conn.close()

    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(["id","jenis","nama","jumlah","harga","total","tanggal"])
    for r in rows:
        cw.writerow([r["id"], r["jenis"], r["nama"], r["jumlah"], r["harga"], r["total"], r["tanggal"]])
    output = si.getvalue()
    return app.response_class(output, mimetype="text/csv",
                              headers={"Content-Disposition":"attachment;filename=history.csv"})

# ------------------ Start ------------------
if __name__ == "__main__":
    init_db()
    # debug=True saat development; host 0.0.0.0 supaya dapat diakses dari HP di jaringan yang sama
    app.run(host="0.0.0.0", port=5000, debug=True)
