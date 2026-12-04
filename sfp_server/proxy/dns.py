"""Lightweight pure-Python asyncio DNS server for routing game domains to this server.

Why DNS (or /etc/hosts) is needed on iOS alongside the Wi-Fi proxy:
- EA Nimble / Synergy uses `NSURLConnection` / `NSURLSession`, which honors iOS
  Wi-Fi HTTP Proxy settings.
- Cloudcell (`CC_AppleHttpRequestWorker_Class` in SIMS3_UNIVERSAL v5.26.1) uses
  raw `CFReadStreamCreateForHTTPRequest` without `CFNetworkCopySystemProxySettings`,
  so it bypasses iOS Wi-Fi HTTP Proxy settings and connects directly to DNS A records.

Pointing iOS Wi-Fi DNS at this server (running on `<lan_ip>:53`, while the server
listens on ports `80` and `443`) routes BOTH Synergy AND Cloudcell/CDN traffic cleanly
while transparently forwarding all non-game domains to an upstream resolver.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import struct

from sfp_server.proxy.gateway import is_game_domain

logger = logging.getLogger("sfp.dns")

QTYPE_A = 1
QTYPE_AAAA = 28
QTYPE_ANY = 255


def parse_dns_question(packet: bytes) -> tuple[int, int, str, int, int, int] | None:
    """Parse DNS header and first question.

    Returns `(tx_id, flags, qname, qtype, qclass, question_end_offset)` or `None`.
    """
    if len(packet) < 12:
        return None
    tx_id, flags, qdcount, _ancount, _nscount, _arcount = struct.unpack_from("!6H", packet, 0)
    # Ignore DNS responses (QR=1) and non-standard opcodes to avoid reflection loops
    if (flags & 0xF800) != 0 or qdcount < 1:
        return None

    labels: list[str] = []
    pos = 12
    while pos < len(packet):
        length = packet[pos]
        pos += 1
        if length == 0:
            break
        if length & 0xC0:
            # Compression pointers should not appear in the first question
            return None
        if pos + length > len(packet):
            return None
        labels.append(packet[pos : pos + length].decode("ascii", errors="replace"))
        pos += length
    else:
        return None

    if pos + 4 > len(packet):
        return None
    qtype, qclass = struct.unpack_from("!HH", packet, pos)
    qname = ".".join(labels).lower().rstrip(".")
    return tx_id, flags, qname, qtype, qclass, pos + 4


def build_dns_a_response(
    packet: bytes,
    *,
    tx_id: int,
    req_flags: int,
    qtype: int,
    q_end: int,
    target_ip: str | bytes,
    ttl: int = 60,
) -> bytes:
    """Build an RFC 1035 DNS response pointing to `target_ip` (or empty NOERROR for AAAA)."""
    rd = req_flags & 0x0100
    resp_flags = 0x8080 | rd  # QR=1, RA=1, RCODE=0, preserve RD
    question = packet[12:q_end]

    if qtype in (QTYPE_A, QTYPE_ANY):
        ip_bytes = (
            target_ip
            if isinstance(target_ip, (bytes, bytearray))
            else ipaddress.IPv4Address(target_ip).packed
        )
        header = struct.pack("!6H", tx_id, resp_flags, 1, 1, 0, 0)
        answer = struct.pack("!HHHIH", 0xC00C, QTYPE_A, 1, ttl, 4) + bytes(ip_bytes)
        return header + question + answer

    # NOERROR empty answer for AAAA / HTTPS / etc. so iOS immediately falls back to IPv4 A
    header = struct.pack("!6H", tx_id, resp_flags, 1, 0, 0, 0)
    return header + question


def _build_servfail(packet: bytes, *, tx_id: int, req_flags: int, q_end: int) -> bytes:
    rd = req_flags & 0x0100
    resp_flags = 0x8082 | rd  # QR=1, RA=1, RCODE=2 (SERVFAIL)
    return struct.pack("!6H", tx_id, resp_flags, 1, 0, 0, 0) + packet[12:q_end]


class _UpstreamClientProtocol(asyncio.DatagramProtocol):
    def __init__(self, future: asyncio.Future[bytes]) -> None:
        self._future = future

    def datagram_received(self, data: bytes, addr) -> None:
        if not self._future.done():
            self._future.set_result(data)

    def error_received(self, exc: Exception) -> None:
        if not self._future.done():
            self._future.set_exception(exc)


async def _forward_udp_dns(
    query: bytes,
    upstream_host: str,
    upstream_port: int = 53,
    timeout: float = 3.0,
) -> bytes | None:
    loop = asyncio.get_running_loop()
    fut: asyncio.Future[bytes] = loop.create_future()
    transport: asyncio.DatagramTransport | None = None
    try:
        t, _ = await loop.create_datagram_endpoint(
            lambda: _UpstreamClientProtocol(fut),
            remote_addr=(upstream_host, upstream_port),
        )
        transport = t  # type: ignore[assignment]
        transport.sendto(query)
        return await asyncio.wait_for(fut, timeout=timeout)
    except (asyncio.TimeoutError, OSError):
        return None
    finally:
        if transport is not None:
            transport.close()


class _GameDnsProtocol(asyncio.DatagramProtocol):
    def __init__(
        self,
        *,
        target_ip: str,
        target_ip_bytes: bytes,
        upstream_host: str,
        upstream_port: int,
    ) -> None:
        self.target_ip = target_ip
        self.target_ip_bytes = target_ip_bytes
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port
        self.transport: asyncio.DatagramTransport | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._sem = asyncio.Semaphore(64)

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        assert isinstance(transport, asyncio.DatagramTransport)
        self.transport = transport

    def connection_lost(self, exc: Exception | None) -> None:
        self.transport = None
        for task in list(self._tasks):
            task.cancel()

    def error_received(self, exc: Exception) -> None:
        logger.debug("DNS socket error: %s", exc)

    def _safe_sendto(self, payload: bytes, addr) -> None:
        if self.transport is None:
            return
        try:
            self.transport.sendto(payload, addr)
        except OSError as exc:
            logger.debug("DNS sendto failed for %s: %s", addr, exc)

    def datagram_received(self, data: bytes, addr) -> None:
        parsed = parse_dns_question(data)
        if parsed is None:
            return
        tx_id, flags, qname, qtype, _qclass, q_end = parsed

        if is_game_domain(qname):
            logger.info("DNS INTERCEPT %s (type=%d) -> %s", qname, qtype, self.target_ip)
            resp = build_dns_a_response(
                data,
                tx_id=tx_id,
                req_flags=flags,
                qtype=qtype,
                q_end=q_end,
                target_ip=self.target_ip_bytes,
            )
            self._safe_sendto(resp, addr)
            return

        if len(self._tasks) >= 128:
            self._safe_sendto(_build_servfail(data, tx_id=tx_id, req_flags=flags, q_end=q_end), addr)
            return

        task = asyncio.create_task(self._relay_upstream(data, addr, qname, tx_id, flags, q_end))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _relay_upstream(
        self, data: bytes, addr, qname: str, tx_id: int, flags: int, q_end: int
    ) -> None:
        async with self._sem:
            reply = await _forward_udp_dns(data, self.upstream_host, self.upstream_port)
        if reply is not None:
            self._safe_sendto(reply, addr)
        else:
            logger.debug("DNS upstream timeout/error for %s", qname)
            self._safe_sendto(_build_servfail(data, tx_id=tx_id, req_flags=flags, q_end=q_end), addr)


class GameDnsServer:
    """Asyncio UDP DNS server hijacking only Sims FreePlay game domains to `target_ip`."""

    def __init__(
        self,
        *,
        bind_host: str,
        bind_port: int = 53,
        target_ip: str,
        upstream_host: str = "1.1.1.1",
        upstream_port: int = 53,
    ) -> None:
        self.bind_host = bind_host
        self.bind_port = bind_port
        self.target_ip = str(ipaddress.IPv4Address(target_ip))
        self.target_ip_bytes = ipaddress.IPv4Address(self.target_ip).packed
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port
        self._transport: asyncio.DatagramTransport | None = None

    async def start(self) -> int:
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: _GameDnsProtocol(
                target_ip=self.target_ip,
                target_ip_bytes=self.target_ip_bytes,
                upstream_host=self.upstream_host,
                upstream_port=self.upstream_port,
            ),
            local_addr=(self.bind_host, self.bind_port),
        )
        assert isinstance(transport, asyncio.DatagramTransport)
        self._transport = transport
        actual_port = int(transport.get_extra_info("sockname")[1])
        logger.info(
            "DNS Server listening on %s:%d -> game domains=%s (upstream=%s:%d)",
            self.bind_host,
            actual_port,
            self.target_ip,
            self.upstream_host,
            self.upstream_port,
        )
        return actual_port

    async def stop(self) -> None:
        if self._transport is not None:
            self._transport.close()
            self._transport = None
