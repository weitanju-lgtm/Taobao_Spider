import os
import sqlite3

from utils.config import DBConfig


def get_connection():
    os.makedirs(os.path.dirname(DBConfig.SQLITE_PATH), exist_ok=True)
    conn = sqlite3.connect(DBConfig.SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def create_tables():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price REAL DEFAULT 0,
            sales INTEGER DEFAULT 0,
            shop TEXT DEFAULT '店铺未知',
            location TEXT DEFAULT '未知',
            keyword TEXT DEFAULT '',
            brand TEXT DEFAULT '未知品牌',
            category TEXT DEFAULT '其他',
            product_url TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            crawl_time TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS crawl_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER,
            level TEXT DEFAULT 'INFO',
            message TEXT DEFAULT '',
            timestamp TEXT DEFAULT ''
        );
    """)
    conn.commit()
    conn.close()


def insert_product(name, price=0, sales=0, shop="", location="",
                   keyword="", brand="未知品牌", category="其他",
                   product_url="", image_url="", crawl_time=""):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO products (name, price, sales, shop, location, keyword,
                             brand, category, product_url, image_url, crawl_time)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (name, price, sales, shop, location, keyword,
          brand, category, product_url, image_url, crawl_time))
    conn.commit()
    pid = cursor.lastrowid
    conn.close()
    return pid


def get_product_by_id(product_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM products WHERE id = ?", (product_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def update_product(product_id, **kwargs):
    allowed = ["name", "price", "sales", "shop", "location",
               "keyword", "brand", "category"]
    updates = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
    if not updates:
        return False
    conn = get_connection()
    cursor = conn.cursor()
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [product_id]
    cursor.execute(f"UPDATE products SET {set_clause} WHERE id = ?", values)
    conn.commit()
    conn.close()
    return True


def delete_product(product_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()
    affected = cursor.rowcount
    conn.close()
    return affected > 0


def delete_products_batch(product_ids):
    if not product_ids:
        return 0
    conn = get_connection()
    cursor = conn.cursor()
    placeholders = ",".join("?" * len(product_ids))
    cursor.execute(
        f"DELETE FROM products WHERE id IN ({placeholders})",
        product_ids,
    )
    conn.commit()
    deleted = cursor.rowcount
    conn.close()
    return deleted


def query_products(keyword=None, category=None, brand=None, limit=100):
    conn = get_connection()
    cursor = conn.cursor()
    sql = "SELECT * FROM products WHERE 1=1"
    params = []
    if keyword:
        sql += " AND keyword LIKE ?"
        params.append(f"%{keyword}%")
    if category:
        sql += " AND category = ?"
        params.append(category)
    if brand:
        sql += " AND brand = ?"
        params.append(brand)
    sql += " ORDER BY crawl_time DESC LIMIT ?"
    params.append(limit)
    cursor.execute(sql, params)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def insert_crawl_log(task_id, level, message):
    from datetime import datetime
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO crawl_logs (task_id, level, message, timestamp)
        VALUES (?, ?, ?, ?)
    """, (task_id, level, message, datetime.now().isoformat()))
    conn.commit()
    conn.close()
