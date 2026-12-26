"""Shared transport and reconnect policy for desktop and terminal."""
import socket
import ssl
import threading
from datetime import datetime
from contextlib import suppress

from outbox import Outbox

SERVER_IP = "127.0.0.1"
PORT = 50000


def encode_message(message: str) -> bytes:
    """Normalize only the command, preserving usernames and message text."""
    if message.startswith("/"):
        command, separator, arguments = message[1:].partition(" ")
        message = command.upper() + separator + arguments
    else:
        message = "ALL " + message
    return frame(message)


def frame(message):
    data = message.encode()
    if not message.isprintable() or len(data) > 4096:
        raise ValueError("Use printable text up to 4096 bytes including the command")
    return data + b"\n"


def connect(args, name, password="", register=False):
    if not 1 <= len(name) <= 20 or any(c.isspace() for c in name):
        raise ValueError("Use 1-20 characters without spaces")
    if not args.ca and (password or register or args.host != SERVER_IP):
        raise ValueError("Use --ca for accounts and remote connections")
    command = "REGISTER" if register else "LOGIN"
    login = frame(f"{command} {name}" + (" " + password if args.ca else ""))
    context = ssl.create_default_context(cafile=args.ca) if args.ca else None
    sock = socket.create_connection((args.host, args.port), timeout=10)
    try:
        if context:
            sock = context.wrap_socket(sock, server_hostname=args.host)
        sock.sendall(login)
        sock.settimeout(None)
        return sock
    except Exception:
        sock.close()
        raise


def recv_loop(sock, disconnected, emit=print):
    try:
        buffer = b""
        while True:
            data = sock.recv(4096)
            if not data:
                emit("[Disconnected]")
                break

            buffer += data
            if len(buffer) > 65536:
                raise ConnectionError("Server response too large")
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                if line.strip():
                    emit(line.decode("utf-8", errors="replace").strip())
    except OSError as exc:
        if not disconnected.is_set():
            emit(f"Receive failed: {exc}")
    finally:
        disconnected.set()




def display_time():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Connection:
    def __init__(self, args, emit):
        self.args = args
        self.emit = emit
        self.stop = threading.Event()
        self.writer = None
        self.sock = None

    def close(self):
        self.stop.set()
        sock = self.sock
        if sock:
            with suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)

    def send(self, text):
        writer = self.writer
        if not writer:
            raise ConnectionError("Waiting for login")
        data = encode_message(text)
        writer.sendall(data)
        if data.strip() == b"QUIT":
            self.stop.set()

    def run(self, name, password, register):
        retries = 0
        authenticated = False
        while not self.stop.is_set():
            try:
                with connect(self.args, name, password, register) as sock:
                    if self.stop.is_set():
                        return
                    self.sock = sock
                    writer = Outbox(sock)

                    def receive(line):
                        nonlocal authenticated, retries, register
                        if line.startswith("OK Logged in"):
                            authenticated = True
                            register = False
                            retries = 0
                            self.writer = writer
                        elif line.startswith("ERR ") and not self.writer:
                            self.stop.set()
                            sock.shutdown(socket.SHUT_RDWR)
                        elif line == "SYS BYE":
                            self.stop.set()
                        self.emit(line)

                    try:
                        recv_loop(sock, threading.Event(), receive)
                    finally:
                        self.writer = None
                        self.sock = None
                        writer.close()
            except (ssl.SSLError, ValueError, FileNotFoundError) as exc:
                self.emit(str(exc))
                return
            except OSError as exc:
                self.emit(str(exc))
            if self.stop.is_set() or not authenticated or retries >= 4:
                return
            delay = 2 ** retries
            self.emit(f"Reconnecting in {delay}s...")
            self.stop.wait(delay)
            retries += 1
