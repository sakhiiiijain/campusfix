# Architecture

One Django application, one PostgreSQL database, one image host. No queue, cache server or separate
frontend.

```mermaid
flowchart LR
  B[Browser] -->|HTML forms| V[Web views<br>complaints/views.py]
  C[API client] -->|JSON + token| A[REST API<br>complaints/api.py]
  V --> S[Services<br>complaints/services.py]
  A --> S
  S --> D[(PostgreSQL)]
  S --> I[Photo storage<br>PostgreSQL, or Cloudinary]
  S -->|after commit| M[Email<br>Brevo HTTPS API]
```

| Path | Holds |
|---|---|
| `accounts/` | Users, login, registration, invitations, attempt limits, email backend |
| `complaints/services.py` | Every rule about complaints: who may do what, locks, transitions |
| `complaints/similarity.py` | Duplicate matching |
| `complaints/models.py` | Tables, constraints and the priority score |
| `complaints/views.py`, `api.py` | Thin layers that validate input and call services |
| `insights/metrics.py` | Every analytics number |
| `templates/`, `assets/`, `static/js/` | Interface. JavaScript is seven small files without a framework, plus GSAP and Matter.js in `static/js/vendor/` for the front page only |

## One rule, one place

Web views and the API both call `services.py`. A service function checks the caller's role, takes
its locks, changes data and writes history in one transaction. A permission rule therefore cannot
exist on the web and be missing from the API.

Checks happen at two levels on purpose. `role_required` and `IsAdmin` turn away the wrong role
early. The service checks again, along with facts a decorator cannot know, such as "is this job
assigned to you?"

## Authentication

- People log in with an email address. `accounts.User` replaces Django's default user.
- Passwords are stored with Django's salted PBKDF2 hash.
- The website uses a session cookie. The API uses a token from `POST /api/v1/auth/token/`.
- Registration always creates a student. The form has no role field, so sending one does nothing.
- Admins invite staff. The invited person sets a password through a one-time link, so no admin ever
  knows it. The first admin is created the same way by `ensure_admin`.
- Email verification is a signed link that expires after 3 days. It is switched on with
  `REQUIRE_EMAIL_VERIFICATION`. It matters for ranking: without it, one student could add weight to
  a complaint with several made-up accounts.

## Authorization

| | Student | Staff | Admin |
|---|---|---|---|
| See complaints | All, without reporters' or staff names | Only those assigned to them | All |
| Report, support | Yes | No | No |
| Reopen, rate | If they reported it | No | Can reopen |
| Change status | No | Own jobs, limited steps | Yes, including dismiss |
| Assign, danger, override, merge, split | No | No | Yes |
| Users, places, analytics | No | No | Yes |

Staff get 404, not 403, for a job that is not theirs, so they cannot probe which numbers exist.

## Status flow

```mermaid
stateDiagram-v2
  [*] --> open
  open --> assigned
  assigned --> in_progress
  assigned --> on_hold
  assigned --> resolved
  in_progress --> on_hold
  in_progress --> resolved
  on_hold --> in_progress
  on_hold --> resolved
  resolved --> reopened: reporter within 14 days, or admin
  reopened --> in_progress
  reopened --> on_hold
  reopened --> resolved
```

Not drawn: an admin can dismiss any open complaint, resolve one directly and reopen a dismissed
one. Merging sets `merged`, which is final. Assigning someone new sends a complaint back to
`assigned`. The allowed steps are two dictionaries at the top of `services.py`.

## Transactions and simultaneous requests

**Two students report the same tap at the same moment.** `submit_complaint` locks the `Location` row
with `SELECT … FOR UPDATE`, looks for duplicates, then inserts. The second request waits at the lock.
When it continues, the first complaint is committed and visible, so the student is asked "is it this
one?" instead of creating a copy. Reports for other places do not wait.

**One student clicks Send twice.** The form carries a random `submission_key` with a unique
constraint. The second request finds the key and returns the first complaint.

**One student supports a complaint twice.** The complaint row is locked and checked, and a unique
constraint on `(complaint, user)` backs it up. The request succeeds without adding anything.

**Two admins merge A into B and B into A.** Both rows are locked in ascending id order, so neither
request can hold one lock while waiting for the other. The second finds a complaint that is already
merged and is refused.

**One student sends many reports in parallel.** The student's row is locked while the hourly limit is
counted, so parallel requests cannot all see room for one more.

Emails are sent by `transaction.on_commit`, so a rolled-back change never emails anyone.

`tests/test_services.py::ConcurrencyTests` runs each of these with real threads.

## Duplicate detection

Candidates are open complaints with the **same location and category**. Each gets a score from 0 to 1:

1. Lower-case, split into words, drop filler words, strip endings such as *-ing* and *-s*.
2. Map synonyms to one word: *faucet, nal* → *tap*, *wifi, lan* → *internet*. Words of five or more
   letters that nearly match a known object are treated as misspellings of it.
3. Weigh words: the object counts 3, the fault 1.5, anything else 0.6.
4. Score = 0.4 × Dice overlap + 0.6 × share of the shorter text that is matched. The second part stops
   a long description from hiding a match with a four-word title.
5. If both texts name objects and none match, cap the score at 0.35. A broken fan and a broken light
   are two jobs.

At or above `DUPLICATE_THRESHOLD` (0.6) the student is asked. They decide. Only an admin can merge
complaints afterwards.

On 30 hand-written holdout pairs the matcher reached precision 0.94 and recall 0.94. The author of
the matcher also wrote those pairs, so expect lower numbers on real complaints. Every answer a
student gives is stored in `DuplicateSuggestion`, and the analytics page computes precision and
recall from real use. Run `python manage.py evaluate_duplicates` to see scores at other thresholds.

Known limits: the vocabulary is English with a few Hindi words, and a complaint filed under another
category or room is never compared.

## Priority

```
score = danger × 10 + unique reporters × 2 + full days waiting × 2
```

PostgreSQL computes it in `ComplaintQuerySet.with_priority()`, so lists are sorted and paged in the
database and the number is never stale. The complaint page shows the sum.

- Reporters are counted as distinct users, and a repeat click adds nothing.
- Waiting stops when a complaint is resolved. After a merge, the earlier start counts.
- An admin override replaces the score. The page shows both numbers and the reason.
- Danger 5 has its own queue on the admin overview and is listed above everything else. Otherwise a
  popular Wi-Fi complaint could outrank a sparking wire.
- A student picks the danger level, so it is marked "not reviewed" until an admin confirms it.

## Trade-offs

| Choice | Instead of | Why | Cost |
|---|---|---|---|
| Server-rendered templates | React | One language, one deploy, fast on weak phones | Less instant interaction |
| Rule-based matching | Embeddings or a language model | Explainable, free, no data leaves the server | Needs vocabulary upkeep |
| Score computed on read | Stored score | Always right as days pass, no scheduled job | Uses CPU per list. Fine for thousands of open rows |
| Email sent in the request | Celery and Redis | No extra service to run or pay for | A slow mail API delays that response, up to 10 s |
| Attempt limits in PostgreSQL | Redis | Works across workers with nothing extra | One small write per failed login |
| Photo table with one owner | Photo URL on the report | Several photos, for reports and for repairs | One more table |
| No Django admin site | Enabling it | It would allow edits that skip history and locks | Fixing odd data needs a shell |
