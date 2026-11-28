"""Who is signed in, and what they may do.

On Azure, App Service authentication (Google) signs people in and passes the identity in the
X-MS-CLIENT-PRINCIPAL header; requests never reach the app unauthenticated. Locally, with
STUDIO_LOCAL_DEV=1, the developer is treated as the owner.

Roles come from the STUDIO_ROLES app setting, a JSON object of email -> role. It is kept in
app settings, never in git, because it lists people's email addresses.
"""

import base64
import json
import os
from dataclasses import dataclass, field

from fastapi import HTTPException, Request

# What each role may do. New, narrower roles (actor, legal) are added here as modules arrive.
ROLE_ABILITIES = {
    "owner": {"read", "edit", "ask", "commit", "private", "admin"},
    "collaborator": {"read", "edit", "ask"},
    "viewer": {"read"},
}

EMAIL_CLAIMS = (
    "email",
    "emails",
    "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress",
    "preferred_username",
)


@dataclass
class User:
    email: str
    name: str
    role: str
    abilities: set = field(default_factory=set)

    def can(self, ability: str) -> bool:
        return ability in self.abilities


def _roles() -> dict:
    raw = os.environ.get("STUDIO_ROLES", "{}")
    try:
        return {k.strip().lower(): v for k, v in json.loads(raw).items()}
    except json.JSONDecodeError:
        return {}


def _principal(request: Request):
    raw = request.headers.get("x-ms-client-principal")
    if not raw:
        return None
    data = json.loads(base64.b64decode(raw + "=" * (-len(raw) % 4)))
    claims = {}
    for c in data.get("claims", []):
        claims.setdefault(c.get("typ"), c.get("val"))
    email = next((claims[k] for k in EMAIL_CLAIMS if claims.get(k)), "")
    name = claims.get("name") or request.headers.get("x-ms-client-principal-name", "") or email
    return email.strip().lower(), name


def current_user(request: Request) -> User:
    if os.environ.get("STUDIO_LOCAL_DEV") == "1" and not request.headers.get("x-ms-client-principal"):
        return User("local@dev", "Local developer", "owner", ROLE_ABILITIES["owner"])
    p = _principal(request)
    if not p or not p[0]:
        raise HTTPException(401, "Not signed in.")
    email, name = p
    role = _roles().get(email)
    if role not in ROLE_ABILITIES:
        # Signed in with Google, but not on the list.
        raise HTTPException(403, f"{email} has no access to Beatrice Studio. Ask Jeff to add you.")
    return User(email, name, role, ROLE_ABILITIES[role])


def require(ability: str):
    def dep(request: Request) -> User:
        user = current_user(request)
        if not user.can(ability):
            raise HTTPException(403, f"Your role ({user.role}) can't do that.")
        return user
    return dep
