from flask import Flask, jsonify, request, render_template, session
from werkzeug.security import check_password_hash, generate_password_hash
from datetime import datetime
import os
import re

from db import get_db, init_db

app = Flask(__name__)
app.secret_key = os.environ.get("CANTEEN_SECRET_KEY", "pink-lavender-canteen-secret-2026")

# Initialize database on startup
init_db()


def record_visit(visitor_type, student_id=None):
    conn = get_db()
    conn.execute(
        "INSERT INTO visits (visitor_type, student_id, visited_at) VALUES (?, ?, ?)",
        (visitor_type, student_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.commit()
    conn.close()


@app.route("/")
def index():
    return render_template("index.html")


# -------------------- AUTHENTICATION --------------------

@app.route("/api/auth/me", methods=["GET"])
def auth_me():
    role = session.get("role")
    if role == "student":
        conn = get_db()
        student = conn.execute(
            "SELECT id, roll_no, name, email, balance, created_at FROM students WHERE id = ?",
            (session.get("user_id"),),
        ).fetchone()
        conn.close()
        if student:
            return jsonify({"authenticated": True, "role": "student", "user": dict(student)})
    elif role == "admin":
        conn = get_db()
        admin = conn.execute(
            "SELECT id, username, name FROM admins WHERE id = ?",
            (session.get("user_id"),),
        ).fetchone()
        conn.close()
        if admin:
            return jsonify({"authenticated": True, "role": "admin", "user": dict(admin)})
    return jsonify({"authenticated": False, "role": None, "user": None})


@app.route("/api/auth/student/login", methods=["POST"])
def student_login():
    data = request.get_json(silent=True) or {}
    roll_no = (data.get("roll_no") or "").strip().upper()
    password = data.get("password") or ""

    conn = get_db()
    student = conn.execute("SELECT * FROM students WHERE UPPER(roll_no) = ?", (roll_no,)).fetchone()
    conn.close()

    if not student or not check_password_hash(student["password_hash"], password):
        return jsonify({"error": "Invalid Roll No or password"}), 401

    session["role"] = "student"
    session["user_id"] = student["id"]
    record_visit("student", student["id"])
    return jsonify({
        "message": "Welcome back!",
        "role": "student",
        "user": {
            "id": student["id"],
            "roll_no": student["roll_no"],
            "name": student["name"],
            "email": student["email"],
            "balance": student["balance"],
        },
    })


@app.route("/api/auth/student/register", methods=["POST"])
def student_register():
    data = request.get_json(silent=True) or {}
    roll_no = (data.get("roll_no") or "").strip().upper()
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not roll_no or not name or not email or len(password) < 4:
        return jsonify({"error": "All fields are required (password min 4 chars)"}), 400

    conn = get_db()
    try:
        cur = conn.execute(
            "INSERT INTO students (roll_no, name, email, password_hash, balance, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (roll_no, name, email, generate_password_hash(password), 500.0, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
        student_id = cur.lastrowid
    except Exception:
        conn.close()
        return jsonify({"error": "Roll No or Email already exists"}), 409

    conn.close()
    session["role"] = "student"
    session["user_id"] = student_id
    record_visit("student", student_id)
    return jsonify({"message": "Account created with ₹500 welcome balance!", "role": "student"}), 201


@app.route("/api/auth/admin/login", methods=["POST"])
def admin_login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    conn = get_db()
    admin = conn.execute("SELECT * FROM admins WHERE username = ?", (username,)).fetchone()
    conn.close()

    if not admin or not check_password_hash(admin["password_hash"], password):
        return jsonify({"error": "Invalid admin credentials"}), 401

    session["role"] = "admin"
    session["user_id"] = admin["id"]
    return jsonify({
        "message": "Admin authenticated",
        "role": "admin",
        "user": {"id": admin["id"], "username": admin["username"], "name": admin["name"]},
    })


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Logged out"})


# -------------------- STUDENT DASHBOARD & ACTIONS --------------------

@app.route("/api/student/dashboard", methods=["GET"])
def student_dashboard():
    if session.get("role") != "student":
        return jsonify({"error": "Student login required"}), 401

    student_id = session.get("user_id")
    conn = get_db()

    student = conn.execute(
        "SELECT id, roll_no, name, email, balance, created_at FROM students WHERE id = ?",
        (student_id,),
    ).fetchone()

    menu = [
        dict(r)
        for r in conn.execute(
            "SELECT id, name, category, price, stock, available, emoji, description FROM menu_items ORDER BY category, name"
        ).fetchall()
    ]

    seats = [
        dict(r)
        for r in conn.execute(
            "SELECT id, seat_number, zone, is_occupied, occupied_by_student_id FROM seats ORDER BY id"
        ).fetchall()
    ]

    orders_raw = conn.execute(
        "SELECT id, total_amount, status, created_at FROM orders WHERE student_id = ? ORDER BY id DESC LIMIT 20",
        (student_id,),
    ).fetchall()

    orders = []
    for o in orders_raw:
        items = [
            dict(i)
            for i in conn.execute(
                """
                SELECT oi.quantity, oi.price_each, m.name, m.emoji
                FROM order_items oi
                JOIN menu_items m ON m.id = oi.menu_item_id
                WHERE oi.order_id = ?
                """,
                (o["id"],),
            ).fetchall()
        ]
        orders.append({**dict(o), "items": items})

    conn.close()
    available_seats_count = sum(1 for s in seats if s["is_occupied"] == 0)

    return jsonify({
        "student": dict(student),
        "menu": menu,
        "seats": seats,
        "available_seats_count": available_seats_count,
        "total_seats_count": len(seats),
        "orders": orders,
    })


@app.route("/api/orders", methods=["POST"])
def place_order():
    if session.get("role") != "student":
        return jsonify({"error": "Student login required"}), 401

    student_id = session.get("user_id")
    data = request.get_json(silent=True) or {}
    cart = data.get("items") or []

    if not cart:
        return jsonify({"error": "Your cart is empty"}), 400

    conn = get_db()
    student = conn.execute("SELECT id, balance FROM students WHERE id = ?", (student_id,)).fetchone()
    if not student:
        conn.close()
        return jsonify({"error": "Student not found"}), 404

    total = 0.0
    resolved_items = []
    for entry in cart:
        item_id = entry.get("id")
        qty = int(entry.get("quantity", 0))
        if qty <= 0:
            continue
        menu_item = conn.execute("SELECT * FROM menu_items WHERE id = ?", (item_id,)).fetchone()
        if not menu_item or not menu_item["available"]:
            conn.close()
            return jsonify({"error": f"Item is currently unavailable"}), 400
        if menu_item["stock"] < qty:
            conn.close()
            return jsonify({"error": f"Not enough stock for {menu_item['name']} (left: {menu_item['stock']})"}), 400
        total += menu_item["price"] * qty
        resolved_items.append((menu_item, qty))

    if not resolved_items:
        conn.close()
        return jsonify({"error": "No valid items in order"}), 400

    if student["balance"] < total:
        conn.close()
        return jsonify({"error": f"Insufficient balance! Needed ₹{total:.2f}, available ₹{student['balance']:.2f}"}), 400

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = conn.execute(
        "INSERT INTO orders (student_id, total_amount, status, created_at) VALUES (?, ?, ?, ?)",
        (student_id, total, "Completed", now),
    )
    order_id = cur.lastrowid

    for menu_item, qty in resolved_items:
        conn.execute(
            "INSERT INTO order_items (order_id, menu_item_id, quantity, price_each) VALUES (?, ?, ?, ?)",
            (order_id, menu_item["id"], qty, menu_item["price"]),
        )
        new_stock = menu_item["stock"] - qty
        conn.execute(
            "UPDATE menu_items SET stock = ?, available = ? WHERE id = ?",
            (new_stock, 1 if new_stock > 0 else 0, menu_item["id"]),
        )

    new_balance = round(student["balance"] - total, 2)
    conn.execute("UPDATE students SET balance = ? WHERE id = ?", (new_balance, student_id))
    conn.commit()
    conn.close()

    return jsonify({
        "message": "Order placed successfully!",
        "order_id": order_id,
        "total_amount": total,
        "new_balance": new_balance,
    }), 201


@app.route("/api/seats/book", methods=["POST"])
def book_seat():
    if session.get("role") != "student":
        return jsonify({"error": "Student login required"}), 401

    student_id = session.get("user_id")
    data = request.get_json(silent=True) or {}
    seat_id = data.get("seat_id")

    conn = get_db()
    seat = conn.execute("SELECT * FROM seats WHERE id = ?", (seat_id,)).fetchone()
    if not seat:
        conn.close()
        return jsonify({"error": "Seat not found"}), 404

    if seat["is_occupied"] and seat["occupied_by_student_id"] != student_id:
        conn.close()
        return jsonify({"error": f"Seat {seat['seat_number']} is already occupied"}), 409

    # Toggle if same student clicks their own seat, or book if free
    if seat["is_occupied"] and seat["occupied_by_student_id"] == student_id:
        conn.execute("UPDATE seats SET is_occupied = 0, occupied_by_student_id = NULL WHERE id = ?", (seat_id,))
        msg = f"Released seat {seat['seat_number']}"
    else:
        conn.execute("UPDATE seats SET is_occupied = 1, occupied_by_student_id = ? WHERE id = ?", (student_id, seat_id))
        msg = f"Booked seat {seat['seat_number']} ({seat['zone']} Zone)"

    conn.commit()
    conn.close()
    return jsonify({"message": msg})


# -------------------- ADMIN DASHBOARD & ACTIONS --------------------

@app.route("/api/admin/dashboard", methods=["GET"])
def admin_dashboard():
    if session.get("role") != "admin":
        return jsonify({"error": "Admin authentication required"}), 401

    conn = get_db()
    total_visitors = conn.execute("SELECT COUNT(*) FROM visits").fetchone()[0]
    today_prefix = datetime.now().strftime("%Y-%m-%d")
    today_visitors = conn.execute(
        "SELECT COUNT(*) FROM visits WHERE visited_at LIKE ?", (f"{today_prefix}%",)
    ).fetchone()[0]

    total_revenue = conn.execute("SELECT COALESCE(SUM(total_amount), 0) FROM orders").fetchone()[0]
    total_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]

    menu = [dict(r) for r in conn.execute("SELECT * FROM menu_items ORDER BY stock ASC, name").fetchall()]
    students = [
        dict(r)
        for r in conn.execute(
            "SELECT id, roll_no, name, email, balance, created_at FROM students ORDER BY id DESC"
        ).fetchall()
    ]
    seats = [dict(r) for r in conn.execute("SELECT * FROM seats ORDER BY id").fetchall()]
    recent_orders = [
        dict(r)
        for r in conn.execute(
            """
            SELECT o.id, o.total_amount, o.status, o.created_at, s.name AS student_name, s.roll_no
            FROM orders o
            JOIN students s ON s.id = o.student_id
            ORDER BY o.id DESC LIMIT 15
            """
        ).fetchall()
    ]
    conn.close()

    available_seats = sum(1 for s in seats if s["is_occupied"] == 0)

    return jsonify({
        "stats": {
            "total_visitors": total_visitors,
            "today_visitors": today_visitors,
            "total_revenue": round(total_revenue, 2),
            "total_orders": total_orders,
            "available_seats": available_seats,
            "total_seats": len(seats),
        },
        "menu": menu,
        "students": students,
        "seats": seats,
        "recent_orders": recent_orders,
    })


@app.route("/api/admin/stock", methods=["POST"])
def admin_update_stock():
    if session.get("role") != "admin":
        return jsonify({"error": "Admin authentication required"}), 401

    data = request.get_json(silent=True) or {}
    action = data.get("action", "update")
    conn = get_db()

    if action == "add_item":
        name = (data.get("name") or "").strip()
        category = (data.get("category") or "Snacks").strip()
        price = float(data.get("price") or 0)
        stock = int(data.get("stock") or 0)
        emoji = (data.get("emoji") or "🍽️").strip()
        description = (data.get("description") or "").strip()
        if not name or price <= 0:
            conn.close()
            return jsonify({"error": "Valid item name and price required"}), 400
        conn.execute(
            "INSERT INTO menu_items (name, category, price, stock, available, emoji, description) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, category, price, stock, 1 if stock > 0 else 0, emoji, description),
        )
        conn.commit()
        conn.close()
        return jsonify({"message": f"Added {name} to canteen stack!"}), 201

    item_id = data.get("item_id")
    add_stock = int(data.get("add_stock") or 0)
    set_stock = data.get("set_stock")

    item = conn.execute("SELECT * FROM menu_items WHERE id = ?", (item_id,)).fetchone()
    if not item:
        conn.close()
        return jsonify({"error": "Menu item not found"}), 404

    new_stock = int(set_stock) if set_stock is not None else max(0, item["stock"] + add_stock)
    conn.execute(
        "UPDATE menu_items SET stock = ?, available = ? WHERE id = ?",
        (new_stock, 1 if new_stock > 0 else 0, item_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"message": f"Updated {item['name']} stack to {new_stock}"})


@app.route("/api/admin/students/topup", methods=["POST"])
def admin_topup_student():
    if session.get("role") != "admin":
        return jsonify({"error": "Admin authentication required"}), 401

    data = request.get_json(silent=True) or {}
    student_id = data.get("student_id")
    amount = float(data.get("amount") or 0)
    if amount <= 0:
        return jsonify({"error": "Top-up amount must be positive"}), 400

    conn = get_db()
    student = conn.execute("SELECT id, name, balance FROM students WHERE id = ?", (student_id,)).fetchone()
    if not student:
        conn.close()
        return jsonify({"error": "Student not found"}), 404

    new_balance = round(student["balance"] + amount, 2)
    conn.execute("UPDATE students SET balance = ? WHERE id = ?", (new_balance, student_id))
    conn.commit()
    conn.close()
    return jsonify({"message": f"Added ₹{amount:.2f} to {student['name']}'s wallet", "new_balance": new_balance})


@app.route("/api/admin/seats/reset", methods=["POST"])
def admin_reset_seats():
    if session.get("role") != "admin":
        return jsonify({"error": "Admin authentication required"}), 401

    conn = get_db()
    conn.execute("UPDATE seats SET is_occupied = 0, occupied_by_student_id = NULL")
    conn.commit()
    conn.close()
    return jsonify({"message": "All seats cleared!"})


# -------------------- FOODIE CHATBOT --------------------

@app.route("/api/chatbot", methods=["POST"])
def foodie_chatbot():
    data = request.get_json(silent=True) or {}
    msg = (data.get("message") or "").strip().lower()
    if not msg:
        return jsonify({"reply": "Hi! I'm Foodie 🌸 Ask me about available food, prices, seats, or your balance!"})

    conn = get_db()
    menu = conn.execute("SELECT name, price, stock, available, emoji, category FROM menu_items").fetchall()
    seats = conn.execute("SELECT seat_number, zone, is_occupied FROM seats").fetchall()
    free_seats = [s for s in seats if s["is_occupied"] == 0]

    student_balance = None
    student_name = None
    if session.get("role") == "student":
        st = conn.execute("SELECT name, balance FROM students WHERE id = ?", (session.get("user_id"),)).fetchone()
        if st:
            student_name = st["name"]
            student_balance = st["balance"]
    conn.close()

    # Greeting
    if re.search(r"\b(hi|hello|hey|foodie|yo)\b", msg):
        name_part = f" {student_name.split()[0]}" if student_name else ""
        return jsonify({
            "reply": f"Hey{name_part}! 🌸 I'm Foodie, your cute canteen buddy! We have {len(free_seats)}/{len(seats)} seats free and {sum(1 for m in menu if m['available'])} yummy items ready. What are you craving?"
        })

    # Balance
    if any(k in msg for k in ["balance", "wallet", "money", "rupees", "cash"]):
        if student_balance is not None:
            return jsonify({"reply": f"💳 Your current canteen wallet balance is ₹{student_balance:.2f}! Need more? Ask the admin for a quick top-up."})
        return jsonify({"reply": "🔐 Please log in as a student so I can check your wallet balance for you!"})

    # Seats
    if any(k in msg for k in ["seat", "table", "chair", "sit", "space", "crowded"]):
        zones = {}
        for s in free_seats:
            zones[s["zone"]] = zones.get(s["zone"], 0) + 1
        zone_str = ", ".join(f"{z}: {c}" for z, c in zones.items()) or "None"
        return jsonify({
            "reply": f"🪑 There are currently {len(free_seats)} out of {len(seats)} seats available! ({zone_str}). You can tap any lavender seat on your dashboard to book it!"
        })

    # Specific food item lookup
    for m in menu:
        if m["name"].lower() in msg or any(w in m["name"].lower() for w in msg.split() if len(w) > 3):
            status = f"In stock ({m['stock']} left)" if m["available"] and m["stock"] > 0 else "Out of stock right now"
            return jsonify({
                "reply": f"{m['emoji']} {m['name']} is ₹{m['price']:.0f} — {status}!"
            })

    # Menu / food / price
    if any(k in msg for k in ["menu", "food", "eat", "hungry", "available", "snack", "meal", "drink", "beverage", "dessert", "price"]):
        avail = [f"{m['emoji']} {m['name']} (₹{m['price']:.0f})" for m in menu if m["available"] and m["stock"] > 0]
        preview = ", ".join(avail[:6])
        more = f" ...and {len(avail) - 6} more!" if len(avail) > 6 else ""
        return jsonify({"reply": f"🍽️ Here's what's fresh right now: {preview}{more}"})

    # Timings / hours
    if any(k in msg for k in ["time", "open", "close", "hour", "when"]):
        return jsonify({"reply": "⏰ The Pink & Lavender Canteen is open Mon–Sat from 8:00 AM to 6:30 PM!"})

    return jsonify({
        "reply": "✨ I'm Foodie! Try asking me: 'What food is available?', 'How many seats are free?', 'What is my balance?', or 'Price of Paneer Tikka Wrap'!"
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
