"""Threaded TCP chat server for local and explicitly configured LAN demos."""

import argparse
import logging
import socket
import threading
import sqlite3
import ssl

import time
import storage
from protection import LoginLimit

login_limit = LoginLimit()
from outbox import Outbox

HOST = "127.0.0.1"
PORT = 50000
logger = logging.getLogger(__name__)

# Active clients: username -> outbox
clients = {}
clients_lock = threading.Lock()


def safe_send(sock: Outbox, text: str) -> bool:
    """Return whether the frame was queued."""
    try:
        sock.sendall(text.encode("utf-8"))
        return True
    except OSError:
        return False


def send_to_user(username: str, text: str) -> bool:
    with clients_lock:
        sock = clients.get(username)
    if not sock:
        return False
    return safe_send(sock, text)


def broadcast(text: str, exclude: str | None = None) -> None:
    """Send to everyone, optionally excluding a username."""
    with clients_lock:
        items = list(clients.items())

    for name, sock in items:
        if name != exclude:
            safe_send(sock, text)


def build_user_list() -> str:
    with clients_lock:
        names = sorted(clients.keys(), key=lambda s: s.lower())
    return ", ".join(names) if names else "None"


def cleanup_user(username: str, conn: Outbox) -> None:
    with clients_lock:
        registered = clients.get(username) is conn
        if registered:
            del clients[username]
    conn.close()
    if registered:
        broadcast(f"SYS USER_LEFT {username}\n")
        broadcast(f"SYS ONLINE {build_user_list()}\n")


def handle_client(sock, addr, context=None, database=None):
    db = None
    try:
        sock.settimeout(60)
        if context:
            sock = context.wrap_socket(sock, server_side=True)
            db = sqlite3.connect(database)
        session(sock, addr, db)
    except (OSError, sqlite3.Error) as exc:
        logger.info("Session ended: %s", exc)
    finally:
        if db is not None:
            db.close()
        sock.close()


def session(sock, addr, db):
    conn = Outbox(sock)
    username = None
    last_typing = -float("inf")
    try:
        login = "LOGIN/REGISTER <name> <password>" if db else "LOGIN <name>"

        safe_send(conn, "SYS WELCOME\n")
        safe_send(
            conn,
            f"SYS PROTOCOL Commands: {login} | LIST | ALL <msg> | DM <name> <msg> | QUIT\n",
        )
        safe_send(
            conn, "SYS TIP In client you can type: /all hi, /dm Bob hi, /list, /quit\n"
        )

        buffer = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buffer += chunk

            while True:
                if len(buffer.partition(b"\n")[0]) > 4096:
                    safe_send(conn, "ERR Line exceeds 4096 bytes\n")
                    return
                if b"\n" not in buffer:
                    break
                raw_line, buffer = buffer.split(b"\n", 1)
                try:
                    line = raw_line.decode().rstrip("\r")
                except UnicodeDecodeError:
                    safe_send(conn, "ERR Invalid UTF-8\n")
                    return
                if not line.isprintable():
                    safe_send(conn, "ERR Invalid characters\n")
                    continue
                if not line:
                    continue

                parts = line.split(" ", 2)
                cmd = parts[0].upper()

                if cmd == "LOGIN" or (db and cmd == "REGISTER"):
                    if username is not None:
                        safe_send(conn, "ERR Already logged in\n")
                        continue
                    if len(parts) != (3 if db else 2):
                        safe_send(conn, f"ERR Usage: {login}\n")
                        continue

                    requested = parts[1].strip()
                    if (
                        not requested
                        or len(requested) > 20
                        or any(c.isspace() for c in requested)
                    ):
                        safe_send(
                            conn, "ERR Invalid username (1-20 chars, no spaces)\n"
                        )
                        continue

                    if db:
                        password = parts[2]
                        if not 10 <= len(password) <= 128:
                            safe_send(conn, "ERR Password must be 10-128 characters\n")
                            continue
                        result = login_limit.check(
                            addr[0], requested,
                            lambda: storage.authenticate(db, requested, password, cmd == "REGISTER")
                        )
                        if result is None:
                            safe_send(conn, "ERR Too many attempts. Retry in 60 seconds\n")
                            return
                        if not result:
                            safe_send(conn, "ERR Authentication failed\n")
                            return

                    with clients_lock:
                        if requested in clients:
                            safe_send(conn, "ERR Username taken\n")
                            continue
                        clients[requested] = conn
                        username = requested

                    sock.settimeout(None)  # after login, no timeout
                    safe_send(conn, f"OK Logged in as {username}\n")
                    broadcast(f"SYS USER_JOINED {username}\n")
                    broadcast(f"SYS ONLINE {build_user_list()}\n")
                    continue

                # All other commands require login
                if username is None:
                    safe_send(conn, "ERR Please LOGIN first\n")
                    continue

                if cmd == "TYPING":
                    now = time.monotonic()
                    if now - last_typing >= 2:
                        last_typing = now
                        broadcast(f"SYS TYPING {username}\n", exclude=username)

                elif cmd == "HISTORY" and db:
                    for entry in storage.history(db, username):
                        safe_send(conn, entry)
                    safe_send(conn, "SYS END_HISTORY\n")

                elif cmd == "LIST":
                    safe_send(conn, f"SYS ONLINE {build_user_list()}\n")

                elif cmd == "ALL":
                    if len(parts) < 2:
                        safe_send(conn, "ERR Usage: ALL <message>\n")
                        continue
                    msg = line[len("ALL ") :].strip()
                    if not msg:
                        safe_send(conn, "ERR Empty message\n")
                        continue
                    if db:
                        storage.save(db, username, None, msg)
                    broadcast(f"MSG GROUP {username} {msg}\n")

                elif cmd == "DM":
                    # DM <name> <message>
                    if len(parts) < 3:
                        safe_send(conn, "ERR Usage: DM <name> <message>\n")
                        continue
                    target = parts[1].strip()
                    msg = parts[2].strip()
                    if not msg:
                        safe_send(conn, "ERR Empty message\n")
                        continue

                    if target == username:
                        safe_send(conn, "ERR Cannot DM yourself\n")
                        continue

                    if send_to_user(target, f"MSG DM {username} {msg}\n"):
                        if db:
                            storage.save(db, username, target, msg)
                        safe_send(conn, f"OK Sent to {target}\n")
                    else:
                        safe_send(conn, f"ERR User not found: {target}\n")

                elif cmd == "QUIT":
                    safe_send(conn, "SYS BYE\n")
                    return

                else:
                    safe_send(conn, "ERR Unknown command. Use LIST | ALL | DM | QUIT\n")

    except OSError as exc:
        logger.info("Connection %s closed: %s", addr, exc)
    finally:
        if username is not None:
            cleanup_user(username, conn)
        else:
            try:
                conn.close()
            except OSError:
                pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host", default=HOST, help="Bind address (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--port", type=int, default=PORT, help="Listen port (default: 50000)"
    )
    parser.add_argument("--cert")
    parser.add_argument("--key")
    parser.add_argument("--db", default="chat.sqlite3")
    args = parser.parse_args()
    context = None
    if args.cert and args.key:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(args.cert, args.key)
        storage.initialize(args.db)
    elif args.cert or args.key or args.host != HOST:
        parser.error("Provide --cert and --key for TLS or use local guest mode")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((args.host, args.port))
    server_socket.listen(10)

    print("======================================")
    print(f" SERVER RUNNING ON {args.host}:{args.port}")
    print("======================================")

    try:
        while True:
            conn, addr = server_socket.accept()
            t = threading.Thread(target=handle_client, args=(conn, addr, context, args.db), daemon=True)
            t.start()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server_socket.close()


if __name__ == "__main__":
    main()
