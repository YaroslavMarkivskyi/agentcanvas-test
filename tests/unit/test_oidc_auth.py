from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from greeter.adapters.http.auth import (
    AuthenticatedFreelancer,
    OIDCAuthenticationError,
    OIDCConfig,
    OIDCBearerTokenAuthenticator,
)


@dataclass(frozen=True, slots=True)
class FakeSigningKey:
    key: object


class FakeJWKSClient:
    def __init__(self, public_key: object) -> None:
        self.public_key = public_key

    def get_signing_key_from_jwt(self, token: str) -> FakeSigningKey:
        return FakeSigningKey(self.public_key)


def _keypair() -> tuple[object, object]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    return private_key, public_key


def _token(private_key: object, *, issuer: str, audience: str, subject: str, expiry: datetime) -> str:
    return jwt.encode(
        {"iss": issuer, "aud": audience, "sub": subject, "exp": expiry},
        private_key,
        algorithm="RS256",
    )


def test_valid_oidc_bearer_token_identifies_freelancer() -> None:
    private_key, public_key = _keypair()
    config = OIDCConfig(issuer="https://issuer.example", audience="invoice-nudge", jwks_url="https://jwks.example")
    authenticator = OIDCBearerTokenAuthenticator(config, jwks_client=FakeJWKSClient(public_key))
    token = _token(private_key, issuer=config.issuer, audience=config.audience, subject="freelancer-1", expiry=datetime.now(timezone.utc) + timedelta(minutes=5))

    result = authenticator.authenticate(f"Bearer {token}")

    assert result == AuthenticatedFreelancer(freelancer_id="freelancer-1")


@pytest.mark.parametrize("authorization_header", [None, "", "Basic abc", "Bearer "])
def test_missing_bearer_token_is_rejected(authorization_header: str | None) -> None:
    config = OIDCConfig(issuer="https://issuer.example", audience="invoice-nudge", jwks_url="https://jwks.example")
    authenticator = OIDCBearerTokenAuthenticator(config, jwks_client=FakeJWKSClient(object()))

    with pytest.raises(OIDCAuthenticationError) as excinfo:
        authenticator.authenticate(authorization_header)

    assert str(excinfo.value) == "unauthenticated"


@pytest.mark.parametrize(
    "claims, key_pair_factory, expired",
    [
        ({"iss": "https://wrong.example", "aud": "invoice-nudge", "sub": "freelancer-1"}, _keypair, False),
        ({"iss": "https://issuer.example", "aud": "wrong-audience", "sub": "freelancer-1"}, _keypair, False),
        ({"iss": "https://issuer.example", "aud": "invoice-nudge", "sub": "freelancer-1"}, lambda: _keypair(), False),
        ({"iss": "https://issuer.example", "aud": "invoice-nudge", "sub": "freelancer-1"}, _keypair, True),
    ],
)
def test_invalid_issuer_audience_signature_or_expiry_is_rejected(claims: dict[str, str], key_pair_factory: object, expired: bool) -> None:
    private_key, public_key = _keypair()
    config = OIDCConfig(issuer="https://issuer.example", audience="invoice-nudge", jwks_url="https://jwks.example")
    authenticator = OIDCBearerTokenAuthenticator(config, jwks_client=FakeJWKSClient(public_key))
    expiry = datetime.now(timezone.utc) - timedelta(minutes=1) if expired else datetime.now(timezone.utc) + timedelta(minutes=5)
    token_private_key, _ = key_pair_factory()
    token = jwt.encode({**claims, "exp": expiry}, token_private_key, algorithm="RS256")

    with pytest.raises(OIDCAuthenticationError) as excinfo:
        authenticator.authenticate(f"Bearer {token}")

    assert str(excinfo.value) == "unauthenticated"
