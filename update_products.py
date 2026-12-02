"""Add name and image_url columns, and point image_url at real product photos.

Put real photos in  static/images/  named  <category>-<number>.<ext>, for example:
    laptops-1.jpg  laptops-2.jpg  smartphones-1.png  earbuds-1.webp
Category names: smartphones, laptops, headphones, earbuds, smartwatches,
                tablets, cameras, speakers, monitors, accessories

Usage:
    python update_products.py                       # replaces blank and placeholder URLs
    python update_products.py --base-url https://your-site.com/images
    python update_products.py --force               # also replace every existing URL

The default image URL prefix is relative to the frontend page so it works
under both local development servers and GitHub Pages project paths.
"""
import argparse
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

from config import BASE_DIR, DB_PATH

IMAGES_DIR = BASE_DIR / "static" / "images"
DEFAULT_BASE_URL = "static/images"
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
PLACEHOLDER_PREFIX = "https://placehold.co/"

CATEGORY_IMAGE_SLUGS = {
    "smartphones": "smartphone",
    "laptops": "laptop",
    "headphones": "headphone",
    "earbuds": "earbuds",
    "smartwatches": "smartwatch",
    "tablets": "tablet",
    "cameras": "cameras",
    "speakers": "speaker",
    "monitors": "monitor",
    "accessories": "accessories",
}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def find_images(images_dir: Path = IMAGES_DIR) -> dict[str, list[str]]:
    """Returns {category_slug: [file names]} for files like 'laptops-1.jpg'."""
    found = defaultdict(list)
    if images_dir.exists():
        for path in sorted(images_dir.iterdir()):
            if path.suffix.lower() in EXTENSIONS:
                image_slug = re.sub(r"-\d+$", "", path.stem.lower())
                # Map singular image prefixes to the plural database category names.
                category_slug = next(
                    (category for category, prefix in CATEGORY_IMAGE_SLUGS.items()
                     if prefix == image_slug),
                    image_slug,
                )
                found[category_slug].append(path.name)
    return dict(found)


def placeholder_url(name: str) -> str:
    return PLACEHOLDER_PREFIX + "600x600/png?text=" + quote(name)


def update_products(conn=None, images_dir: Path = IMAGES_DIR,
                    base_url: str = DEFAULT_BASE_URL, force: bool = False) -> dict:
    own_conn = conn is None
    conn = conn or sqlite3.connect(DB_PATH)
    try:
        cursor = conn.cursor()

        # 1. Add missing columns (safe for older databases).
        columns = {row[1] for row in cursor.execute("PRAGMA table_info(products)")}
        if "name" not in columns:
            cursor.execute("ALTER TABLE products ADD COLUMN name TEXT")
        if "image_url" not in columns:
            cursor.execute("ALTER TABLE products ADD COLUMN image_url TEXT")

        # 2. Assign photos. Products in a category take turns using that category's images.
        images = find_images(images_dir)
        base = base_url.rstrip("/")
        used = defaultdict(int)
        stats = defaultdict(lambda: {"real": 0, "placeholder": 0})

        rows = cursor.execute(
            "SELECT id, title, category, name, image_url FROM products ORDER BY id").fetchall()
        for pid, title, category, name, current in rows:
            stats[category]
            slug = slugify(category)
            files = images.get(slug)
            has_real = bool(
                current and
                not current.strip().startswith(PLACEHOLDER_PREFIX) and
                not current.strip().lower().startswith("data:")
            )

            if files:
                new_url = f"{base}/{quote(files[used[slug] % len(files)])}"
                used[slug] += 1
                final_url = new_url if (force or not has_real) else current
            else:
                # Remove placeholders and blanks; do not invent external placeholder URLs.
                final_url = current if has_real and force is False else None

            cursor.execute("UPDATE products SET name = COALESCE(name, ?), image_url = ? WHERE id = ?",
                           (title, final_url, pid))
            if final_url:
                kind = "placeholder" if final_url.startswith(PLACEHOLDER_PREFIX) else "real"
                stats[category][kind] += 1

        conn.commit()
        return {"total": len(rows), "stats": dict(stats), "images_found": images}
    finally:
        if own_conn:
            conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="URL prefix the images are served from")
    parser.add_argument("--force", action="store_true", help="replace image URLs that are already real")
    args = parser.parse_args()

    result = update_products(base_url=args.base_url, force=args.force)
    print(f"Updated {result['total']} products.\n")
    print(f"{'Category':<14}{'Real photos':>12}{'Placeholders':>14}")
    for category, s in sorted(result["stats"].items()):
        print(f"{category:<14}{s['real']:>12}{s['placeholder']:>14}")
    missing = sorted(c for c, s in result["stats"].items() if s["real"] == 0)
    if missing:
        print(f"\nNo photos found for: {', '.join(missing)}")
        print(f"Add files like '{slugify(missing[0])}-1.jpg' to {IMAGES_DIR}")


if __name__ == "__main__":
    main()