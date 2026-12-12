"""User-started, single-peer, passive, write-only explicit FTPS receiver."""

import hashlib
import io
import ipaddress
import secrets
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from camera_worker import journal, previous_transfers, store_file


def private_ip(value):
    address = ipaddress.IPv4Address(value.strip())
    if not any(
        address in ipaddress.IPv4Network(block)
        for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError("Choose a private IPv4 address on your camera network.")
    return str(address)


class Credentials:
    """Ephemeral station certificate. Only the public CA certificate is exported."""

    def __init__(self, host):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa

        self.host = host
        self.password = secrets.token_hex(10)
        ca = rsa.generate_private_key(65537, 2048)
        self.key = rsa.generate_private_key(65537, 2048)
        issuer = x509.Name(
            [
                x509.NameAttribute(
                    x509.NameOID.COMMON_NAME,
                    "FocalCircuit trial " + uuid.uuid4().hex[:10],
                )
            ]
        )
        now = datetime.now(timezone.utc)

        def cert(subject, key, is_ca):
            builder = (
                x509.CertificateBuilder()
                .subject_name(subject)
                .issuer_name(issuer)
                .public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=1))
                .not_valid_after(now + timedelta(days=7))
                .add_extension(
                    x509.BasicConstraints(ca=is_ca, path_length=0 if is_ca else None),
                    critical=True,
                )
                .add_extension(
                    x509.SubjectKeyIdentifier.from_public_key(key.public_key()),
                    critical=False,
                )
                .add_extension(
                    x509.AuthorityKeyIdentifier.from_issuer_public_key(ca.public_key()),
                    critical=False,
                )
                .add_extension(
                    x509.KeyUsage(
                        True, False, not is_ca, False, False, is_ca, is_ca, None, None
                    ),
                    critical=True,
                )
            )
            if not is_ca:
                builder = builder.add_extension(
                    x509.SubjectAlternativeName(
                        [x509.IPAddress(ipaddress.ip_address(host))]
                    ),
                    False,
                )
                builder = builder.add_extension(
                    x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), False
                )
            return builder.sign(ca, hashes.SHA256())

        self.public = cert(issuer, ca, True).public_bytes(serialization.Encoding.PEM)
        self.leaf = cert(
            x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, host)]),
            self.key,
            False,
        )


def receiver(credentials, peer, folder, session, emit, port=2121):
    from OpenSSL import SSL
    from pyftpdlib.authorizers import DummyAuthorizer
    from pyftpdlib.filesystems import AbstractedFS
    from pyftpdlib.handlers import TLS_FTPHandler
    from pyftpdlib.ioloop import IOLoop
    from pyftpdlib.servers import FTPServer

    ctx = SSL.Context(SSL.TLS_SERVER_METHOD)
    ctx.set_min_proto_version(SSL.TLS1_2_VERSION)
    ctx.use_certificate(credentials.leaf)
    ctx.use_privatekey(credentials.key)
    ctx.check_privatekey()
    folder.mkdir(parents=True, exist_ok=True)
    staging = folder / ("wireless-" + session)
    staging.mkdir()
    auth = DummyAuthorizer()
    auth.add_user("camera", credentials.password, str(staging), perm="ew")
    seq = 0
    received = previous_transfers(folder, "FTPS")

    class LimitedUpload(io.BufferedWriter):
        def write(self, data):
            if self.tell() + len(data) > 96 * 1024 * 1024:
                raise OSError(27, "Upload exceeds 96 MiB.")
            return super().write(data)

    class Incoming(AbstractedFS):
        def open(self, filename, mode):
            if mode != "wb" or Path(filename).parent != staging:
                raise PermissionError("Only fresh uploads allowed.")
            return LimitedUpload(io.FileIO(filename, "xb"))

    class Upload(TLS_FTPHandler):
        ssl_context = ctx
        abstracted_fs = Incoming
        tls_control_required = True
        tls_data_required = True
        passive_ports = range(50100, 50110)
        authorizer = auth
        proto_cmds = {
            k: v
            for k, v in TLS_FTPHandler.proto_cmds.items()
            if k
            in {
                "USER",
                "PASS",
                "AUTH",
                "PBSZ",
                "PROT",
                "QUIT",
                "NOOP",
                "SYST",
                "TYPE",
                "PASV",
                "EPSV",
                "STOR",
                "PWD",
                "CWD",
                "FEAT",
                "OPTS",
                "ABOR",
                "MODE",
                "STRU",
                "ALLO",
            }
        }

        def on_connect(self):
            if self.remote_ip != peer:
                self.close()

        def ftp_STOR(self, file, mode="w"):
            if (
                Path(file).suffix.lower() not in (".jpg", ".jpeg")
                or self._current_type != "i"
                or shutil.disk_usage(folder).free < 2**30
            ):
                self.respond("550 Binary JPEG only. Check disk space.")
                return
            self.camera_name = Path(file).name
            return super().ftp_STOR(str(staging / (uuid.uuid4().hex + ".part")))

        def on_file_received(self, file):
            nonlocal seq
            seq += 1
            key = f"FTPS_{session}_{seq:06d}"
            path = Path(file)
            try:
                if path.stat().st_size > 96 * 1024 * 1024:
                    raise ValueError("Transfer exceeds 96 MiB.")
                data = path.read_bytes()
                size = store_file(folder, key, data)
                digest = hashlib.sha256(data).hexdigest()
                match = (self.camera_name, digest)
                reason = "Possible retransmission." if match in received else ""
                received.add(match)
                journal(
                    folder,
                    "saved",
                    key=key,
                    name=self.camera_name,
                    size=size,
                    sha256=digest,
                    hold=reason,
                )
                path.unlink()
                emit(("file", key, self.camera_name, size, None, reason, data))
            except Exception as exc:
                emit(("warning", f"Wireless transfer held • {str(exc)[:150]}"))

        def on_incomplete_file_received(self, file):
            emit(
                (
                    "warning",
                    "Interrupted wireless transfer. Compare the camera card and camera-inbox.",
                )
            )

    server = FTPServer((credentials.host, port), Upload, ioloop=IOLoop())
    server.max_cons = 6
    server.max_cons_per_ip = 2
    return server


def listen(cam, folder):
    server = receiver(
        cam.credentials,
        cam.peer,
        folder,
        cam.session,
        lambda event: cam.usb.emit(cam.session, event),
    )
    try:
        cam.connected = True
        cam.status.emit(
            f"Connected • FTPS {cam.credentials.host} port 2121 • Waiting for {cam.peer}"
        )
        while not cam.stop.is_set():
            server.ioloop.loop(timeout=0.1, blocking=False)
    finally:
        server.close_all()
