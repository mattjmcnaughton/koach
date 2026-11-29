"""OAuth's protocol routes, outside `/api` (T57, R3 TDD 5.2 to 5.5, ADR 0011).

These are not API operations and have no tools. Discovery documents are
public and cacheable for an hour; `/oauth/authorize` reads no sign-in, and
`/oauth/token` takes no client authentication (public clients, PKCE S256).

Every authorize refusal goes to `/connect/error?code=…`, never to the client:
before the client and its redirect URI are trusted that keeps Koach from being
an open redirect, and after it nothing has been asked of the person yet. Only
the person's answer goes back to the redirect URI, with `state` and `iss`
(T57's proof list).
The authorize route clears its query string before anything logs it, as the
sign-in callback does, and no response here is cacheable but discovery.
"""

from typing import Annotated
from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse

from koach.config import settings
from koach.dependencies import Sessions
from koach.services import oauth
from koach.services.oauth_metadata import (
    ClientRefusedError,
    MetadataFetcher,
    get_metadata_fetcher,
    redirect_allowed,
    resolve_client,
)

router = APIRouter(include_in_schema=False)

AUTHORIZE_PATH = "/oauth/authorize"
TOKEN_PATH = "/oauth/token"
BINDING_COOKIE = "koach_oauth"
_CHALLENGE_LENGTH = range(43, 129)


def no_store(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _public(body: dict) -> JSONResponse:
    return JSONResponse(body, headers={"Cache-Control": "public, max-age=3600"})


@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp")
async def protected_resource_metadata() -> JSONResponse:
    """RFC 9728: the MCP server and who issues its tokens."""
    return _public(
        {
            "resource": oauth.resource(),
            "authorization_servers": [oauth.issuer()],
            "scopes_supported": [oauth.SCOPE],
            "bearer_methods_supported": ["header"],
        }
    )


@router.get("/.well-known/oauth-authorization-server")
async def authorization_server_metadata() -> JSONResponse:
    """RFC 8414, with no registration endpoint (Q7 default, awaiting Matt)."""
    base = oauth.issuer()
    return _public(
        {
            "issuer": base,
            "authorization_endpoint": base + AUTHORIZE_PATH,
            "token_endpoint": base + TOKEN_PATH,
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none"],
            "client_id_metadata_document_supported": True,
            "scopes_supported": [oauth.SCOPE],
            "authorization_response_iss_parameter_supported": True,
        }
    )


def _to_error_page(code: str) -> Response:
    return no_store(RedirectResponse(f"/connect/error?code={code}", status_code=303))


@router.get(AUTHORIZE_PATH)
async def authorize(
    request: Request,
    sessions: Sessions,
    fetcher: Annotated[MetadataFetcher, Depends(get_metadata_fetcher)],
) -> Response:
    query = request.query_params
    # Keep the client's state and challenge out of anything that logs it.
    request.scope["query_string"] = b""
    try:
        await oauth.check_request_rate(sessions)
    except oauth.TooManyRequestsError:
        return _to_error_page("busy")
    client_id = query.get("client_id", "")
    redirect_uri = query.get("redirect_uri", "")
    try:
        client = await resolve_client(fetcher, client_id)
    except ClientRefusedError as refused:
        return _to_error_page(refused.code)
    if not redirect_allowed(client, redirect_uri):
        return _to_error_page("redirect_not_listed")

    state = query.get("state")
    challenge = query.get("code_challenge", "")
    scope = query.get("scope")
    # The redirect is trusted from here, but the request itself is not yet:
    # a malformed one still lands on the error page, since nothing was asked.
    if (
        query.get("response_type") != "code"
        or query.get("code_challenge_method") != "S256"
        or len(challenge) not in _CHALLENGE_LENGTH
        or not oauth.is_our_resource(query.get("resource"))
        or not oauth.is_our_scope(scope)
    ):
        return _to_error_page("unsupported_request")

    request_id, binding = await oauth.begin_request(
        sessions,
        client,
        redirect_uri=redirect_uri,
        code_challenge=challenge,
        state=state,
    )
    response = no_store(RedirectResponse(f"/connect/{request_id}", status_code=303))
    response.set_cookie(
        BINDING_COOKIE,
        binding,
        max_age=int(oauth.REQUEST_LIFETIME.total_seconds()),
        httponly=True,
        secure=settings.public_origin.startswith("https://"),
        samesite="lax",
        path="/",
    )
    return response


_TOKEN_HEADERS = {"Cache-Control": "no-store", "Pragma": "no-cache"}
# A token request is a handful of short fields.
_MAX_TOKEN_BODY = 8 * 1024


def _token_error(error: str, description: str) -> JSONResponse:
    return JSONResponse(
        {"error": error, "error_description": description},
        status_code=400,
        headers=_TOKEN_HEADERS,
    )


@router.post(TOKEN_PATH)
async def token(request: Request, sessions: Sessions) -> JSONResponse:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip()
    if content_type.lower() != "application/x-www-form-urlencoded":
        return _token_error("invalid_request", "Send a form-encoded body.")
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > _MAX_TOKEN_BODY:
            return _token_error("invalid_request", "The request is too large.")
    pairs = parse_qsl(body.decode("utf-8", "replace"))
    form = dict(pairs)
    # RFC 6749 3.2: a parameter is sent at most once.
    if len(form) != len(pairs):
        return _token_error("invalid_request", "A parameter was repeated.")
    if not oauth.is_our_resource(form.get("resource")):
        return _token_error("invalid_target", "The resource is not Koach's MCP server.")
    if not oauth.is_our_scope(form.get("scope")):
        return _token_error("invalid_scope", "The only scope is mcp.")
    grant_type = form.get("grant_type")
    try:
        if grant_type == "authorization_code":
            tokens = await oauth.redeem_code(
                sessions,
                code=form.get("code", ""),
                client_id=form.get("client_id", ""),
                redirect_uri=form.get("redirect_uri", ""),
                code_verifier=form.get("code_verifier", ""),
            )
        elif grant_type == "refresh_token":
            tokens = await oauth.refresh(
                sessions,
                refresh_token=form.get("refresh_token", ""),
                client_id=form.get("client_id", ""),
            )
        else:
            return _token_error(
                "unsupported_grant_type", "Use authorization_code or refresh_token."
            )
    except oauth.OAuthError as error:
        return _token_error(error.error, error.description)
    return JSONResponse(
        {
            "access_token": tokens.access_token,
            "token_type": "Bearer",
            "expires_in": tokens.expires_in,
            "refresh_token": tokens.refresh_token,
            "scope": oauth.SCOPE,
        },
        headers=_TOKEN_HEADERS,
    )
