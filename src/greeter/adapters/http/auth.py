from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import jwt
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError


class OIDCAuthenticationError(Exception):
    """Raised when bearer-token authentication fails."""


@dataclass(frozen=True, slots=True)
class OIDCConfig:
    issuer: str
    audience: str
    jwks_url: str


class JWKSClient(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> object: ...


@dataclass(frozen=True, slots=True)
class AuthenticatedFreelancer:
    freelancer_id: str


class OIDCBearerTokenAuthenticator:
    def __init__(self, config: OIDCConfig, jwks_client: JWKSClient | None = None) -> None:
        self._config = config
        self._jwks_client = jwks_client or PyJWKClient(config.jwks_url)

    def authenticate(self, authorization_header: str | None) -> AuthenticatedFreelancer:
        if not authorization_header or not authorization_header.startswith("Bearer "):
            raise OIDCAuthenticationError("unauthenticated")
        token = authorization_header.removeprefix("Bearer ").strip()
        if not token:
            raise OIDCAuthenticationError("unauthenticated")
        try:
            signing_key = self._jwks_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._config.audience,
                issuer=self._config.issuer,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
            freelancer_id = str(claims["sub"])
            if not freelancer_id:
                raise InvalidTokenError("missing subject")
            return AuthenticatedFreelancer(freelancer_id=freelancer_id)
        except InvalidTokenError:
            raise OIDCAuthenticationError("unauthenticated") from None
