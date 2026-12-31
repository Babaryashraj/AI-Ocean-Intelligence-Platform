"""Build a local custom CA bundle combining certifi with a verified Windows root CA.

Strictly verifies the expected SHA-1 thumbprint, subject CN, validity period,
and X.509 BasicConstraints/KeyUsage CA flags before trusting and exporting the
public certificate. Never modifies source-tracked files or Windows trust stores.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import certifi
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.x509.oid import NameOID

EXPECTED_THUMBPRINT = "6079EBB6E1BE1AA5650B29770BB4CE942D9094CF"
EXPECTED_SUBJECT_CN = "Avast Web/Mail Shield Root"


def default_bundle_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "AI_Ocean_Intelligence" / "certs" / "ocean_ca_bundle.pem"
    return Path.home() / ".config" / "ai_ocean_intelligence" / "certs" / "ocean_ca_bundle.pem"


def export_windows_root_der(thumbprint: str) -> bytes:
    if sys.platform != "win32":
        raise RuntimeError("Exporting from the Windows certificate store requires Windows.")
    ps_script = (
        f"$c = Get-ChildItem Cert:\\LocalMachine\\Root, Cert:\\CurrentUser\\Root "
        f"| Where-Object {{ $_.Thumbprint -eq '{thumbprint}' }} | Select-Object -First 1; "
        "if (-not $c) { exit 2 }; "
        "[Convert]::ToBase64String($c.RawData)"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(
            f"Certificate with thumbprint {thumbprint} was not found in Windows Root stores."
        )
    import base64
    return base64.b64decode(proc.stdout.strip())


def verify_ca_certificate(
    der_bytes: bytes,
    expected_thumbprint: str = EXPECTED_THUMBPRINT,
    expected_cn: str = EXPECTED_SUBJECT_CN,
) -> x509.Certificate:
    cert = x509.load_der_x509_certificate(der_bytes)
    actual_thumbprint = hashlib.sha1(der_bytes).hexdigest().upper()
    if actual_thumbprint != expected_thumbprint.upper():
        raise ValueError(
            f"Thumbprint mismatch: expected {expected_thumbprint.upper()}, got {actual_thumbprint}"
        )

    cns = [attr.value for attr in cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)]
    if expected_cn not in cns:
        raise ValueError(f"Subject CN mismatch: expected {expected_cn!r} in {cns!r}")

    now = datetime.datetime.now(datetime.timezone.utc)
    if not (cert.not_valid_before_utc <= now <= cert.not_valid_after_utc):
        raise ValueError(
            f"Certificate is outside validity window: "
            f"{cert.not_valid_before_utc.isoformat()} to {cert.not_valid_after_utc.isoformat()}"
        )

    bc = cert.extensions.get_extension_for_class(x509.BasicConstraints).value
    if not bc.ca:
        raise ValueError("Certificate BasicConstraints CA flag is False.")

    try:
        ku = cert.extensions.get_extension_for_class(x509.KeyUsage).value
        if not ku.key_cert_sign:
            raise ValueError("Certificate KeyUsage key_cert_sign flag is False.")
    except x509.ExtensionNotFound:
        # Some root CAs omit KeyUsage; require explicit CA=True above.
        ku = None

    return cert


def build_bundle(
    output_path: Path | None = None,
    expected_thumbprint: str = EXPECTED_THUMBPRINT,
    expected_cn: str = EXPECTED_SUBJECT_CN,
) -> Path:
    dest = (output_path or default_bundle_path()).expanduser().resolve()
    certifi_path = Path(certifi.where())
    if not certifi_path.is_file():
        raise FileNotFoundError(f"certifi CA bundle not found at {certifi_path}")

    der_bytes = export_windows_root_der(expected_thumbprint)
    cert = verify_ca_certificate(der_bytes, expected_thumbprint, expected_cn)
    pem_bytes = cert.public_bytes(serialization.Encoding.PEM)

    # Also ensure output is not placed inside the git repository root by default.
    certifi_text = certifi_path.read_text(encoding="utf-8")
    combined = (
        certifi_text.rstrip()
        + f"\n\n# Verified local root CA: {expected_cn} (SHA1 {expected_thumbprint.upper()})\n"
        + pem_bytes.decode("ascii")
    )

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_suffix(dest.suffix + ".tmp")
    tmp_path.write_text(combined, encoding="utf-8")
    tmp_path.replace(dest)

    print(f"Verified CN: {expected_cn}")
    print(f"Verified SHA1 thumbprint: {hashlib.sha1(der_bytes).hexdigest().upper()}")
    print(f"Valid from: {cert.not_valid_before_utc.isoformat()}")
    print(f"Valid to:   {cert.not_valid_after_utc.isoformat()}")
    print(f"CA=True verified (BasicConstraints)")
    print(f"Base certifi bundle: {certifi_path}")
    print(f"Wrote custom CA bundle: {dest} ({dest.stat().st_size} bytes)")
    return dest


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate local OCEAN_CA_BUNDLE PEM file.")
    parser.add_argument("--output", type=Path, default=None, help="Output PEM file path.")
    parser.add_argument("--thumbprint", default=EXPECTED_THUMBPRINT, help="Expected SHA-1 thumbprint.")
    parser.add_argument("--cn", default=EXPECTED_SUBJECT_CN, help="Expected Common Name.")
    args = parser.parse_args()
    build_bundle(args.output, args.thumbprint, args.cn)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
