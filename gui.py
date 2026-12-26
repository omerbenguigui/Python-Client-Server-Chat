"""Desktop chat. Only the Tk event loop touches widgets."""
import queue
import time
import threading
import tkinter as tk

from tkinter.scrolledtext import ScrolledText

from connection import Connection, display_time

NAVY = "#14243a"
TEAL = "#00786e"
PAPER = "#f2f6fa"


class Chat:
    def __init__(self, root, args):
        self.root, self.args = root, args
        self.events = queue.Queue(256)
        self.session = None
        self.dark = False
        self.typing_until = 0
        self.last_notice = -float("inf")
        root.title("Relay  /  Python Chat")
        root.geometry("820x570")
        root.configure(bg=PAPER)
        root.protocol("WM_DELETE_WINDOW", self.close)
        header = tk.Frame(root, bg=NAVY)
        header.pack(fill="x")
        tk.Label(header, text="Relay   /   Team chat", font=("Arial", 17, "bold"),
                 fg="white", bg=NAVY).pack(side="left", padx=22, pady=16)
        self.theme = self.button(header, "Dark mode", self.toggle)
        mode = "TLS   |   Accounts" if args.ca else "Local   |   Guest"
        tk.Label(header, text=mode, fg="#81e5cf", bg=NAVY).pack(side="right", padx=22)
        login = self.row()
        tk.Label(login, text="Name", bg=PAPER).pack(side="left")
        self.name = self.entry(login, 14)
        self.password = None
        self.register = tk.BooleanVar(value=args.register)
        if args.ca:
            tk.Label(login, text="Password", bg=PAPER).pack(side="left")
            self.password = self.entry(login, 14, show="*")
            tk.Checkbutton(login, text="New account", variable=self.register,
                           bg=PAPER).pack(side="left")
        self.join = self.button(login, "Connect", self.start)
        tools = self.row()
        self.online = tk.Label(tools, text="Offline", fg=TEAL, bg=PAPER)
        self.online.pack(side="left")
        if args.ca:
            self.button(tools, "History", lambda: self.send("/history"))
        self.button(tools, "Online", lambda: self.send("/list"))
        compose = self.row("bottom")
        self.button(compose, "Send", self.submit)
        self.message = self.entry(compose, 36)
        self.message.pack_configure(fill="x", expand=True)
        self.typing = tk.Label(root, text="", bg=PAPER, fg=TEAL, anchor="w")
        self.typing.pack(side="bottom", fill="x", padx=24)
        self.message.bind("<KeyRelease>", self.notify)
        self.message.bind("<Return>", lambda _: self.submit())
        self.log = ScrolledText(root, bg="white", fg=NAVY, relief="flat",
                                font=("Arial", 12), padx=16, pady=12, wrap="word",
                                state="disabled", spacing3=9)
        self.log.pack(fill="both", expand=True, padx=22)
        self.log.tag_config("private", foreground="#7443ad")
        self.log.tag_config("info", foreground=TEAL)
        self.show("Type a group message or use /dm Name message.", "info")
        self.poll()

    def row(self, side="top"):
        row = tk.Frame(self.root, bg=PAPER)
        row.pack(side=side, fill="x", padx=22, pady=10)
        return row

    def entry(self, parent, width, **kwargs):
        field = tk.Entry(parent, font=("Arial", 12), width=width, relief="flat", **kwargs)
        field.pack(side="left", padx=6, ipady=7)
        return field

    def button(self, parent, text, command):
        button = tk.Button(parent, text=text, command=command, bg=TEAL, fg="white",
                           relief="flat", padx=12, pady=5)
        button.pack(side="right", padx=3)
        return button

    def show(self, text, tag=""):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def start(self):
        password = self.password.get() if self.password else ""
        if self.password:
            self.password.delete(0, "end")
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.session = Connection(self.args, self.events.put)
        self.join.configure(state="disabled", text="Connecting...")
        self.message.focus_set()
        threading.Thread(target=self.network, daemon=True,
                         args=(self.name.get(), password, self.register.get())).start()

    def network(self, name, password, register):
        try:
            self.session.run(name, password, register)
        finally:
            self.events.put(None)

    def notify(self, event):
        text = self.message.get()
        now = time.monotonic()
        if (self.session and self.session.writer and text and
                not text.startswith("/") and now - self.last_notice >= 2):
            self.last_notice = now
            self.send("/typing")

    def toggle(self):
        self.dark = not self.dark
        self.theme.configure(text="Light mode" if self.dark else "Dark mode")
        paper, ink, field, accent = (("#101827", "#eef4ff", "#1e2c41", "#62e3ca")
                                    if self.dark else (PAPER, NAVY, "white", TEAL))

        def style(widget):
            if isinstance(widget, tk.Button):
                widget.configure(activebackground="#00554e", activeforeground="white")
            elif isinstance(widget, (tk.Entry, tk.Text)):
                widget.configure(bg=field, fg=ink, insertbackground=ink)
            elif isinstance(widget, tk.Checkbutton):
                widget.configure(bg=paper, fg=ink, selectcolor=field,
                                 activebackground=paper, activeforeground=ink)
            elif isinstance(widget, tk.Label):
                if widget.cget("bg") != NAVY:
                    widget.configure(bg=paper, fg=accent if widget in
                                     (self.online, self.typing) else ink)
            elif isinstance(widget, (tk.Tk, tk.Frame)) and widget.cget("bg") != NAVY:
                widget.configure(bg=paper)
            for child in widget.winfo_children():
                style(child)

        style(self.root)
        self.log.tag_config("info", foreground=accent)
        self.log.tag_config("private", foreground="#d5adff" if self.dark else "#7443ad")

    def submit(self):
        text = self.message.get()
        if text and self.send(text):
            self.message.delete(0, "end")

    def send(self, text):
        if not self.session:
            self.show("Connect first.", "info")
            return False
        try:
            self.session.send(text)
            return True
        except (ValueError, OSError) as exc:
            self.show(str(exc) or "Send queue full")
            return False

    def poll(self):
        for _ in range(50):
            try:
                line = self.events.get_nowait()
            except queue.Empty:
                break
            if line is None:
                self.session = None
                self.online.configure(text="Offline")
                self.join.configure(state="normal", text="Connect")
            elif line.startswith("OK Logged in"):
                self.join.configure(text="Connected")
                self.show(line, "info")
            elif line.startswith("SYS TYPING "):
                self.typing.configure(text=line[11:] + " is typing...")
                self.typing_until = time.monotonic() + 3
            elif line.startswith("Reconnecting"):
                self.online.configure(text=line)
                self.join.configure(text="Retrying")
            elif line.startswith("SYS ONLINE "):
                self.online.configure(text="Online    " + line[11:])
            elif line.startswith("MSG GROUP "):
                self.show(f"{display_time()}    {line[10:].replace(' ', ':  ', 1)}")
            elif line.startswith("MSG DM "):
                self.show(f"{display_time()}    Private   /   {line[7:]}", "private")
            elif line.startswith("HIST "):
                self.show(line[5:], "private" if "] DM " in line else "")
            elif line.startswith(("SYS USER_JOINED ", "SYS USER_LEFT ")):
                self.show(line.split()[-1] + (" joined" if "USER_JOINED" in line else " left"), "info")
            elif not line.startswith(("SYS WELCOME", "SYS TIP", "SYS PROTOCOL", "SYS END_HISTORY")):
                self.show(line, "info")
        if self.typing_until and time.monotonic() >= self.typing_until:
            self.typing.configure(text="")
            self.typing_until = 0
        self.root.after(40, self.poll)

    def close(self):
        if self.session:
            self.session.close()
        self.root.destroy()


def run(args):
    root = tk.Tk()
    Chat(root, args)
    root.mainloop()
