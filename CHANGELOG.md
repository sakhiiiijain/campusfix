# Changelog

## Unreleased

- New look: a playable hostel on the front page, new colours, type and icons, and motion on every page
- Category is picked from icon tiles, the door plate fills in live, and complaints show four stops of progress
- Front page scenes: falling entrance, a pile of things to throw, sheets that slide over each other, a van ride and a dusty door
- A working demo phone: report a made-up problem in four taps and watch it get repaired
- The van ride goes from morning to night, the page ends on the repaired hostel, and doors close between pages
- The dashboard and job list open on a live campus street with a pin for each open complaint, and a sky that follows the clock
- The front page stays open to people who are logged in, instead of sending them to their dashboard
- Optional sound, off until someone turns it on, and a preview picture for shared links
- Devices with animations switched off now get a message and a "Play animations" button, instead of a page that looks broken
- "Pause motion" button in the front page footer
- First public deployment, on Render and Neon
- Photos are kept in PostgreSQL, so they survive restarts without another service
- Fixed the proxy count for Render, so login limits apply per visitor

## 1.0.0, 23 December 2026

First complete version.

- Student, staff and admin accounts, with invitations, email verification and login limits
- Reporting with place, category, danger level and photos, plus "Me too"
- Duplicate suggestions before sending, safe under simultaneous submissions
- Priority score with visible arithmetic, admin override and a separate emergency queue
- Staff jobs, status history, repair photos, ratings and reopening
- Merge, split, danger review, people, places, CSV import and QR stickers
- In-app notifications, and email for emergencies, new jobs and finished repairs
- Analytics and a pilot scorecard computed from stored data
- REST API with an OpenAPI schema
- Render blueprint, CI workflow, documentation and launch kit

Fixed before release:

- Closed complaints no longer mix with open ones in "Most urgent", and open emergencies always lead
- Students no longer see staff names in the timeline or the API
- Sideways scrolling on phones and tablets
