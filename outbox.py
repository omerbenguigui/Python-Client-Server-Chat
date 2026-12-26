"""One bounded FIFO and one writer per connection."""
import queue
import socket
import threading
from contextlib import suppress


class Outbox:
    def __init__(self, sock):
        self.sock = sock
        self.pending = queue.Queue(64)
        self.stopped = threading.Event()
        self.writer = threading.Thread(target=self.write, daemon=True)
        self.writer.start()

    def abort(self):
        self.stopped.set()
        with suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)

    def sendall(self, data):
        if self.stopped.is_set():
            raise ConnectionError("Closed")
        try:
            self.pending.put_nowait(data)
        except queue.Full:
            self.abort()
            raise ConnectionError("Slow reader") from None

    def write(self):
        try:
            while not self.stopped.is_set():
                data = self.pending.get()
                if data is None:
                    return
                self.sock.sendall(data)
        except OSError:
            self.abort()

    def close(self):
        try:
            self.pending.put_nowait(None)
        except queue.Full:
            self.abort()
        self.writer.join(1)
        if self.writer.is_alive():
            self.abort()
        self.sock.close()
