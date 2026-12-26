FROM python:3.13-slim
WORKDIR /app
COPY --chmod=444 server.py storage.py outbox.py protection.py ./
RUN mkdir /data && chown 10001:10001 /data
USER 10001:10001
EXPOSE 50000
CMD ["python","-Bu","server.py","--host","0.0.0.0","--cert","/tls/cert.pem","--key","/tls/key.pem","--db","/data/chat.sqlite3"]
