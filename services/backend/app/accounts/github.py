"""GitHub OAuth (authorization-code flow). Only the API talks to GitHub, because only it holds the client secret.

We ask for no scopes: the public profile (numeric id and login) is all we need. GitHub's access token is
used once to read that profile and then dropped; it is never stored or logged."""

from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from app.config import get_settings

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"
USER_URL = "https://api.github.com/user"


class GitHubError(Exception):
    pass


@dataclass(frozen=True)
class GitHubUser:
    id: str
    login: str


def authorize_url(state: str) -> str:
    s = get_settings()
    return AUTHORIZE_URL + "?" + urlencode({"client_id": s.github_client_id, "redirect_uri": s.auth_redirect_url, "state": state})


def fetch_user(code: str) -> GitHubUser:
    """Exchanges the one-time code for a token, reads the profile, and forgets the token."""
    s = get_settings()
    with httpx.Client(timeout=httpx.Timeout(10.0), headers={"User-Agent": s.provider_user_agent}) as client:
        try:
            token_res = client.post(
                TOKEN_URL,
                data={
                    "client_id": s.github_client_id,
                    "client_secret": s.github_client_secret.get_secret_value(),
                    "code": code,
                    "redirect_uri": s.auth_redirect_url,
                },
                headers={"Accept": "application/json"},
            )
            token = token_res.json().get("access_token") if token_res.status_code == 200 else None
            if not token:
                # GitHub answers 200 with {"error": "bad_verification_code"} for an expired or reused code.
                raise GitHubError("GitHub did not accept the sign-in code.")
            user_res = client.get(USER_URL, headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
            if user_res.status_code != 200:
                raise GitHubError("Could not read the GitHub profile.")
            body = user_res.json()
            return GitHubUser(id=str(body["id"]), login=str(body["login"])[:80])
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise GitHubError("Could not reach GitHub.") from exc
