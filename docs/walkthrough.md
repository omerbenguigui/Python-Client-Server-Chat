# Python-Client-Server-Chat walkthrough

[Return to the project](../README.md) · [Video](walkthrough.mp4) · [Hebrew subtitles](walkthrough.he.srt)

## 00:00 · Open a room

Use three local terminals. Start the server first, then join with two names. Guest chat runs on loopback without saved history.

    python server.py
    python client.py
    python client.py

## 00:08 · Switch to TLS

Use the certificate setup in the README. Clients verify the server name and certificate. Only the server needs the private key.

    python server.py --cert cert.pem --key key.pem
    python client.py --gui --ca cert.pem

## 00:16 · Create a profile

Choose New account once. Enter a unique name and a password of 10 to 128 characters, then select Connect.

## 00:24 · Who is here?

Alice joins first. Bob appears as soon as his session connects. The header tracks who is online.

## 00:32 · Change the view

Switch to dark mode. Click Online or enter /list to request the current list of names.

## 00:40 · Before a message

Bob starts writing. Alice sees a typing notice for three seconds. Private commands skip this announcement.

## 00:48 · Talk to the room

Press Enter or Send to share a message with the group. Alice replies and both clients see the conversation.

## 00:56 · Go private

Bob sends /dm Alice followed by a question. Alice replies with /dm Bob. The other users in the room cannot see the exchange.

## 01:04 · Use the terminal

The desktop and terminal share a server. Keep the recipient’s capitalization exactly as it appears in the online list.

    /list      online names
    /typing    typing notice
    /dm Bob    add your message
    /history   recent messages
    /quit      leave the room

## 01:12 · Route a message

A shared registry maps names to connections. A group message goes to the room. A direct message targets one recipient.

    Alice    →    TCP server
    Server   →    Bob
    Server   →    Alice
    Server   →    other members

## 01:20 · Rebuild the line

TCP can split a message anywhere. The receiver waits for a newline before decoding the complete UTF-8 text.

    Read 1    ALL Good
    Read 2     morning + newline
    Output    Good morning

## 01:28 · Handle a delay

Each client has a separate writer. A full queue disconnects a slow reader. A send confirmation means the message was queued.

    Reader   →   command handler
    Queue    →   up to 64 frames
    Writer   →   client socket

## 01:36 · A connection drops

We stopped the test server during the chat. Both clients keep their credentials in memory while they retry.

## 01:44 · Return to the room

Retries wait 1, 2, 4 and 8 seconds. The restarted server accepts both logins. Unsent messages stay unsent.

## 01:52 · Check history

Select History for the last 20 messages visible to your account. The server records UTC times. Live chat shows local time.

## 02:00 · Protect the file

TLS protects traffic in transit. SQLite stores readable message text, so restrict access to the database and its backups.

    Accounts    salted password hashes
    Room        shared group history
    Direct      sender and recipient

## 02:08 · Run with Docker

Mount the TLS files read-only. Compose exposes port 50000 on loopback. A named volume keeps accounts and history.

    docker compose up --build -d
    python client.py --gui --ca tls/cert.pem
    docker compose down

## 02:16 · Leave the room

Bob types /quit. Alice sees the departure and the online list updates. To return, sign in with New account unchecked.

## 02:24 · Broadcast latency

Time until every peer received the message. Bars show p95 in milliseconds. This test excludes TLS and network delay.
