"""Small local-network messaging for Cake games. One player hosts, others join."""

import json
import socket

LIMIT = 65536


class CakeNet:
    def __init__(self):
        self.server = None
        self.peers = {}  # socket -> [incoming bytes, outgoing bytes]
        self.inbox = []

    def host(self, port=5050):
        self.close()
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            server.bind(("0.0.0.0", int(port)))
            server.listen(8)
        except OSError:
            server.close()
            return False
        server.setblocking(False)
        self.server = server
        return True

    def join(self, address, port=5050):
        self.close()
        try:
            peer = socket.create_connection((str(address), int(port)), timeout=3)
        except (OSError, UnicodeError):
            return False
        peer.setblocking(False)
        self.peers[peer] = [b"", b""]
        return True

    def send(self, value):
        data = (json.dumps(value) + "\n").encode()
        if len(data) > LIMIT:
            return False
        for buffers in self.peers.values():
            buffers[1] += data
        self._poll()
        return True

    def receive(self):
        self._poll()
        return self.inbox.pop(0) if self.inbox else None

    def connected(self):
        self._poll()
        return self.server is not None or bool(self.peers)

    def players(self):
        self._poll()
        return len(self.peers) + 1 if self.server or self.peers else 0

    def my_ip(self):
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("10.255.255.255", 1))  # sends nothing; picks the LAN adapter
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"
        finally:
            probe.close()

    def close(self):
        for peer in list(self.peers):
            self._drop(peer)
        if self.server:
            self.server.close()
        self.server = None
        self.inbox = []

    def _drop(self, peer):
        self.peers.pop(peer, None)
        peer.close()

    def _poll(self):
        if self.server:
            try:
                peer, _ = self.server.accept()
                peer.setblocking(False)
                self.peers[peer] = [b"", b""]
            except OSError:
                pass
        for peer in list(self.peers):
            if peer not in self.peers:
                continue
            buffers = self.peers[peer]
            try:
                if buffers[1]:
                    buffers[1] = buffers[1][peer.send(buffers[1]):]
                chunk = peer.recv(4096)
                if not chunk:
                    self._drop(peer)
                    continue
                buffers[0] += chunk
            except BlockingIOError:
                pass
            except OSError:
                self._drop(peer)
                continue
            *lines, buffers[0] = buffers[0].split(b"\n")
            if len(buffers[0]) > LIMIT or len(buffers[1]) > LIMIT * 4:
                self._drop(peer)
                continue
            for line in lines:
                try:
                    value = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if len(self.inbox) < 500:
                    self.inbox.append(value)
                if self.server:  # the host passes messages on to everyone else
                    for other, queued in self.peers.items():
                        if other is not peer:
                            queued[1] += line + b"\n"
