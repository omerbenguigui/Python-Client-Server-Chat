# Python Client-Server Chat

[Portfolio](https://omer-benguigui.impressiveoak17.chatgpt.site/#chat) · [עברית](https://omer-benguigui.impressiveoak17.chatgpt.site/he.html#chat) · [Full video · 2:36](https://omer-benguigui.impressiveoak17.chatgpt.site/chat.html) · [Direct MP4](https://raw.githubusercontent.com/omerbenguigui/Python-Client-Server-Chat/main/docs/walkthrough.mp4) · [LinkedIn](https://www.linkedin.com/in/omer-benguigui-04296835a/)

**Python · TCP · TLS · SQLite · Tkinter** &nbsp; [![Build and tests](https://github.com/omerbenguigui/Python-Client-Server-Chat/actions/workflows/tests.yml/badge.svg)](https://github.com/omerbenguigui/Python-Client-Server-Chat/actions/workflows/tests.yml)

Run a group chat from a desktop window or terminal. Start in local guest mode or use TLS for verified server identity, password login and message history.

**[Tests](#tests) · [Broadcast performance](#broadcast-performance)** · Each connection has its own bounded queue. The local benchmark measures delivery across concurrent clients and excludes TLS and network latency.

**[Run locally](#run-locally)** · [TLS setup](#tls-and-accounts) · [Docker](#docker-server) · [Commands](#client-commands) · [Network analysis](docs/network/README.md)

## Demo

**[Watch the full tour · 02:36](https://omer-benguigui.impressiveoak17.chatgpt.site/chat.html)** · [Transcript](docs/walkthrough.md) · [Hebrew subtitles](docs/walkthrough.he.srt) · [Still preview](docs/walkthrough.png)

Watch Alice and Bob exchange messages, lose their connection during a test server restart and recover their conversation. The technical diagrams explain what happens between the two clients.

[![Full Python TCP Chat tour · 2:36](https://raw.githubusercontent.com/omerbenguigui/omerbenguigui/main/previews/Python-Client-Server-Chat.png?v=full156)](https://omer-benguigui.impressiveoak17.chatgpt.site/chat.html)

00:00 Guest and TLS setup · 00:16 Accounts · 00:32 Presence · 00:48 Group and private chat · 01:12 Server internals · 01:36 Reconnection · 01:52 History · 02:08 Docker · 02:16 Sign out

Download the MP4 for chapter navigation, original music and optional Hebrew subtitles in a compatible player. The poster opens the complete 2:36 tour.

## Run locally

Requires **Python 3.10 or newer**. Both programs use only the standard library, so no pip packages are needed.

Both programs default to `127.0.0.1:50000`, so the demo runs on one computer without editing the source code.

Start the server:

```bash
python server.py
```

Open two more terminals and run this in each:

```bash
python client.py
```

Choose a different username for each client, such as `Alice` and `Bob`. Usernames are case-sensitive; commands preserve the recipient's name and message text.

To choose another port, use `python server.py --port 50500` and `python client.py --port 50500`. Use `python client.py --gui` for the desktop window (requires Tkinter). Guest mode is restricted to 127.0.0.1, uses plaintext and has no accounts or history. Never enter passwords in the message field.

## How it works

```text
Client A ---- TCP ----+
                     |
                  Server ---- shared client registry
                     |
Client B ---- TCP ----+
```

Each connection has a reader and a writer. A lock protects the online registry. Each writer has a 64-frame queue. A full queue disconnects the slow reader. Send confirmations mean queued, not read. Messages are UTF-8 text delimited by newlines; receive loops retain incomplete lines between socket reads.

## TLS and accounts

Generate a disposable local certificate with OpenSSL 1.1.1+ in the project directory. Keep the private key on the server. Use fresh filenames to avoid overwriting an existing key.

```bash
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=localhost" -addext "subjectAltName=IP:127.0.0.1,DNS:localhost" -keyout key.pem -out cert.pem
python server.py --cert cert.pem --key key.pem
```

In another terminal, register a new name with a 10–128 character password. Omit `--register` to sign in again. In the GUI use the New account checkbox for registration.

```bash
python client.py --ca cert.pem --register
python client.py --ca cert.pem --gui
```

For LAN use, pass `--host` on both sides and issue a certificate with the actual server IP or DNS name in the subject alternative names. Give clients the public certificate over a trusted channel. Clients verify the certificate and hostname. Remote connections require TLS.

The TLS server accepts `REGISTER name password` or `LOGIN name password`. Passwords are hashed using PBKDF2-HMAC-SHA256 with 600,000 iterations and a random salt per account. SQLite stores accounts and messages in `chat.sqlite3` (override with `--db`). Protect this file. Messages are plaintext on disk and retained until removed by the operator. Every account can see group history. Private history is restricted to sender and recipient through the application.

## Docker server

Use Docker Compose v2. Put the certificate and private key in a dedicated
`tls/` directory under the project. Grant the container user (UID 10001)
read access to the files and traversal access to the directory. On rootless
Docker use the mapped host UID. Keep the key private. The TLS directory is
mounted read-only and excluded from the image.

```bash
docker compose up --build -d
python client.py --gui --ca tls/cert.pem --register
docker compose down
```

Compose publishes port 50000 on loopback only. Accounts and history persist
in the named volume across restarts. Stop any local server on this port first.

## Presence and recovery

- Switch themes in the desktop header. The online list updates on join and leave.
  Typing notices expire after three seconds. Slash commands including private
  messages do not generate group typing notices.
- Live messages show local receipt time. History uses the server's UTC clock.
  Entries created before timestamp support retain their original text.
- After a successful login, both clients retry unexpected disconnects after
  1, 2, 4 and 8 seconds. They keep credentials in memory and log in again
  without repeating registration or replaying queued messages. Authentication
  rejection and certificate validation errors stop recovery.

## Client commands

| Input | Behavior |
| --- | --- |
| `Hello everyone` | Sends a group message, preserving its case |
| `/list` | Lists connected users |
| `/dm Bob Hello` | Sends a direct message to Bob without changing the message case |
| `/history` | Shows the last 20 visible messages in chronological order (TLS accounts only) |
| `/typing` | Announces group typing at most once every two seconds |
| `/quit` | Closes the client |

The guest protocol accepts `LOGIN <name>`, `LIST`, `ALL <message>`, `DM <name> <message>` and `QUIT`. Responses use `SYS`, `OK`, `ERR` and `MSG` prefixes.

Only the command word is case-insensitive. Both receive loops buffer bytes until a complete line arrives, preserving UTF-8 text even when a character is split between socket reads. If the server disconnects while the terminal is waiting for input, press Enter to exit.

## Tests

Run the standard-library test suite with:

```bash
python -m unittest discover -s tests -v
```

Tests cover login, duplicate usernames, group and direct messages, username validation, clean and abrupt disconnections, reconnection, fragmented UTF-8 messages, oversized lines, queue overflow, account persistence and private history filtering. The network suite also checks 32 connected socket pairs, reconnects, login limits and certificate validation (requires the OpenSSL CLI). GitHub Actions runs the suite on Windows and Linux with Python 3.10 and 3.13.

## Broadcast performance

![Broadcast latency by group size](docs/review.png)

Run `python tests/measure_delivery.py` from the repository root on Linux. Each group receives five warm-ups and 50 measured broadcasts. Timing ends when every test client reads the expected message. Local socket pairs exercise server threads and queues. They exclude TCP routing, TLS and network lag.

| Peers | Median (ms) | p95 (ms) |
|---:|---:|---:|
| 2 | 0.079 | 0.177 |
| 8 | 0.305 | 0.518 |
| 16 | 0.722 | 1.044 |
| 32 | 1.291 | 1.822 |

```mermaid
sequenceDiagram
 participant A as Sender
 participant S as Server
 participant Q as Recipient queue
 participant B as Recipient
 A->>S: Authenticated group message
 S->>Q: Enqueue for each connected member
 Q->>B: Writer delivers message
```

## Repository contents

[Original desktop recording](docs/demo.mp4) · [Project report](docs/tcp-chat-project-report.md)

| File | Purpose |
| --- | --- |
| [server.py](server.py) | Connection handling, user registry and message routing |
| [connection.py](connection.py) | TLS transport, protocol framing and reconnect logic |
| [gui.py](gui.py) | Desktop interface and presence indicators |
| [protection.py](protection.py) | Login throttling |
| [storage.py](storage.py) | SQLite accounts and history |
| [outbox.py](outbox.py) | Bounded writer queues |
| [client.py](client.py) | Terminal input and background receive loop |
| [Project report](docs/tcp-chat-project-report.md) | Read the original Hebrew report in the browser |
| [Network analysis](docs/network/README.md) | Worksheet previews and CSV tables that open on GitHub |
| [Word report](docs/tcp-chat-project-report.docx) | Report with neutral example usernames |
| [Packet capture](docs/network/server-traffic-capture.pcapng) | Original capture for Wireshark |
| [Traffic analysis workbook](docs/network/traffic-analysis.xlsx) | Excel workbook with HTTP message examples |
| [Traffic data workbook](docs/network/traffic-data.xlsx) | Original Excel workbook with TCP packet data |

The report and worksheet previews need no download. Word and Excel versions are also available; the packet capture requires a tool such as Wireshark. These materials are not application dependencies.

## Limits

Each command is limited to 4096 UTF-8 bytes including the command and excluding the newline. Oversized frames close the connection. The server counts failed and pending credential checks against a rolling limit
of five per minute for each IP and each account. Successful checks release
their slots. Limits are in memory and reset on restart. Shared IPs can affect
each other. Registration is open and there is no automatic retention policy. Keep it on a trusted network. The original report and traffic captures describe the earlier plaintext protocol.

---

[More projects by Omer Benguigui](https://github.com/omerbenguigui)
