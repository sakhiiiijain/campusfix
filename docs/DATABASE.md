# Database

PostgreSQL. The models in `accounts/models.py`, `complaints/models.py` and `insights/models.py` are
the source of truth.

```mermaid
erDiagram
  USER ||--o{ REPORT : writes
  USER |o--o{ COMPLAINT : "is assigned"
  LOCATION ||--o{ COMPLAINT : has
  COMPLAINT ||--o{ REPORT : collects
  COMPLAINT ||--o{ STATUS_HISTORY : logs
  COMPLAINT ||--o{ AUDIT_EVENT : logs
  COMPLAINT |o--o{ COMPLAINT : "merged into"
  COMPLAINT ||--o{ FEEDBACK : receives
  COMPLAINT ||--o{ DUPLICATE_SUGGESTION : "was suggested"
  COMPLAINT ||--o{ NOTIFICATION : about
  REPORT |o--o{ PHOTO : "shows the problem"
  STATUS_HISTORY |o--o{ PHOTO : "shows the repair"
  USER ||--o{ NOTIFICATION : receives
  USER ||--o{ DAILY_ACTIVITY : has
```

**A complaint is the problem. A report is one student's contribution to it.** The description belongs
to the report, because each student sees something different. Title, place and danger belong to the
complaint.

| Table | Main columns |
|---|---|
| User | name, email, password (hash), role, trade, email_verified, is_active, created_at |
| Location | building, block, floor, room, is_active |
| Complaint | location, category, title, danger, danger_confirmed, priority_override, status, assigned_to, merged_into, submission_key, waiting_since, resolved_at, created_at, updated_at |
| Report | complaint, user, description, created_at |
| StatusHistory | complaint, old_status, new_status, changed_by, changed_at, notes |
| Photo | report *or* update, image, created_at |
| StoredFile | name (unique), photo bytes, created_at |
| AuditEvent | complaint, kind, actor, detail, created_at |
| DuplicateSuggestion | complaint, user, created_complaint, score, decision, created_at |
| Feedback | complaint, user, rating, comment, created_at |
| Notification | user, complaint, text, read_at, created_at |
| DailyActivity | user, date |
| AuthAttempt | key, created_at |

## Rules the database enforces

| Rule | How |
|---|---|
| One report per student per complaint | Unique `(complaint, user)` |
| One complaint per submitted form | Unique `submission_key` |
| No repeated places | Unique `(building, block, floor, room)` |
| No two accounts differing only in letter case | Unique `lower(email)` |
| Danger and rating between 1 and 5, role valid | Check constraints |
| `merged_into` is set exactly when the status is `merged` | Check constraint |
| A complaint cannot be merged into itself | Check constraint |
| A photo belongs to one report or one status change | Check constraint |
| One rating per student per complaint | Unique `(complaint, user)` |

Users are never deleted: foreign keys use `PROTECT`. Closing an account erases the name and email and
keeps the reports. Places with complaints are hidden, not deleted.

## Indexes

| Index | Used by |
|---|---|
| `(location, category, status)` | Duplicate lookup on every submission |
| `(assigned_to, status)` | A staff member's job list |
| `(status, danger)` | Admin queue and emergencies |
| `(-created_at)` | Newest first |
| `(user, -created_at)` on reports | "Reported by me" and the hourly limit |
| `(complaint, changed_at)` on history | Timeline |
| `(user, -created_at)` where unread | Notification badge on every page |

Search uses `ILIKE`, which reads the whole table. That is fine for tens of thousands of rows. After
that, add a `pg_trgm` index.
