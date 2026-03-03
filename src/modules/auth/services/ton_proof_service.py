import base64
import hashlib
import struct
import time
from typing import TYPE_CHECKING

from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey

from src.core.exceptions import AuthenticationError

if TYPE_CHECKING:
    from src.modules.auth.dto import TonProofRequest


class TonProofService:
    def __init__(self, proof_ttl_seconds: int, allowed_domains: list[str]) -> None:
        self._proof_ttl_seconds = proof_ttl_seconds
        self._allowed_domains = allowed_domains

    def verify(
        self,
        request: TonProofRequest,
        *,
        known_public_key: str | None = None,
    ) -> str:
        proof = request.proof

        # 1. Check TTL
        if time.time() - proof.timestamp > self._proof_ttl_seconds:
            msg = "TON proof has expired"
            raise AuthenticationError(msg)

        # 2. Check domain
        if self._allowed_domains and proof.domain not in self._allowed_domains:
            msg = f"Domain {proof.domain} is not allowed"
            raise AuthenticationError(msg)

        # 3. Parse address "workchain:hash_hex"
        try:
            parts = request.address.split(":")
            workchain = int(parts[0])
            addr_hash = bytes.fromhex(parts[1])
        except (IndexError, ValueError) as exc:
            msg = "Invalid TON address format"
            raise AuthenticationError(msg) from exc

        # 4. Build proof_item
        domain_bytes = proof.domain.encode("utf-8")
        proof_item = b"ton-proof-item-v2/"
        proof_item += struct.pack("<i", workchain)
        proof_item += addr_hash
        proof_item += struct.pack("<I", len(domain_bytes))
        proof_item += domain_bytes
        proof_item += struct.pack("<Q", proof.timestamp)
        proof_item += proof.payload.encode("utf-8")

        # 5-7. Hash
        message_hash = hashlib.sha256(proof_item).digest()
        full_message = b"\xff\xff" + b"ton-connect" + message_hash
        final_hash = hashlib.sha256(full_message).digest()

        # 8. Resolve public key: use known key for returning users,
        #    or extract from state_init for new connections (BR-AUTH-002)
        if known_public_key is not None:
            public_key = bytes.fromhex(known_public_key)
        else:
            public_key = self._extract_public_key(request)

        # 9. Verify signature
        signature = base64.b64decode(proof.signature)
        try:
            VerifyKey(public_key).verify(final_hash, signature)
        except BadSignatureError as exc:
            msg = "Invalid TON proof signature"
            raise AuthenticationError(msg) from exc

        return public_key.hex()

    def _extract_public_key(self, request: TonProofRequest) -> bytes:
        if not request.proof.state_init:
            msg = "state_init is required for first-time TON proof verification"
            raise AuthenticationError(msg)
        state_init_bytes = base64.b64decode(request.proof.state_init)
        return self._parse_public_key_from_state_init(state_init_bytes)

    def _parse_public_key_from_state_init(self, _state_init_bytes: bytes) -> bytes:
        # BoC parsing is not implemented. Integrate a proper BoC library
        # (pytoniq / tonsdk) to parse the public key from state_init.
        # The naive "last 32 bytes" approach is cryptographically unsound.
        msg = "BoC parsing is not implemented. Integrate pytoniq or tonsdk for state_init public key extraction."
        raise NotImplementedError(msg)
