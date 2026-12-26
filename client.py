"""Terminal client for the newline-delimited TCP chat protocol."""

import argparse
import threading
import getpass

from connection import (Connection, PORT, SERVER_IP, connect, display_time,
                        encode_message, recv_loop)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host", default=SERVER_IP, help="Server address (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--port", type=int, default=PORT, help="Server port (default: 50000)"
    )
    parser.add_argument("--ca", help="Trusted server certificate or CA file")
    parser.add_argument("--register", action="store_true")
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    if args.register and not args.ca:
        parser.error("--register requires --ca")
    if args.gui:
        from gui import run
        run(args)
        return
    def emit(line):
        print(f"[{display_time()}] {line}" if line.startswith("MSG ") else line)

    session = Connection(args, emit)
    try:
        username = input("Enter username: ").strip()
        password = getpass.getpass("Password: ") if args.ca else ""
        def network():
            session.run(username, password, args.register)
            print("[Press Enter to exit]")

        worker = threading.Thread(target=network, daemon=True)
        worker.start()
        while worker.is_alive():
            msg = input()
            if not worker.is_alive():
                break
            if msg:
                try:
                    session.send(msg)
                    if session.stop.is_set():
                        worker.join(2)
                        break
                except (ValueError, OSError) as exc:
                    print(exc)
    except (KeyboardInterrupt, EOFError):
        print("Closing chat.")
    finally:
        session.close()


if __name__ == "__main__":
    main()
