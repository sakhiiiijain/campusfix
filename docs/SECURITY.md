# Security

| Risk | What the code does |
|---|---|
| Acting above one's role | Roles are checked on the server in views and again in services. `PermissionTests` requests every page and action as every role |
| Becoming an admin at sign-up | Registration ignores any role in the request |
| Password guessing | 8 failures per email and address, 30 per email, 200 per address in 15 minutes. Whole hostels can share an address, so that limit is loose |
| Fake support | One report per student is a database constraint. Email verification and a domain allowlist make extra accounts hard |
| Flooding | 10 reports per student per hour, counted under a lock |
| Script injection | Templates escape user text. The Content-Security-Policy allows scripts from this site only, none inline |
| Forged requests | Django CSRF tokens, `SameSite=Lax` cookies |
| SQL injection | All queries go through the ORM |
| Harmful uploads | 8 MB and 50 megapixel limits. Only JPEG, PNG and WebP are decoded, then re-encoded to a new JPEG with a random name |
| Location leaking through photos | Re-encoding drops EXIF, including GPS |
| Clickjacking, downgrade to HTTP | Frames denied, HTTPS redirect, HSTS for 30 days, secure cookies |
| Students identifying each other | Students never receive reporters' or staff names, on the web or in the API |
| Recipients seeing each other's email | One private copy per person |
| Secrets in git | Settings come from the environment. `.env` is ignored |

## Known limits

- With Cloudinary, a photo can be opened by anyone who has its address. The address is random and
  never listed. Local storage requires a login.
- Every student can see every complaint, including ones about private rooms. The form warns about
  personal things in photos. Ask pilot users whether this is acceptable before growing.
- `TRUSTED_PROXY_COUNT` must match the host. If it is too high, a client can fake its address and
  avoid the per-address limits. The per-email limit still holds.
- There is no two-factor login. Consider it for admins before a campus-wide rollout.
- `pip-audit` reported CVE-2026-137940 for Pillow 13.0.0 on 23 December 2026, with no fixed version. It
  needs Pillow's `ImageMath` module on a crafted TIFF. CampusFix does not use `ImageMath` and does not
  decode TIFF. Upgrade when a fix is out.

Report a vulnerability privately through the repository's Security tab.
