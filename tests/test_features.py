import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

import client
import server
import storage
from outbox import Outbox
from test_chat import FragmentedSocket


class Features(unittest.TestCase):
    def test_bytes_and_newlines(self):
        self.assertEqual(len(client.encode_message("א" * 2046)), 4097)
        for text in ("א" * 2047, "hello\nQUIT"):
            with self.assertRaises(ValueError):
                client.encode_message(text)

    def test_unterminated_overflow(self):
        sock = FragmentedSocket(b"x" * 4097)
        server.handle_client(sock, "test")
        self.assertIn(b"ERR Line exceeds 4096 bytes\n", sock.sent)

    def test_no_cleartext_password(self):
        args = SimpleNamespace(ca=None, host="127.0.0.1")
        with self.assertRaises(ValueError):
            client.connect(args, "Alice", "secret password")

    def test_accounts_and_history_survive_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            storage.initialize(path)
            db = sqlite3.connect(path)
            try:
                self.assertTrue(storage.authenticate(db, "Alice", "password one", True))
                self.assertFalse(storage.authenticate(db, "Alice", "password two", True))
                storage.save(db, "Alice", "Bob", "private")
                storage.save(db, "Bob", None, "public")
            finally:
                db.close()
            db = sqlite3.connect(path)
            try:
                self.assertFalse(storage.authenticate(db, "Alice", "password two", False))
                self.assertTrue(storage.authenticate(db, "Alice", "password one", False))
                visible = list(storage.history(db, "Eve"))
                self.assertEqual(len(visible), 1)
                self.assertRegex(visible[0], r"^HIST \[.* UTC\] GROUP Bob public")
                for name in ("Bob", "Alice"):
                    self.assertEqual(len(list(storage.history(db, name))), 2)
            finally:
                db.close()

    def test_slow_reader_is_disconnected(self):
        started, released = threading.Event(), threading.Event()

        class Slow:
            def sendall(self, data):
                started.set()
                released.wait(3)

            def shutdown(self, how):
                released.set()

            def close(self):
                pass

        out = Outbox(Slow())
        self.addCleanup(out.close)
        out.sendall(b"first")
        self.assertTrue(started.wait(1))
        for _ in range(64):
            out.sendall(b"queued")
        with self.assertRaises(ConnectionError):
            out.sendall(b"overflow")
        self.assertTrue(released.is_set())
