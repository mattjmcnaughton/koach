# Bill each User's model calls to their own OpenRouter key

**Status:** accepted (2026-11-28) · **Agreed with:** project owner
**Applies to:** R1 onward · **Constitution:** 4.4, 5.2, 5.4, 5.5, 6.3, 6.4 · **PRD:** AGT-1 to AGT-11, AGT-16, ACC-7

Koach admits several Users (constitution 5.1). One operator OpenRouter key would
make the owner pay for everyone's agent, with no limit per person. The owner
chose accanto's design (accanto TDD 24, "Per-user model keys"): "For R1, we want
to model from accanto, where we have the ability to provision folks open router
keys. You should go ahead and provision one for me when you create my account."

**Decision.** Each User's model calls run on their own **model key**, an
OpenRouter key, and there is no operator key: `resolve_model(role, key)` refuses
a real model without the User's key, so the provider never falls back to
`OPENROUTER_API_KEY` from the environment.

- **Two sources.** A User pastes their own key in You, or Koach provisions one
  for them through OpenRouter's management API with a spend limit, $10 a month
  unless the operator says otherwise. One live key per User, enforced by a
  partial unique index. A provisioned key is changed only by the operator; the
  User can replace or remove their own.
- **Automatic provisioning.** A new User gets a provisioned key when sign-in (or
  `koach.seed_user`) creates them, and so does any existing User who has never
  had a key. A User who removed their key, or whose key the operator revoked, is
  not given another automatically, so a revoke stays in force. Provisioning
  calls OpenRouter outside any transaction, and a failure never blocks a
  sign-in: it is logged and retried at the next one.
- **Operator commands.** `python -m koach.model_keys provision <email>` (with
  `--limit-usd` and `--reset daily|weekly|monthly|none`), `provision --missing`
  and `revoke <email>`. A key created in OpenRouter that Koach fails to store is
  deleted there again.
- **Checked, then encrypted.** An own key must start with `sk-or-` and pass
  OpenRouter's `GET /key`; a management key is refused. Keys are stored as Fernet
  ciphertext under `MODEL_KEY_ENCRYPTION_KEY`, in `model_key_secrets`, apart from
  the audited `model_keys` row, which holds only the last four characters, the
  source, and for a provisioned key its OpenRouter hash and limit. So the audit
  log (constitution 6.4) never holds a key. Removing a key soft-deletes its row
  and deletes its secret. A key is decrypted only for a model call, held as
  `SecretStr`, and never returned, logged or put in an error.
- **Browser only.** GET, PUT and DELETE `/api/model-key` refuse any
  `Authorization` header, so API keys, MCP and agents cannot read or set a key,
  and no agent tool touches one.
- **Zero data retention.** `resolve_model` routes every call with
  `openrouter_provider: {zdr: true, data_collection: deny}`, so only providers
  that keep nothing and train on nothing receive conversation text.
- **Delete all my data** revokes the User's provisioned key in OpenRouter before
  deleting anything; if OpenRouter cannot be reached the delete stops and the
  User can try again. An own key lives in the User's own OpenRouter account, so
  Koach only deletes its copy.

**Considered options**
- *One operator key with a per-User daily cap in Koach:* rejected. The owner pays
  for every User, and the cap is Koach's own bookkeeping instead of OpenRouter's
  enforced limit.
- *Own keys only:* rejected. The owner wants to give the people he admits a
  working agent without asking them to open an OpenRouter account.
- *Keep the management key off the server, as accanto does:* accanto provisions
  only from an operator command run with the key in the operator's environment,
  so a compromise of its server cannot mint keys. Koach provisions on sign-in,
  which needs `OPENROUTER_MANAGEMENT_KEY` as a Box secret. **The trade-off:** anyone
  who takes over the Box, or reads its environment, can create and delete keys on
  the owner's OpenRouter account, up to the account's balance, not just use one
  User's $10. The owner accepted this for automatic provisioning. It is bounded
  by keeping the account's balance low and its auto top-up off, and reversed by
  removing the secret: provisioning then stops (it needs the key) and the
  operator commands run from an orb with the key set locally. Revoke every
  provisioned key first: without the secret, Delete all my data stops for a
  User who still has one, rather than leave a key billed to the owner.
- *Store the ciphertext on the audited row, as accanto does:* rejected. The audit
  trigger copies every column into `audit_log`, which ordinary operations cannot
  rewrite, so a removed key would stay there, encrypted, until the User is
  deleted.

**Consequences**
- Two Box secrets: `MODEL_KEY_ENCRYPTION_KEY`, which production refuses to start
  without, and `OPENROUTER_MANAGEMENT_KEY`. There is no `OPENROUTER_API_KEY`.
  Losing or changing the encryption key makes every stored key unreadable: each
  User sees `model_key_unreadable` and pastes theirs again, and the operator
  revokes and provisions provisioned keys again.
- OpenRouter learns each provisioned key's name, `koach user <User ID>`, and no
  email. It already processes conversation text (constitution 5.4).
- The daily review (AGT-16, R4) spends from the User's key, so a provisioned
  key's limit caps it with everything else.
- One race is left open: if a User who never had a key signs in on one device
  while Delete all my data runs on another, the key that sign-in creates can be
  stored after the revoke and removed with the User, leaving it in OpenRouter
  until its limit or the operator ends it. It needs both actions in the same
  second, and costs at most one key's limit.
- A later tier, such as a free allowance, is a provisioned key with its own limit
  (`--limit-usd 1 --reset none`), not a new mechanism.
