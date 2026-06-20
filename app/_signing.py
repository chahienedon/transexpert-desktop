"""توقيع Ed25519 + بصمات SHA-256 | Ed25519 signatures + SHA-256 digests.

يُستخدم لتوقيع حزم التحديث (`.tcu`) والتراخيص والتحقّق منها. يعتمد مكتبة
`cryptography` (موصى بها للإنتاج)؛ بدونها يبقى التحقّق بالبصمة (sha256) متاحًا
مع تحذيرٍ صريح — لكن **الأصالة (authenticité) لا تُضمن بلا توقيع**.

نموذج الثقة: الناشر (أنت) يحتفظ بالمفتاح الخاصّ سرًّا (`keys/vendor_private.pem`)،
والمفتاح العامّ فقط يُشحن مع التطبيق (`app/keys/vendor_public.pem`). فلا يستطيع
أحدٌ تزوير حزمة تحديث أو ترخيص دون المفتاح الخاصّ.
"""
from __future__ import annotations

import base64
import hashlib

try:  # cryptography اختياري لكنه موصى به بشدّة | optional, strongly recommended
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )

    HAVE_CRYPTO = True
except Exception:  # pragma: no cover - بيئة بلا cryptography
    HAVE_CRYPTO = False

_CHUNK = 1 << 20


# --- بصمات | digests ----------------------------------------------------------

def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(_CHUNK), b""):
            h.update(blk)
    return h.hexdigest()


def sha256_stream(fileobj) -> str:
    h = hashlib.sha256()
    for blk in iter(lambda: fileobj.read(_CHUNK), b""):
        h.update(blk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- مفاتيح وتوقيع | keys & signing -------------------------------------------

def _require_crypto() -> None:
    if not HAVE_CRYPTO:
        raise RuntimeError(
            "هذه العملية تتطلّب مكتبة cryptography | install: pip install cryptography"
        )


def generate_keypair() -> tuple[bytes, bytes]:
    """يولّد زوج مفاتيح Ed25519 جديدًا ويُرجع (private_pem, public_pem)."""
    _require_crypto()
    priv = Ed25519PrivateKey.generate()
    priv_pem = priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return priv_pem, pub_pem


def sign_bytes(private_pem: bytes, message: bytes) -> str:
    """يوقّع رسالةً بالمفتاح الخاصّ ويُرجع التوقيع بترميز base64."""
    _require_crypto()
    priv = serialization.load_pem_private_key(private_pem, password=None)
    if not isinstance(priv, Ed25519PrivateKey):
        raise ValueError("المفتاح الخاصّ ليس من نوع Ed25519")
    return base64.b64encode(priv.sign(message)).decode("ascii")


def verify_bytes(public_pem: bytes, message: bytes, signature_b64: str) -> bool:
    """يتحقّق من توقيع base64 على رسالة. يُرجع False عند الفشل أو غياب المكتبة."""
    if not HAVE_CRYPTO:
        return False
    try:
        pub = serialization.load_pem_public_key(public_pem)
        if not isinstance(pub, Ed25519PublicKey):
            return False
        pub.verify(base64.b64decode(signature_b64), message)
        return True
    except (InvalidSignature, ValueError, Exception):  # noqa: B014 - تحقّق دفاعي
        return False
