
"""Add name and image_url columns to the existing products database."""

import sqlite3
from urllib.parse import quote

from config import DB_PATH


def update_products():
    conn = sqlite3.connect(DB_PATH)

    try:
        cursor = conn.cursor()

        # Check existing database columns.
        columns = {
            row[1]
            for row in cursor.execute("PRAGMA table_info(products)").fetchall()
        }

        # Add missing columns.
        if "name" not in columns:
            cursor.execute("ALTER TABLE products ADD COLUMN name TEXT")

        if "image_url" not in columns:
            cursor.execute("ALTER TABLE products ADD COLUMN image_url TEXT")

        # Populate missing product names and image URLs.
        products = cursor.execute(
            "SELECT id, title FROM products"
        ).fetchall()

        for product_id, title in products:
            name = title
            image_url = (
                "https://placehold.co/600x600/png?text=" + quote(name)
            )

            cursor.execute(
                """
                UPDATE products
                SET name = ?, image_url = ?
                WHERE id = ?
                AND (name IS NULL OR image_url IS NULL)
                """,
                (name, image_url, product_id)
            )

        conn.commit()

        print(f"Updated {len(products)} products successfully.")

        # Verify the database columns.
        updated_columns = cursor.execute(
            "PRAGMA table_info(products)"
        ).fetchall()

        print("\nDatabase columns:")
        for column in updated_columns:
            print(column[1])

    finally:
        conn.close()


if __name__ == "__main__":
    update_products()
