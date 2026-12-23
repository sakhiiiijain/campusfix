# Project status

Updated 23 December 2026.

| Phase | State |
|---|---|
| Application, all three roles | Done |
| Database, migrations, constraints | Done, on PostgreSQL 16 |
| Duplicate matching, priority, photos | Done |
| Notifications, analytics, pilot scorecard | Done |
| Tests | Done. [Results](docs/TESTING.md) |
| GitHub | [Public repository](https://github.com/sakhiiiijain/campusfix). First CI run passed |
| Documentation, interview preparation | Done |
| Launch kit | Drafts ready. Nothing sent |
| Deployment | [Live demo](https://campusfix-app-0b5s.onrender.com) on Render and Neon free plans. No email or permanent photos yet |
| Real users | **None yet** |

## Waiting for the owner

1. **Before real students use it:** connect Cloudinary (photos) and Brevo (email), then set
   `REQUIRE_EMAIL_VERIFICATION=1`. See [the deployment guide](docs/DEPLOYMENT.md).
2. **Facts to confirm on campus:** whether hostel residents use the EMU portal, and the security contact.
   See [the research](launch/RESEARCH.md).
3. **Permission** from a warden and superintendent before any pilot. See
   [what needs approval](launch/STRATEGY.md#what-needs-approval).

## Never verified

- Cloudinary and Brevo
- A full complaint, from report to rating, on the live site
- Behaviour under load
- The duplicate matcher on real complaints

## Next, once people use it

- Hindi interface for maintenance staff, if they ask for it
- Whether private-room complaints should be hidden from other students
- Two-factor login for admins before a campus-wide rollout
