from functools import lru_cache
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.config import get_settings

bearer = HTTPBearer(auto_error=False)

@lru_cache
def _jwks_client(issuer: str):
    # Cache the issuer key set client so requests do not repeatedly rebuild it.
    from jwt import PyJWKClient
    return PyJWKClient(f"{issuer}/.well-known/jwks.json", cache_keys=True)

def current_principal(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    cfg = get_settings()
    if not cfg.auth_required:
        return {"sub": "local-development", "cognito:groups": ["Admins"]}
    if not cfg.cognito_issuer or not cfg.cognito_audience or not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        import jwt
        signing_key = _jwks_client(cfg.cognito_issuer).get_signing_key_from_jwt(
            credentials.credentials
        )
        # Verify signature and issuer, then enforce Cognito access-token semantics below.
        claims = jwt.decode(credentials.credentials, signing_key.key, algorithms=["RS256"],
                            issuer=cfg.cognito_issuer, options={"verify_aud": False})
        # Cognito ID tokens are not API access tokens; require the configured app client.
        if claims.get("token_use") != "access" or claims.get("client_id") != cfg.cognito_audience:
            raise ValueError("Wrong token type or client")
        return claims
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid access token") from None

ADMIN_GROUP = "Admins"


def is_admin(principal: dict) -> bool:
    """Only the Cognito group named in Terraform and the README grants admin rights."""
    return ADMIN_GROUP in principal.get("cognito:groups", [])

def require_admin(principal=Depends(current_principal)):
    if not is_admin(principal):
        raise HTTPException(status_code=403, detail="Administrator role required")
    return principal
