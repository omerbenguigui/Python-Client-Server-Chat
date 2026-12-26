import queue
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

import server
import storage
from connection import Connection, connect
from protection import LoginLimit
from test_chat import Peer


class Network(unittest.TestCase):
    def test_limit_and_expiry(self):
        now = [0]
        limit = LoginLimit(lambda: now[0])
        for i in range(5):
            self.assertFalse(limit.check("host", "name", lambda: False))
        self.assertIsNone(limit.check("host", "other", lambda: True))
        self.assertIsNone(limit.check("other", "name", lambda: True))
        now[0] = 61
        for i in range(8):
            self.assertTrue(limit.check("host", "name", lambda: True))

    def test_32_simultaneous_users(self):
        peers = []
        try:
            for i in range(32):
                peer = Peer()
                peers.append(peer)
                peer.login(f"user{i}")
                for p in peers:
                    p.until("SYS ONLINE")
            peers[0].send("TYPING\nALL hello\n")
            self.assertEqual(peers[1].until("SYS TYPING"), "SYS TYPING user0")
            for p in peers:
                self.assertEqual(p.until("MSG GROUP"), "MSG GROUP user0 hello")
        finally:
            for p in peers:
                p.close()

    def listener(self):
        listener = socket.socket()
        self.addCleanup(listener.close)
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(6)
        self.args = SimpleNamespace(host="127.0.0.1", port=listener.getsockname()[1], ca=None)
        return listener

    def test_auto_reconnect(self):
        listener = self.listener()
        events = queue.Queue()
        connection = Connection(self.args, events.put)
        thread = threading.Thread(target=connection.run, args=("Alice", "", False), daemon=True)
        thread.start()
        try:
            for i in range(2):
                with listener.accept()[0] as sock:
                    sock.settimeout(3)
                    with sock.makefile("rb") as stream:
                        self.assertEqual(stream.readline(), b"LOGIN Alice\n")
                    sock.sendall(b"OK Logged in as Alice\n")
                    while events.get(timeout=3) != "OK Logged in as Alice":
                        pass
                    if i:
                        connection.close()
        finally:
            connection.close()
            thread.join(3)
        self.assertFalse(thread.is_alive())

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI required")
    def test_verified_tls_and_untrusted_certificate(self):
        listener = self.listener()
        with tempfile.TemporaryDirectory() as folder:
            cert, key, db = [str(Path(folder) / f) for f in ("cert.pem", "key.pem", "db")]
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                            "-days", "1", "-subj", "/CN=localhost", "-addext",
                            "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", cert],
                           check=True, stderr=subprocess.PIPE)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            storage.initialize(db)

            def accept():
                sock, addr = listener.accept()
                server.handle_client(sock, addr, context, db)

            for trusted in (False, True):
                thread = threading.Thread(target=accept, daemon=True)
                thread.start()
                try:
                    if not trusted:
                        with socket.create_connection(listener.getsockname(), timeout=4) as raw:
                            with self.assertRaises(ssl.SSLCertVerificationError):
                                ssl.create_default_context().wrap_socket(raw, server_hostname="127.0.0.1")
                    else:
                        self.args.ca = cert
                        with connect(self.args, "Maya", "test password", True) as sock:
                            sock.settimeout(5)
                            sock.sendall(b"ALL hi\nHISTORY\nQUIT\n")
                            with sock.makefile("rb") as stream:
                                data = stream.read()
                            self.assertIn(b"OK Logged in as Maya", data)
                            self.assertIn(b"UTC] GROUP Maya hi", data)
                finally:
                    thread.join(5)
                self.assertFalse(thread.is_alive())
