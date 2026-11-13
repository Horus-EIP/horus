# Production Licence Issuer Operations

This procedure covers the issuer private key, production signing, backup,
rotation, and operator responsibilities. The private key is never stored in
this repository, CI, a Horus container, or a customer installation.

## Current readiness

The production trusted-key set is currently empty. The former `horus-prod-v1`
candidate was generated on a connected workstation, was not approved through
the offline key ceremony, and is revoked. **Do not issue production licences**
until a new key is generated offline, its public fingerprint is approved, and
the encrypted signer and backups pass the custody and restore procedure. The
repository contains `src/services/mas/licensing/keys/horus-prod-public.pem`
for review only: it was generated on a connected machine and is not trusted
for production. Replace it with an approved public key before production use.

The signing CLI enforces an encrypted PKCS#8 Ed25519 PEM, mode `0600` or
stricter, a key path outside the repository, a `kid` in the production trust
set, and an exact match between the signer and that public key. It verifies
claims before signing and refuses to overwrite an existing output file.

## Roles and issuance approval

- **Key custodian:** controls the offline issuer and encrypted backups; does
  not approve their own issuance request.
- **Approver:** independently checks customer identity, site UUID, tier,
  user cap, features, validity dates, and the requester's authorization.
- **Issuer operator:** signs only the approved claims and records the
  `license_id`, `kid`, claims-file digest, output digest, approver, operator,
  issue time, and delivery confirmation in the team's access-controlled
  issuance log. Never put customer claims or licence files in public logs.
- Use two-person control for key creation, restoration, rotation, and licence
  issuance. Keep the approval record separate from the private key and its
  passphrase.

These are team operating controls, not checks that offline software can
enforce. The maintainers must name the actual people and approve this procedure
before production use.

## Create and provision an offline signer

Use a dedicated machine under maintainer control. Install the required tools,
verify their source, then physically disconnect networking before creating or
using the signer. Do not clone the Horus repository or copy customer data onto
this machine. Transfer a reviewed, source-only issuer bundle on controlled
read-only media; verify its checksum against the maintainer-approved release.
The bundle contains the issuer script, the verifier/config modules and
production public PEMs, but no `.git` directory or private material. The
following creates an encrypted PKCS#8 private key; OpenSSL prompts for the
passphrase without placing it in shell history:

```bash
umask 077
install -d -m 700 "$HOME/.local/share/horus-issuer"
openssl genpkey -algorithm Ed25519 -aes-256-cbc \
  -out "$HOME/.local/share/horus-issuer/horus-prod-v2.pem"
chmod 600 "$HOME/.local/share/horus-issuer/horus-prod-v2.pem"
openssl pkey \
  -in "$HOME/.local/share/horus-issuer/horus-prod-v2.pem" \
  -pubout -out "$HOME/horus-prod-v2-public.pem"
```

Give the public PEM and proposed `kid` to two maintainers using the agreed
out-of-band channel. Independently calculate and compare its SHA-256
fingerprint:

```bash
openssl pkey -pubin -in "$HOME/horus-prod-v2-public.pem" -outform DER |
  sha256sum
```

Only after both maintainers approve the fingerprint, add the public PEM to
`src/services/mas/licensing/keys/` and its `kid` to
`PRODUCTION_LICENSE_KEYS`. Add it alongside the current key during the
overlap period. Reviewers verify the public-key fingerprint against the
approval record. Never send or commit the private PEM or its passphrase.
The offline bundle must be refreshed from the reviewed release that contains
the new public key before the new `kid` is used for signing.

## Encrypted backups and restore drill

Keep at least two encrypted backups on separate, access-controlled offline
media in separate physical locations. The PEM is already encrypted; encrypt
the backup copy again with an independently controlled backup passphrase:

```bash
openssl enc -aes-256-cbc -salt -pbkdf2 -iter 600000 \
  -in "$HOME/.local/share/horus-issuer/horus-prod-v2.pem" \
  -out /media/offline-backup/horus-prod-v2.pem.enc
```

OpenSSL prompts for the backup passphrase. Store that passphrase in a different
approved offline location; never store it next to the backup or in the issuance
log. Verify the backup by decrypting it to a mode-`0600` temporary file on the
offline issuer, checking the public fingerprint, then removing the temporary
file. Conduct and record a restore drill before approving the key and at least
annually afterward. A backup that has not passed a restore drill is not a
verified backup.

Restrict physical access to the issuer and media. Keep the issuer offline
except for controlled software updates; reconnect only after the signer is
locked away. If a signer, backup, or passphrase may have been exposed, treat
the key as compromised and follow emergency rotation.

## Issue a production licence

Prepare a JSON claims file from the approved request and the installation's
`site_id` from `GET /license/status`. Validate it against
[the version 1 payload contract](./license-key-format.md). Keep both the claims
file and output outside the repository; the output path must not already exist.
On the offline issuer, use the reviewed script version and encrypted key:

```bash
python scripts/issue_license.py \
  --claims /media/approved-request/claims.json \
  --key "$HOME/.local/share/horus-issuer/horus-prod-v2.pem" \
  --kid horus-prod-v2 \
  --out /media/approved-request/license.jws
```

The checked-out/on-media source tree is only a reviewed software bundle, not
the private-key storage location. The CLI rejects a key, claims file or output
path inside that tree.

The script prompts for the key passphrase, verifies that the key matches the
approved production `kid`, validates the signed claims, and writes the compact
JWS with mode `0600`. Verify the SHA-256 digest and `license_id` with the
approver, then deliver only the signed JWS through the approved customer
channel. The customer installs it through the authenticated license upload
workflow. Record the approval and delivery in the issuance log, not the
private key or passphrase.

## Rotation, retirement, and compromise

1. Generate a new encrypted signer offline with a new, never-reused `kid`.
2. Verify and approve its public fingerprint through the key ceremony above.
3. Add the new public key while retaining the old public key. Test that both
   old and new signatures verify; make the new `kid` the only one used for
   newly issued licences.
4. Release the trust-set change, issue a canary licence for a controlled
   installation, and verify its status before issuing customer renewals.
5. Keep the old public key trusted until every licence signed by it has
   expired and its grace period has ended. Then remove it in a reviewed
   release. Record retirement and destroy working copies and backups according
   to the approved media-destruction policy.

For suspected compromise, immediately stop issuance, remove the compromised
public key from the trust set in an expedited release, and reissue affected
licences with a newly approved key. Existing licences signed by the removed
key will fail verification; communicate this impact to affected operators.
Revoke the old key in the issuance log and do not restore it from backup.

## Operator checklist

- [ ] Two maintainers approved the public-key fingerprint and `kid`.
- [ ] The encrypted signer is on the isolated offline issuer, outside this repo.
- [ ] Two separately stored encrypted backups passed a restore drill.
- [ ] The claims were approved by someone other than the issuer operator.
- [ ] The production issuer script verified claims and signer/public-key match.
- [ ] The signed JWS was verified on a controlled installation before delivery.
- [ ] Issue, approval, delivery, backup, and rotation records were updated.
