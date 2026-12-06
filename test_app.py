import unittest
import os
import tempfile
from app import MediaRepository, MediaService


class TestMediaTracker(unittest.TestCase):
    def setUp(self):
        self.repo = MediaRepository(":memory:")
        self.service = MediaService(self.repo)

    def tearDown(self):
        self.repo.close()

    def test_rating_validation(self):
        item_none = self.service.create_item("Дюна", "Фрэнк Герберт", "Книга", "В планах", None)
        self.assertIsNone(item_none.rating)

        item_ten = self.service.create_item("Ведьмак 3", "CDPR", "Игра", "Завершено", 10)
        self.assertEqual(item_ten.rating, 10)

        with self.assertRaises(ValueError):
            self.service.create_item("Фильм 1", "Автор", "Фильм", "Завершено", 0)
        with self.assertRaises(ValueError):
            self.service.create_item("Фильм 2", "Автор", "Фильм", "Завершено", 11)
        with self.assertRaises(ValueError):
            self.service.create_item("Фильм 3", "Автор", "Фильм", "Завершено", 8.5)  # type: ignore

    def test_duplicate_detection(self):
        self.service.create_item("Матрица", "Вачовски", "Фильм", "Завершено", 9)
        self.assertTrue(self.service.is_duplicate("  матрица  ", "ВАЧОВСКИ"))
        self.assertFalse(self.service.is_duplicate("Матрица", "Другой режиссер"))

    def test_search_and_filter(self):
        self.service.create_item("Властелин колец", "Толкин", "Книга", "Завершено", 10)
        self.service.create_item("Хоббит", "Питер Джексон", "Фильм", "Завершено", 8)
        self.service.create_item("Cyberpunk 2077", "CDPR", "Игра", "В процессе", None)

        books = self.service.search_and_filter(media_type_filter="Книга")
        self.assertEqual(len(books), 1)
        self.assertEqual(books[0].title, "Властелин колец")

        search_res = self.service.search_and_filter(search_query="джексон")
        self.assertEqual(len(search_res), 1)
        self.assertEqual(search_res[0].title, "Хоббит")

    def test_csv_export(self):
        self.service.create_item("Солярис", "Станислав Лем", "Книга", "Завершено", 10)
        with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp:
            tmp_path = tmp.name

        try:
            self.service.export_to_csv(tmp_path)
            with open(tmp_path, mode="r", encoding="utf-8-sig") as f:
                lines = [line.strip() for line in f.readlines()]

            self.assertEqual(len(lines), 2)
            self.assertEqual(lines[0], "ID;Название;Автор / Создатель;Тип;Статус;Оценка")
            self.assertIn("Солярис;Станислав Лем;Книга;Завершено;10", lines[1])
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)


if __name__ == "__main__":
    unittest.main()
