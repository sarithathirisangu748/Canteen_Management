import sqlite3
from werkzeug.security import generate_password_hash
from datetime import datetime, timedelta
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "canteen.db")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roll_no TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            balance REAL NOT NULL DEFAULT 500.0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            password_hash TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price REAL NOT NULL,
            stock INTEGER NOT NULL DEFAULT 0,
            available INTEGER NOT NULL DEFAULT 1,
            emoji TEXT NOT NULL DEFAULT '🍽️',
            description TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            total_amount REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'Completed',
            created_at TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES students(id)
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            menu_item_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            price_each REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id),
            FOREIGN KEY (menu_item_id) REFERENCES menu_items(id)
        );

        CREATE TABLE IF NOT EXISTS seats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            seat_number TEXT UNIQUE NOT NULL,
            zone TEXT NOT NULL,
            is_occupied INTEGER NOT NULL DEFAULT 0,
            occupied_by_student_id INTEGER,
            FOREIGN KEY (occupied_by_student_id) REFERENCES students(id)
        );

        CREATE TABLE IF NOT EXISTS visits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            visitor_type TEXT NOT NULL,
            student_id INTEGER,
            visited_at TEXT NOT NULL
        );
        """
    )

    # Seed admin if empty
    if cur.execute("SELECT COUNT(*) FROM admins").fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO admins (username, name, password_hash) VALUES (?, ?, ?)",
            ("admin", "Canteen Manager", generate_password_hash("admin123")),
        )

    # Seed students if empty
    if cur.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        students = [
            ("STU101", "Aarav Sharma", "aarav@college.edu", generate_password_hash("pass123"), 850.0, now),
            ("STU102", "Priya Patel", "priya@college.edu", generate_password_hash("pass123"), 1200.0, now),
            ("STU103", "Rohan Verma", "rohan@college.edu", generate_password_hash("pass123"), 420.0, now),
        ]
        cur.executemany(
            "INSERT INTO students (roll_no, name, email, password_hash, balance, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            students,
        )

    # Seed menu items if empty
    if cur.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0] == 0:
        items = [
            ("Pinkberry Smoothie", "Beverages", 65.0, 25, 1, "🥤", "Chilled strawberry & yogurt blend"),
            ("Lavender Iced Latte", "Beverages", 80.0, 18, 1, "🧋", "Creamy espresso with lavender syrup"),
            ("Paneer Tikka Wrap", "Meals", 110.0, 20, 1, "🌯", "Grilled paneer, mint mayo & veggies"),
            ("Cheese Masala Dosa", "Meals", 95.0, 15, 1, "🥞", "Crispy dosa with spiced potato & cheese"),
            ("Veg Hakka Noodles", "Meals", 105.0, 12, 1, "🍜", "Wok-tossed noodles with crunchy veggies"),
            ("Loaded Nachos", "Snacks", 75.0, 30, 1, "🧀", "Crispy tortilla chips with cheese dip"),
            ("Crispy Samosa (2 pcs)", "Snacks", 35.0, 40, 1, "🥟", "Golden fried samosas with tamarind chutney"),
            ("Cupcake Delight", "Desserts", 50.0, 22, 1, "🧁", "Vanilla cupcake with pink berry frosting"),
            ("Chocolate Brownie", "Desserts", 60.0, 16, 1, "🍫", "Warm fudgy brownie with choco drizzle"),
        ]
        cur.executemany(
            "INSERT INTO menu_items (name, category, price, stock, available, emoji, description) VALUES (?, ?, ?, ?, ?, ?, ?)",
            items,
        )

    # Seed seats if empty (24 seats across 3 zones)
    if cur.execute("SELECT COUNT(*) FROM seats").fetchone()[0] == 0:
        seats = []
        zones = [("Window", "W"), ("Center", "C"), ("Lounge", "L")]
        for zone_name, prefix in zones:
            for i in range(1, 9):
                seats.append((f"{prefix}{i}", zone_name, 0, None))
        # Mark a few seats as occupied for realistic demo
        seats[1] = ("W2", "Window", 1, 2)
        seats[4] = ("W5", "Window", 1, 3)
        seats[10] = ("C3", "Center", 1, 2)
        cur.executemany(
            "INSERT INTO seats (seat_number, zone, is_occupied, occupied_by_student_id) VALUES (?, ?, ?, ?)",
            seats,
        )

    # Seed sample orders if empty
    if cur.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
        t1 = (datetime.now() - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")
        t2 = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("INSERT INTO orders (student_id, total_amount, status, created_at) VALUES (?, ?, ?, ?)", (1, 175.0, "Completed", t1))
        o1 = cur.lastrowid
        cur.execute("INSERT INTO order_items (order_id, menu_item_id, quantity, price_each) VALUES (?, ?, ?, ?)", (o1, 1, 1, 65.0))
        cur.execute("INSERT INTO order_items (order_id, menu_item_id, quantity, price_each) VALUES (?, ?, ?, ?)", (o1, 3, 1, 110.0))

        cur.execute("INSERT INTO orders (student_id, total_amount, status, created_at) VALUES (?, ?, ?, ?)", (1, 85.0, "Completed", t2))
        o2 = cur.lastrowid
        cur.execute("INSERT INTO order_items (order_id, menu_item_id, quantity, price_each) VALUES (?, ?, ?, ?)", (o2, 7, 1, 35.0))
        cur.execute("INSERT INTO order_items (order_id, menu_item_id, quantity, price_each) VALUES (?, ?, ?, ?)", (o2, 8, 1, 50.0))

    # Seed visits if empty
    if cur.execute("SELECT COUNT(*) FROM visits").fetchone()[0] == 0:
        now = datetime.now()
        sample_visits = []
        for i in range(18):
            vt = (now - timedelta(minutes=i * 25)).strftime("%Y-%m-%d %H:%M:%S")
            sample_visits.append(("student", (i % 3) + 1, vt))
        cur.executemany("INSERT INTO visits (visitor_type, student_id, visited_at) VALUES (?, ?, ?)", sample_visits)

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at", DB_PATH)
