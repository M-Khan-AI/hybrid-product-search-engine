
"""Shared test fixtures: a small temporary DB + FAISS index and a fake (offline) encoder."""

import hashlib
import re
import sqlite3

import faiss
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.search import SearchEngine
from build_fts import create_fts
from generate_products import build_products, create_products_table, insert_products

DIM = 64


class FakeEncoder:
    """Bag-of-words hashing embedding: texts sharing words get similar vectors.
    Lets tests run instantly without downloading the real sentence-transformers model."""

    def encode(self, text: str) -> np.ndarray:
        vec = np.zeros(DIM, dtype="float32")

        for word in re.findall(r"\w+", text.lower()):
            h = int(hashlib.md5(word.encode()).hexdigest(), 16)
            vec[h % DIM] += 1.0

        norm = np.linalg.norm(vec)

        if norm:
            vec /= norm

        return vec.reshape(1, -1)


@pytest.fixture(scope="session")
def engine_parts(tmp_path_factory):

    # Create a separate temporary database for testing.
    db_path = tmp_path_factory.mktemp("data") / "test_products.db"

    conn = sqlite3.connect(db_path)

    # Create the original products table.
    create_products_table(conn)

    # Insert generated products.
    insert_products(conn, build_products())

    # Check which columns already exist.
    columns = {
        row[1]
        for row in conn.execute(
            "PRAGMA table_info(products)"
        ).fetchall()
    }

    # Add name column if missing.
    if "name" not in columns:
        conn.execute(
            "ALTER TABLE products ADD COLUMN name TEXT"
        )

    # Add image_url column if missing.
    if "image_url" not in columns:
        conn.execute(
            "ALTER TABLE products ADD COLUMN image_url TEXT"
        )

    # Populate product names and placeholder image URLs.
    conn.execute("""
        UPDATE products
        SET
            name = title,
            image_url = 'https://placehold.co/600x600/png'
    """)

    conn.commit()

    # Create the FTS5 keyword-search table.
    create_fts(conn)

    # Load products for FAISS indexing.
    rows = conn.execute(
        """
        SELECT id, title, description
        FROM products
        ORDER BY id
        """
    ).fetchall()

    conn.close()

    # Generate fake embeddings.
    enc = FakeEncoder()

    vectors = np.vstack([
        enc.encode(f"{title}. {description}")
        for _, title, description in rows
    ]).astype("float32")

    # Build the FAISS index.
    index = faiss.IndexIDMap(
        faiss.IndexFlatIP(DIM)
    )

    index.add_with_ids(
        vectors,
        np.array(
            [row[0] for row in rows],
            dtype="int64"
        )
    )

    return db_path, index, enc


@pytest.fixture()
def engine(engine_parts):

    db_path, index, enc = engine_parts

    return SearchEngine(
        db_path,
        index,
        enc,
        cache_size=3
    )


@pytest.fixture()
def client(engine):

    # The context manager runs the FastAPI lifespan startup.
    with TestClient(create_app(engine)) as c:
        yield c
