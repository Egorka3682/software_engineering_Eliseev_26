import os
import io
import csv
import sqlite3
import threading
from dataclasses import dataclass, asdict
from typing import Optional, List
from flask import Flask, render_template, request, jsonify, Response

# =====================================================================
# 1. СЛОЙ ДОМЕННЫХ МОДЕЛЕЙ (MODEL)
# =====================================================================

MEDIA_TYPES = ("Книга", "Фильм", "Сериал", "Игра")
STATUSES = ("В планах", "В процессе", "Завершено", "Брошено")


@dataclass
class MediaItem:
    title: str
    creator: Optional[str]
    media_type: str
    status: str
    rating: Optional[int] = None
    id: Optional[int] = None

    def to_dict(self) -> dict:
        return asdict(self)


# =====================================================================
# 2. СЛОЙ ДОСТУПА К ДАННЫМ (REPOSITORY / DAL)
# =====================================================================

class MediaRepository:
    def __init__(self, db_path: str = "media_tracker.db"):
        db_dir = os.path.dirname(os.path.abspath(db_path))
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir, exist_ok=True)
        self.lock = threading.Lock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_table()

    def _create_table(self) -> None:
        with self.lock, self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS media_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    creator TEXT,
                    media_type TEXT NOT NULL CHECK(media_type IN ('Книга', 'Фильм', 'Сериал', 'Игра')),
                    status TEXT NOT NULL CHECK(status IN ('В планах', 'В процессе', 'Завершено', 'Брошено')),
                    rating INTEGER CHECK(rating IS NULL OR (rating >= 1 AND rating <= 10))
                );
            """)
            self.conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_media_title_creator
                ON media_items(title, creator);
            """)

    def add(self, item: MediaItem) -> MediaItem:
        with self.lock, self.conn:
            cursor = self.conn.execute("""
                INSERT INTO media_items (title, creator, media_type, status, rating)
                VALUES (?, ?, ?, ?, ?)
            """, (item.title, item.creator, item.media_type, item.status, item.rating))
            item.id = cursor.lastrowid
            return item

    def update(self, item: MediaItem) -> None:
        if item.id is None:
            raise ValueError("Невозможно обновить запись без ID.")
        with self.lock, self.conn:
            self.conn.execute("""
                UPDATE media_items
                SET title = ?, creator = ?, media_type = ?, status = ?, rating = ?
                WHERE id = ?
            """, (item.title, item.creator, item.media_type, item.status, item.rating, item.id))

    def delete(self, item_id: int) -> None:
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM media_items WHERE id = ?", (item_id,))

    def get_by_id(self, item_id: int) -> Optional[MediaItem]:
        with self.lock:
            cursor = self.conn.execute("SELECT * FROM media_items WHERE id = ?", (item_id,))
            row = cursor.fetchone()
            return self._row_to_item(row) if row else None

    def get_all(self) -> List[MediaItem]:
        with self.lock:
            cursor = self.conn.execute("SELECT * FROM media_items ORDER BY id DESC")
            return [self._row_to_item(row) for row in cursor.fetchall()]

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> MediaItem:
        return MediaItem(
            id=row["id"],
            title=row["title"],
            creator=row["creator"],
            media_type=row["media_type"],
            status=row["status"],
            rating=row["rating"]
        )

    def close(self) -> None:
        with self.lock:
            self.conn.close()


# =====================================================================
# 3. СЛОЙ БИЗНЕС-ЛОГИКИ (SERVICE / BLL)
# =====================================================================

class MediaService:
    def __init__(self, repository: MediaRepository):
        self.repo = repository

    def validate_item(
        self,
        title: str,
        creator: Optional[str],
        media_type: str,
        status: str,
        rating: Optional[int]
    ) -> MediaItem:
        clean_title = title.strip() if title else ""
        if not clean_title:
            raise ValueError("Поле «Название» строго обязательно к заполнению.")

        clean_creator = creator.strip() if creator else ""

        if media_type not in MEDIA_TYPES:
            raise ValueError(f"Недопустимый тип медиа: {media_type}")

        if status not in STATUSES:
            raise ValueError(f"Недопустимый статус: {status}")

        if rating is not None:
            if not isinstance(rating, int) or isinstance(rating, bool) or not (1 <= rating <= 10):
                raise ValueError("Оценка должна быть целым числом от 1 до 10 или отсутствовать.")

        return MediaItem(
            title=clean_title,
            creator=clean_creator,
            media_type=media_type,
            status=status,
            rating=rating
        )

    def is_duplicate(self, title: str, creator: Optional[str], exclude_id: Optional[int] = None) -> bool:
        norm_title = (title or "").strip().lower()
        norm_creator = (creator or "").strip().lower()

        for item in self.repo.get_all():
            if exclude_id is not None and item.id == exclude_id:
                continue
            item_title = (item.title or "").strip().lower()
            item_creator = (item.creator or "").strip().lower()
            if item_title == norm_title and item_creator == norm_creator:
                return True
        return False

    def create_item(
        self,
        title: str,
        creator: Optional[str],
        media_type: str,
        status: str,
        rating: Optional[int]
    ) -> MediaItem:
        item = self.validate_item(title, creator, media_type, status, rating)
        return self.repo.add(item)

    def update_item(
        self,
        item_id: int,
        title: str,
        creator: Optional[str],
        media_type: str,
        status: str,
        rating: Optional[int]
    ) -> MediaItem:
        existing = self.repo.get_by_id(item_id)
        if not existing:
            raise ValueError("Запись не найдена.")
        item = self.validate_item(title, creator, media_type, status, rating)
        item.id = item_id
        self.repo.update(item)
        return item

    def delete_item(self, item_id: int) -> None:
        self.repo.delete(item_id)

    def search_and_filter(self, search_query: str = "", media_type_filter: str = "Все") -> List[MediaItem]:
        items = self.repo.get_all()

        if media_type_filter and media_type_filter != "Все":
            items = [i for i in items if i.media_type == media_type_filter]

        q = (search_query or "").strip().lower()
        if q:
            items = [
                i for i in items
                if q in i.title.lower() or (i.creator and q in i.creator.lower())
            ]
        return items

    def generate_csv_bytes(self, items: Optional[List[MediaItem]] = None) -> bytes:
        if items is None:
            items = self.repo.get_all()

        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(["ID", "Название", "Автор / Создатель", "Тип", "Статус", "Оценка"])
        for item in items:
            writer.writerow([
                item.id,
                item.title,
                item.creator or "",
                item.media_type,
                item.status,
                item.rating if item.rating is not None else "Без оценки"
            ])
        return buffer.getvalue().encode("utf-8-sig")

    def export_to_csv(self, file_path: str, items: Optional[List[MediaItem]] = None) -> None:
        data = self.generate_csv_bytes(items)
        with open(file_path, mode="wb") as f:
            f.write(data)

    def seed_demo_data_if_empty(self) -> None:
        if not self.repo.get_all():
            demo_items = [
                ("Дюна", "Фрэнк Герберт", "Книга", "Завершено", 10),
                ("Начало", "Кристофер Нолан", "Фильм", "Завершено", 9),
                ("Ведьмак 3: Дикая Охота", "CD Projekt RED", "Игра", "В процессе", 10),
                ("Разделение", "Дэн Эриксон", "Сериал", "В планах", None),
            ]
            for title, creator, m_type, status, rating in demo_items:
                self.create_item(title, creator, m_type, status, rating)


# =====================================================================
# 4. СЛОЙ ВЕБ-ПРЕДСТАВЛЕНИЯ (VIEW / WEB API НА FLASK)
# =====================================================================

DB_PATH = os.getenv("DB_PATH", "media_tracker.db")
repo = MediaRepository(DB_PATH)
service = MediaService(repo)
service.seed_demo_data_if_empty()

app = Flask(__name__)


def _parse_rating(raw_rating) -> Optional[int]:
    if raw_rating is None or raw_rating == "" or raw_rating == "Без оценки":
        return None
    if isinstance(raw_rating, bool):
        raise ValueError("Оценка должна быть целым числом от 1 до 10 или отсутствовать.")
    try:
        val = int(raw_rating)
    except (ValueError, TypeError):
        raise ValueError("Оценка должна быть целым числом от 1 до 10 или отсутствовать.")
    return val


@app.route("/")
def index():
    return render_template("index.html", media_types=MEDIA_TYPES, statuses=STATUSES)


@app.route("/api/items", methods=["GET"])
def api_get_items():
    search = request.args.get("search", "")
    media_type = request.args.get("type", "Все")
    items = service.search_and_filter(search_query=search, media_type_filter=media_type)
    return jsonify([item.to_dict() for item in items])


@app.route("/api/items", methods=["POST"])
def api_create_item():
    data = request.get_json(silent=True) or {}
    title = data.get("title", "")
    creator = data.get("creator", "")
    media_type = data.get("media_type", "")
    status = data.get("status", "")
    force = bool(data.get("force", False))

    try:
        rating = _parse_rating(data.get("rating"))
        service.validate_item(title, creator, media_type, status, rating)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    if not force and service.is_duplicate(title, creator):
        return jsonify({
            "duplicate": True,
            "message": "Элемент с таким названием и автором уже существует. Всё равно добавить?"
        }), 409

    created = service.create_item(title, creator, media_type, status, rating)
    return jsonify(created.to_dict()), 201


@app.route("/api/items/<int:item_id>", methods=["PUT"])
def api_update_item(item_id: int):
    data = request.get_json(silent=True) or {}
    title = data.get("title", "")
    creator = data.get("creator", "")
    media_type = data.get("media_type", "")
    status = data.get("status", "")
    force = bool(data.get("force", False))

    try:
        rating = _parse_rating(data.get("rating"))
        service.validate_item(title, creator, media_type, status, rating)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    if not force and service.is_duplicate(title, creator, exclude_id=item_id):
        return jsonify({
            "duplicate": True,
            "message": "Элемент с таким названием и автором уже существует. Всё равно сохранить?"
        }), 409

    try:
        updated = service.update_item(item_id, title, creator, media_type, status, rating)
    except ValueError as e:
        return jsonify({"error": str(e)}), 404

    return jsonify(updated.to_dict())


@app.route("/api/items/<int:item_id>", methods=["DELETE"])
def api_delete_item(item_id: int):
    service.delete_item(item_id)
    return jsonify({"deleted": True, "id": item_id})


@app.route("/api/export", methods=["GET"])
def api_export_csv():
    search = request.args.get("search", "")
    media_type = request.args.get("type", "Все")
    items = service.search_and_filter(search_query=search, media_type_filter=media_type)
    csv_bytes = service.generate_csv_bytes(items)
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=media_collection.csv"}
    )


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
