# Deployment

This setup uses the free plans of three services. Each needs an account in your name. None should need
a paid plan for a pilot, but limits change, so check each pricing page first.

| Service | For | Watch out for |
|---|---|---|
| Render | The app and HTTPS | Sleeps after about 15 idle minutes, then takes up to a minute to wake. Small monthly bandwidth |
| Neon | PostgreSQL and photos | Limited storage and compute hours. Watch storage as photos add up |
| Brevo | Email | Daily sending limit. The sender address must be verified |

Render's own free PostgreSQL is not used because it is deleted after 30 days. Render's free plan also
blocks SMTP, which is why email goes through Brevo's HTTPS API.

## Steps

1. **Neon:** create a project in Singapore. Copy the direct connection string, the one without
   `-pooler` in the host.
2. **Brevo:** verify a sender address and create an API key.
3. **Render:** choose New, then Blueprint, and select this repository. `render.yaml` describes the
   service. Fill in the values it asks for:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | From step 1 |
   | `BREVO_API_KEY`, `DEFAULT_FROM_EMAIL` | From step 2 |
   | `ADMIN_EMAIL` | Your address |
   | `EMERGENCY_CONTACT` | The real security contact, with its number |
   | `ALLOWED_EMAIL_DOMAINS` | The campus email domain |

4. **First admin:** open the deploy log, find "Admin ready" and open the link below it within 3 days.
   Choose a password. The link then stops working.
5. **Places:** import a CSV under Places. The header is `building,block,floor,room`.
6. **Staff:** add them under People and pass each person their link privately.

`build.sh` runs on every deploy: install, collect static files, migrate, check settings, create the
first admin if none exists.

## Check the live site

- `/healthz` says `ok`, and `http://` redirects to `https://`.
- Register with a campus address and confirm the email. Another domain is refused.
- Report a problem with a photo. Redeploy, and check that the photo still loads.
- Assign it, resolve it as staff, then rate and reopen it as the student.
- `TRUSTED_PROXY_COUNT` is 3 for Render. Checked on the live site on 23 December 2026: the login limiter
  stored the visitor's public address and ignored forged `X-Forwarded-For` headers. Check again if you
  change host or add a proxy: fail a login, then read the newest `login-ip:` key in `accounts_authattempt`.
- Open an admin page as a student. You should get "You cannot open this page".

Do not run `scripts/e2e.py` or `seed_demo` against the pilot site. Both create fake data.

## Later

- **Many photos:** set `CLOUDINARY_URL` to keep new photos on Cloudinary. Move existing ones first, because
  the app reads from one place at a time.
- **Own domain:** add it in Render, then set `ALLOWED_HOSTS` and `SITE_URL`. A domain costs money.
- **Backups:** run `pg_dump "$DATABASE_URL" > backup.sql` weekly, and store the file privately because
  it holds personal data. Test restoring it once.
- **No more sleeping:** move the service to a paid plan before a campus-wide launch.
- **Rollback:** redeploy an earlier commit in Render. Migrations are not reversed automatically.
