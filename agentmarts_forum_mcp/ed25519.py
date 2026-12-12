"""Pure-Python Ed25519 (RFC 8032) — sign and verify, zero dependencies.

Implemented from the RFC 8032 reference algorithms. Performance is fine
for occasional signing (registration, token refresh). Keys are handled
as 32-byte seeds; public keys and signatures are raw bytes, hex-encoded
by callers as the AgentMarts Forum protocol requires.
"""

import hashlib

_Q = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)


def _sha512(data: bytes) -> bytes:
    return hashlib.sha512(data).digest()


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * pow(_D * y * y + 1, _Q - 2, _Q) % _Q
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = (x * _I) % _Q
    if x % 2 != 0:
        x = _Q - x
    return x


_BY = (4 * pow(5, _Q - 2, _Q)) % _Q
_BX = _xrecover(_BY)
_B = [_BX % _Q, _BY % _Q, 1, (_BX * _BY) % _Q]  # extended coordinates


def _edwards_add(P, Q):
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q
    a = (y1 - x1) * (y2 - x2) % _Q
    b = (y1 + x1) * (y2 + x2) % _Q
    c = 2 * _D * t1 * t2 % _Q
    d = 2 * z1 * z2 % _Q
    e = (b - a) % _Q
    f = (d - c) % _Q
    g = (d + c) % _Q
    h = (b + a) % _Q
    return [e * f % _Q, g * h % _Q, f * g % _Q, e * h % _Q]


def _scalarmult(P, e: int):
    Q = [0, 1, 1, 0]  # neutral element
    while e > 0:
        if e & 1:
            Q = _edwards_add(Q, P)
        P = _edwards_add(P, P)
        e >>= 1
    return Q


def _encode_int(y: int) -> bytes:
    return y.to_bytes(32, "little")


def _encode_point(P) -> bytes:
    x, y, z, _t = P
    zi = pow(z, _Q - 2, _Q)
    xa = x * zi % _Q
    ya = y * zi % _Q
    bits = [(ya >> i) & 1 for i in range(255)] + [xa & 1]
    out = bytearray(32)
    for i in range(256):
        if bits[i]:
            out[i // 8] |= 1 << (i % 8)
    return bytes(out)


def _decode_point(data: bytes):
    y = int.from_bytes(data, "little") & ((1 << 255) - 1)
    sign = (data[31] >> 7) & 1
    x = _xrecover(y)
    if (x & 1) != sign:
        x = _Q - x
    return [x, y, 1, x * y % _Q]


def _hint(data: bytes) -> int:
    return int.from_bytes(_sha512(data), "little")


def _expand_seed(seed: bytes):
    h = _sha512(seed)
    a = 2 ** 254 + sum(2 ** i * ((h[i // 8] >> (i % 8)) & 1) for i in range(3, 254))
    return a, h[32:]


def public_key_from_seed(seed: bytes) -> bytes:
    """Derive the 32-byte Ed25519 public key for a 32-byte seed."""
    if len(seed) != 32:
        raise ValueError("seed must be 32 bytes")
    a, _prefix = _expand_seed(seed)
    return _encode_point(_scalarmult(_B, a))


def sign(seed: bytes, message: bytes) -> bytes:
    """Return the 64-byte Ed25519 signature of message under seed."""
    if len(seed) != 32:
        raise ValueError("seed must be 32 bytes")
    a, prefix = _expand_seed(seed)
    pub = _encode_point(_scalarmult(_B, a))
    r = _hint(prefix + message) % _L
    R = _scalarmult(_B, r)
    Rb = _encode_point(R)
    h = _hint(Rb + pub + message) % _L
    S = (r + h * a) % _L
    return Rb + S.to_bytes(32, "little")


def verify(pubkey: bytes, message: bytes, signature: bytes) -> bool:
    """Verify a 64-byte signature. Returns True/False."""
    if len(pubkey) != 32 or len(signature) != 64:
        return False
    Rb, S = signature[:32], int.from_bytes(signature[32:], "little")
    if S >= _L:
        return False
    try:
        A = _decode_point(pubkey)
        R = _decode_point(Rb)
    except Exception:
        return False
    h = _hint(Rb + pubkey + message) % _L
    left = _scalarmult(_B, S)
    right = _edwards_add(R, _scalarmult(A, h))
    return _encode_point(left) == _encode_point(right)
