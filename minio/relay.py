#!/usr/bin/env python3
"""TCP relay in front of MinIO that limits the speed of every connection, in each direction.

Usage: relay.py LISTEN_HOST:PORT MINIO_HOST:PORT MIB_PER_SECOND   (0 = no limit)

Stands for remote storage, like hl-eval's netem_remote.sh, but needs no sudo and also covers the
Hydra and OpenWhisk containers. The bytes are passed on unchanged, so the S3 signatures stay valid.
Started by start-minio.sh.
"""
import socket
import sys
import threading
import time

CHUNK = 128 * 1024
# Time lost to a late wake-up that may be made up for, so that the average stays at the limit.
SLACK = 0.005


def address(text):
    host, port = text.rsplit(":", 1)
    return host, int(port)


def copy(source, target, rate):
    ready = 0.0  # when the next chunk may be sent
    try:
        while data := source.recv(CHUNK):
            if rate:
                now = time.monotonic()
                ready = max(ready, now - SLACK) + len(data) / rate
                if ready > now:
                    time.sleep(ready - now)
            target.sendall(data)
        target.shutdown(socket.SHUT_WR)
    except OSError:
        # One side is gone: end the other direction too.
        for s in (source, target):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def serve(client, minio, rate):
    with client:
        try:
            server = socket.create_connection(minio)
        except OSError as e:
            print("MinIO is not reachable:", e, flush=True)
            return
        with server:
            for s in (client, server):
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            download = threading.Thread(target=copy, args=(server, client, rate), daemon=True)
            download.start()
            copy(client, server, rate)
            download.join()


def main():
    listen, minio, rate = address(sys.argv[1]), address(sys.argv[2]), float(sys.argv[3]) * 1024 * 1024
    with socket.create_server(listen, backlog=1024) as listener:
        while True:
            client, _ = listener.accept()
            threading.Thread(target=serve, args=(client, minio, rate), daemon=True).start()


if __name__ == "__main__":
    main()
