"""Запуск: python -m unittest tests.test_jsonstore"""
import glob
import os
import tempfile
import threading
import unittest

from utils.jsonstore import read_json, update_json, write_json


class JsonStoreTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "sub", "x.json")

    def tearDown(self):
        self.dir.cleanup()

    def test_default_when_missing(self):
        self.assertEqual(read_json(self.path, default={"a": 1}), {"a": 1})
        self.assertFalse(os.path.exists(self.path))

    def test_update_creates_and_saves(self):
        with update_json(self.path, default={}) as d:
            d["n"] = 1
        self.assertEqual(read_json(self.path), {"n": 1})

    def test_error_inside_with_does_not_save(self):
        write_json(self.path, {"n": 1})
        with self.assertRaises(ValueError):
            with update_json(self.path, default={}) as d:
                d["n"] = 99
                raise ValueError
        self.assertEqual(read_json(self.path), {"n": 1})

    def test_backup_and_recovery(self):
        write_json(self.path, {"v": 1})
        write_json(self.path, {"v": 2})
        with open(self.path, "w") as f:
            f.write('{"v": 2, "br')  # обрізаний файл
        self.assertEqual(read_json(self.path, default={}), {"v": 1})
        self.assertTrue(glob.glob(self.path + ".corrupt-*"))

    def test_corrupt_without_backup_is_kept_aside(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("{oops")
        self.assertEqual(read_json(self.path, default={}), {})
        self.assertTrue(glob.glob(self.path + ".corrupt-*"))

    def test_unserializable_keeps_old_file(self):
        write_json(self.path, {"v": 1})
        with self.assertRaises(TypeError):
            write_json(self.path, {"v": object()})
        self.assertEqual(read_json(self.path), {"v": 1})
        self.assertFalse(glob.glob(self.path + ".*.tmp"))

    def test_threads_do_not_lose_updates(self):
        def work():
            for _ in range(50):
                with update_json(self.path, default={}) as d:
                    d["n"] = d.get("n", 0) + 1
        threads = [threading.Thread(target=work) for _ in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(read_json(self.path)["n"], 400)

    def test_money_storage(self):
        old = os.getcwd()
        os.chdir(self.dir.name)
        try:
            from utils.storage import add_user_money, get_user_money, try_spend_money
            add_user_money(1, 100, "a")
            self.assertTrue(try_spend_money(1, 30))
            self.assertFalse(try_spend_money(1, 500))
            self.assertEqual(get_user_money(1)["money"], 70)
        finally:
            os.chdir(old)


if __name__ == "__main__":
    unittest.main()
