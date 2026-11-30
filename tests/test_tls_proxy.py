"""Tests for CertificateAuthority, iOS mobileconfig, MITM proxy, and SNI HTTPS gateway."""

from __future__ import annotations

import asyncio
import datetime as dt
import ipaddress
import json
import plistlib
import socket
import ssl
from pathlib import Path

import httpx
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import padding

from sfp_server.app import create_app
from sfp_server.config import ServerSettings
from sfp_server.proxy.dns import GameDnsServer, QTYPE_A, QTYPE_AAAA
from sfp_server.proxy.gateway import MitmProxyServer, SniHttpsGateway, is_game_domain
from sfp_server.tls.ca import CertificateAuthority, build_ios_mobileconfig


def test_ca_and_leaf_cert_generation(tmp_path: Path) -> None:
    ca = CertificateAuthority(tmp_path / "certs")
    ca_cert_path, ca_key_path = ca.ensure_ca()
    assert ca_cert_path.is_file() and ca_key_path.is_file()
    fp1 = ca.ca_fingerprint_sha256()

    # Reload from disk preserves exact same CA keypair
    ca2 = CertificateAuthority(tmp_path / "certs")
    ca2.ensure_ca()
    assert ca2.ca_fingerprint_sha256() == fp1

    # Mint DNS leaf cert
    leaf_path, leaf_key_path = ca2.ensure_leaf_cert("0036-connect.cloudcell.com")
    assert leaf_path.is_file() and leaf_key_path.is_file()

    ca_cert = x509.load_pem_x509_certificate(ca_cert_path.read_bytes())
    leaf_cert = x509.load_pem_x509_certificate(leaf_path.read_bytes())
    assert leaf_cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca is False
    san = leaf_cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert san.get_values_for_type(x509.DNSName) == ["0036-connect.cloudcell.com"]

    # Validity satisfies iOS 13+ <= 398-day requirement (we use not_before=-1d, not_after=+397d)
    validity_days = (leaf_cert.not_valid_after_utc - leaf_cert.not_valid_before_utc) / dt.timedelta(days=1)
    assert validity_days <= 398.1

    # Verify cryptographic signature by Root CA
    ca_cert.public_key().verify(
        leaf_cert.signature,
        leaf_cert.tbs_certificate_bytes,
        padding.PKCS1v15(),
        leaf_cert.signature_hash_algorithm,
    )

    # Mint IP leaf cert
    ip_leaf_path, _ = ca2.ensure_leaf_cert("192.168.1.42")
    ip_cert = x509.load_pem_x509_certificate(ip_leaf_path.read_bytes())
    ip_san = ip_cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert ip_san.get_values_for_type(x509.IPAddress) == [ipaddress.IPv4Address("192.168.1.42")]

    # iOS .mobileconfig plist check
    profile_xml = build_ios_mobileconfig(ca_der=ca2.ca_cert_der())
    parsed = plistlib.loads(profile_xml)
    assert parsed["PayloadType"] == "Configuration"
    assert parsed["PayloadContent"][0]["PayloadContent"] == ca2.ca_cert_der()


def test_is_game_domain() -> None:
    assert is_game_domain("0036-connect.cloudcell.com")
    assert is_game_domain("syn-dir.sn.eamobile.com:443")
    assert is_game_domain("cdn.skum.eamobile.com")
    assert is_game_domain("www.firemonkeys.com.au")
    assert is_game_domain("ping1.tnt-ea.com")
    assert is_game_domain("draper.popcap.com")
    assert is_game_domain("custom.cloudcell.com")

    assert not is_game_domain("example.com")
    assert not is_game_domain("apple.com")
    assert not is_game_domain("evil-cloudcell.com")


def test_live_mitm_proxy_and_sni_gateway(tmp_path: Path) -> None:
    async def _run() -> None:
        cfg = ServerSettings(
            routing_mode="multi_domain",
            data_dir=tmp_path / "data",
            assets_dir=tmp_path / "assets",
            certs_dir=tmp_path / "certs",
            tls_profile="modern",
        )
        app = create_app(cfg)
        ca = CertificateAuthority(cfg.certs_dir)
        ca.ensure_ca()

        # Bind ephemeral loopback socket for uvicorn backend
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 0))
        backend_port = sock.getsockname()[1]

        uv_config = uvicorn.Config(app, host="127.0.0.1", port=backend_port, log_level="warning")
        uv_server = uvicorn.Server(uv_config)
        uv_task = asyncio.create_task(uv_server.serve(sockets=[sock]))

        # Wait until backend accepts connections
        for _ in range(100):
            if uv_server.started:
                break
            await asyncio.sleep(0.05)
        assert uv_server.started

        proxy = MitmProxyServer(
            bind_host="127.0.0.1",
            bind_port=0,
            backend_host="127.0.0.1",
            backend_port=backend_port,
            ca=ca,
            tls_profile="modern",
            passthrough_unknown=False,
        )
        sni_gw = SniHttpsGateway(
            bind_host="127.0.0.1",
            bind_port=0,
            backend_host="127.0.0.1",
            backend_port=backend_port,
            ca=ca,
            tls_profile="modern",
        )

        proxy_port = await proxy.start()
        sni_port = await sni_gw.start()

        try:
            client_ssl = ssl.create_default_context(cafile=str(ca.ca_cert_path))
            proxy_url = f"http://127.0.0.1:{proxy_port}"

            async with httpx.AsyncClient(
                proxy=proxy_url,
                verify=client_ssl,
                timeout=10.0,
            ) as client:
                # 1. Plain HTTP game domain through MITM proxy
                r_gif = await client.get("http://www.firemonkeys.com.au/_.gif")
                assert r_gif.status_code == 200
                assert r_gif.content.startswith(b"GIF89a")

                # 2. HTTPS CONNECT MITM for Cloudcell /time (verified against local Root CA)
                r_time = await client.post("https://0036-connect.cloudcell.com/time")
                assert r_time.status_code == 200
                assert float(r_time.headers["X-Request-Start"]) > 1_000_000_000.0

                # 3. HTTPS CONNECT MITM for Synergy getDirectionByBundle
                r_dir = await client.get(
                    "https://syn-dir.sn.eamobile.com/director/api/iphone/getDirectionByBundle"
                )
                assert r_dir.status_code == 200
                assert r_dir.json()["appUpgrade"] == 0

                # 4. Non-game plain HTTP domain is blocked when passthrough_unknown=False
                r_blocked = await client.get("http://example.com/")
                assert r_blocked.status_code == 403

            # 5. Direct SNI HTTPS Gateway (concurrent multi-client + 0-byte close handling)
            async def _sni_get(sni_host: str, path: str) -> bytes:
                r, w = await asyncio.open_connection(
                    "127.0.0.1",
                    sni_port,
                    ssl=client_ssl,
                    server_hostname=sni_host,
                )
                w.write(
                    f"GET {path} HTTP/1.1\r\nHost: {sni_host}\r\nConnection: close\r\n\r\n".encode("ascii")
                )
                await w.drain()
                data = await asyncio.wait_for(r.read(), timeout=10.0)
                w.close()
                return data

            # Simulate an untrusted client closing immediately after TLS handshake (0 HTTP bytes)
            _r0, w0 = await asyncio.open_connection(
                "127.0.0.1",
                sni_port,
                ssl=client_ssl,
                server_hostname="ping1.tnt-ea.com",
            )
            w0.close()
            await w0.wait_closed()

            # Two simultaneous TLS clients hitting different SNI hosts concurrently
            raw_dir, raw_ping = await asyncio.gather(
                _sni_get("syn-dir.sn.eamobile.com", "/director/api/iphone/getDirectionByBundle"),
                _sni_get("ping1.tnt-ea.com", "/"),
            )
            head, _, body = raw_dir.partition(b"\r\n\r\n")
            assert b"200 OK" in head
            parsed = json.loads(body.decode("utf-8"))
            assert parsed["resultCode"] == 0
            assert parsed["appUpgrade"] == 0
            assert b"200 OK" in raw_ping and raw_ping.endswith(b"OK")
        finally:
            await proxy.stop()
            await sni_gw.stop()
            uv_server.should_exit = True
            await asyncio.wait_for(uv_task, timeout=5.0)
            sock.close()

    asyncio.run(_run())


def test_game_dns_server_resolves_game_domains() -> None:
    import struct

    def _build_query(tx_id: int, domain: str, qtype: int) -> bytes:
        hdr = struct.pack("!6H", tx_id, 0x0100, 1, 0, 0, 0)
        q = b"".join(bytes([len(p)]) + p.encode("ascii") for p in domain.split(".")) + b"\x00"
        return hdr + q + struct.pack("!HH", qtype, 1)

    async def _run() -> None:
        dns = GameDnsServer(bind_host="127.0.0.1", bind_port=0, target_ip="192.168.1.100")
        port = await dns.start()
        try:
            def _query_sync(payload: bytes) -> bytes:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.settimeout(3.0)
                    sock.sendto(payload, ("127.0.0.1", port))
                    resp, _ = sock.recvfrom(512)
                    return resp

            # A query for Cloudcell -> returns 192.168.1.100
            resp = await asyncio.to_thread(
                _query_sync, _build_query(0x1234, "0036-connect.cloudcell.com", QTYPE_A)
            )
            tx_id, flags, qd, an, _, _ = struct.unpack_from("!6H", resp, 0)
            assert tx_id == 0x1234
            assert (flags & 0x800F) == 0x8000
            assert qd == 1 and an == 1
            assert socket.inet_ntoa(resp[-4:]) == "192.168.1.100"

            # AAAA query for Cloudcell -> returns NOERROR with 0 answers (forces IPv4)
            resp6 = await asyncio.to_thread(
                _query_sync, _build_query(0x5678, "0036-connect.cloudcell.com", QTYPE_AAAA)
            )
            tx6, flags6, qd6, an6, _, _ = struct.unpack_from("!6H", resp6, 0)
            assert tx6 == 0x5678
            assert (flags6 & 0x800F) == 0x8000
            assert qd6 == 1 and an6 == 0
        finally:
            await dns.stop()

    asyncio.run(_run())

