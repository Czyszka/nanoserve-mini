#!/usr/bin/env python3
"""TCP forwarder 8100 -> LiteLLM for Karotte sandboxes.

Karotte starts task sandboxes on the default docker bridge, which cannot reach
host-published ports (host firewall). This helper sits on both the default
bridge and perliczka_net; sandboxes connect to its bridge address and it relays
to litellm-perliczka:4000 over perliczka_net.

Security: listens ONLY on the container's default-bridge IPv4 address
(172.17.0.0/16), never on 0.0.0.0, and the container publishes no ports.
"""

import asyncio
import fcntl
import ipaddress
import socket
import struct

LISTEN_PORT = 8100
TARGET_HOST = "litellm-perliczka"
TARGET_PORT = 4000
BRIDGE_NET = ipaddress.ip_network("172.17.0.0/16")
_SIOCGIFADDR = 0x8915


def _iface_ipv4(name: str) -> str | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        raw = fcntl.ioctl(
            sock.fileno(),
            _SIOCGIFADDR,
            struct.pack("256s", name.encode()[:15]),
        )
        return socket.inet_ntoa(raw[20:24])
    except OSError:
        return None
    finally:
        sock.close()


def bridge_ipv4() -> str:
    for _, name in socket.if_nameindex():
        ip = _iface_ipv4(name)
        if ip and ipaddress.ip_address(ip) in BRIDGE_NET:
            return ip
    raise SystemExit(f"no default-bridge IPv4 ({BRIDGE_NET}) found")


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        writer.close()


async def handle(
    client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter
) -> None:
    try:
        up_reader, up_writer = await asyncio.open_connection(TARGET_HOST, TARGET_PORT)
    except OSError:
        client_writer.close()
        return
    await asyncio.gather(
        _pipe(client_reader, up_writer),
        _pipe(up_reader, client_writer),
    )


async def main() -> None:
    listen_ip = bridge_ipv4()
    server = await asyncio.start_server(handle, listen_ip, LISTEN_PORT)
    print(
        f"listening on {listen_ip}:{LISTEN_PORT} -> {TARGET_HOST}:{TARGET_PORT}",
        flush=True,
    )
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
