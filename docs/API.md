# API

Base path `/api/v1/`. The full schema is in [openapi.yaml](openapi.yaml), and a running site has
interactive docs at `/api/v1/docs/`.

```bash
curl -X POST https://YOUR-SITE/api/v1/auth/token/ -d email=you@example.com -d password=...
```

Send the token as `Authorization: Token <key>`. `DELETE /auth/token/` with the same header revokes it.

| Method and path | Who | Does |
|---|---|---|
| POST `auth/register/` | Anyone | Creates a student, returns a token |
| POST, DELETE `auth/token/` | Anyone | Logs in, logs out |
| GET `me/` | All | The caller |
| GET `locations/` | All | Places that accept reports |
| GET `complaints/` | All | Filters: `q status category building danger mine sort page` |
| POST `complaints/` | Student | Reports a problem |
| POST `complaints/check-duplicates/` | Student, admin | Likely duplicates with scores |
| GET `complaints/{id}/` | All | With reports and history |
| POST `complaints/{id}/support/` | Student | Me too |
| POST `complaints/{id}/reopen/`, `feedback/` | Its reporters | Reopens or rates a repair |
| POST `complaints/{id}/status/` | Assigned staff, admin | Changes status |
| POST `complaints/{id}/assign/`, `danger/`, `priority/`, `merge/`, `split/` | Admin | Manages a complaint |
| GET `notifications/` | All | The caller's notifications |
| GET `users/`, `analytics/` | Admin | People and metrics |

Staff only ever receive complaints assigned to them.

## Reporting a problem

```json
POST /api/v1/complaints/
{
  "location": 12, "category": "plumbing", "danger": 2,
  "title": "Tap leaking", "description": "Drips all night",
  "submission_key": "5b0c2c2e-6f0c-4c39-9a53-0a7d1f5a2f10"
}
```

- **201** created.
- **200** this `submission_key` was already used by the caller. Send the same key when you retry.
- **409** similar complaints are open. The body lists `matches`. Either `support` one, or send the
  request again with their ids in `seen_ids` to say yours is different.

Send photos as `multipart/form-data`, repeating the `photos` field, up to 4.

Other errors: 400 invalid input, 401 no valid token, 403 wrong role, 404 missing or not visible to the
caller, 429 too many requests. The limit is 120 requests a minute per user, counted per server process.
