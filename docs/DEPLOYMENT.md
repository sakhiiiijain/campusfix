# Deployment

This setup uses the free plans of four services. Each needs an account in your name. None should need
a paid plan for a pilot, but limits change, so check each pricing page first.

| Service | For | Watch out for |
|---|---|---|
| Render | The app and HTTPS | Sleeps after about 15 idle minutes, then takes up to a minute to wake. Small monthly bandwidth |
| Neon | PostgreSQL | Limited storage and compute hours |
| Cloudinary | Photos | Limited monthly credits |
| Brevo | Email | Daily sending limit. The sender address must be verified |

Render's own free PostgreSQL is not used because it is deleted after 30 days. Render's free plan also
blocks SMTP, which is why email goes through Brevo's HTTPS API.

## Steps

1. **Neon:** create a project in Singapore. Copy the direct connection string, the one without
   `-pooler` in the host.
2. **Cloudinary:** copy the `cloudinary://…` environment variable from the dashboard.
3. **Brevo:** verify a sender address and create an API key.
4. **Render:** choose New, then Blueprint, and select this repository. `render.yaml` describes the
   service. Fill in the values it asks for:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | From step 1 |
   | `CLOUDINARY_URL` | From step 2 |
   | `BREVO_API_KEY`, `DEFAULT_FROM_EMAIL` | From step 3 |
   | `ADMIN_EMAIL` | Your address |
   | `EMERGENCY_CONTACT` | The real security contact, with its number |
   | `ALLOWED_EMAIL_DOMAINS` | The campus email domain |

5. **First admin:** open the deploy log, find "Admin ready" and open the link below it within 3 days.
   Choose a password. The link then stops working.
6. **Places:** import a CSV under Places. The header is `building,block,floor,room`.
7. **Staff:** add them under People and pass each person their link privately.

`build.sh` runs on every deploy: install, collect static files, migrate, check settings, create the
first admin if none exists.

## Check the live site

- `/healthz` says `ok`, and `http://` redirects to `https://`.
- Register with a campus address and confirm the email. Another domain is refused.
- Report a problem with a photo. Redeploy, and check that the photo still loads.
- Assign it, resolve it as staff, then rate and reopen it as the student.
- `TRUSTED_PROXY_COUNT` is 1 in `render.yaml`, which is an untested guess about Render's proxies. Fail a
  login on purpose, then look at the newest `login-ip:` key in the `accounts_authattempt` table (Neon has a SQL
  editor). It should hold your own public address. If it holds a proxy's address, raise the number by one.
- Open an admin page as a student. You should get "You cannot open this page".

Do not run `scripts/e2e.py` or `seed_demo` against the pilot site. Both create fake data.

## Later

- **Own domain:** add it in Render, then set `ALLOWED_HOSTS` and `SITE_URL`. A domain costs money.
- **Backups:** run `pg_dump "$DATABASE_URL" > backup.sql` weekly, and store the file privately because
  it holds personal data. Test restoring it once.
- **No more sleeping:** move the service to a paid plan before a campus-wide launch.
- **Rollback:** redeploy an earlier commit in Render. Migrations are not reversed automatically.
