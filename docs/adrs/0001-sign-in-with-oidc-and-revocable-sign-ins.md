# Sign in with OIDC, keep a revocable Sign-in per browser, and admit Users from an allowlist

**Status:** accepted (2026-10-23) · **Agreed with:** project owner
**Applies to:** R0 onward · **Constitution:** 5.1, 5.2, 5.5 · **PRD:** ACC-1, ACC-2, ACC-8, PLAT-10, RG-3

Koach admits several Users, each private to themselves, with no open sign-up and no
admins. Each User stays signed in for 90 days since their last visit, can sign out
everywhere, and loses access at once when a Sign-in is ended. Aleph's signed session
cookie cannot end one browser's access before the cookie expires.

Koach signs Users in with OpenID Connect through Authlib: Auth0 in production, and
Keycloak in development and CI. A User is identified by the provider's issuer and
subject, never by email. Only an address on the sign-up allowlist
(`SIGN_UP_ALLOWLIST`, a Fly secret) can become a User. The provider must report the
address as verified. The first sign-in ties the User to their issuer and subject,
and every request checks that the User's address is still on the list.

Each browser or Home Screen app that signs in gets a **Sign-in**: a row holding the
hash of a random token, its User, when it was created and when it was last used. The
cookie carries only the token. It is `HttpOnly`, `Secure` and `SameSite=Lax`. Every
request looks up the Sign-in. Every response renews it for 90 days from that visit.
"Sign out" deletes one Sign-in; "Sign out everywhere" deletes all of the User's.

Writes are protected from cross-site requests by three checks, and there is no CSRF
token:
- the `Lax` cookie;
- an `Origin` header that must match Koach's own origin on every write;
- JSON-only bodies, which other sites cannot send without a CORS preflight that
  Koach refuses.

Uvicorn runs with `--proxy-headers` so the callback URL is built as `https` behind
Fly's proxy.

**Considered options**
- *Signed cookie only (aleph):* rejected. No Sign-in can be ended before it expires,
  which fails ACC-2.
- *Signed cookie plus a per-User session version:* rejected. It can end all Sign-ins
  but not one, and leaves nothing for a later Device to attach to (NOTE-5).
- *First sign-in claims Koach, or pinning issuer and subject in configuration:*
  rejected once Koach admits several Users.
- *An admin role or invitation links:* rejected. Koach has no admins, and the operator
  already controls Fly secrets.
- *A CSRF token, or a `Strict` cookie:* rejected. A token duplicates what the three
  checks already guarantee. A `Strict` cookie is withheld on the redirect back from
  the provider, which breaks sign-in.

**Consequences**
- A request costs one indexed lookup of its Sign-in.
- Removing an address from the allowlist ends that User's access once the machines
  restart with the new value. Changing a Fly secret restarts them.
- Production refuses to start without the OIDC issuer, client ID and secret, or with
  development values (constitution 5.2).
- R3's OAuth for connected agents and later API keys follow the same rule: one
  revocable record per credential, stored only as a hash.
- Writes must never be accepted as form posts, and reads must never change anything.
  Tests pin both.
- Sign-in inside the Home Screen app is checked on the person's iPhone in the first R0
  ticket (PLAT-10, RG-3).
