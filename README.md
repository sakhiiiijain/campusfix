# CampusFix

[![CI](https://github.com/sakhiiiijain/campusfix/actions/workflows/ci.yml/badge.svg)](https://github.com/sakhiiiijain/campusfix/actions/workflows/ci.yml)

Students report campus maintenance problems once and follow them until they are fixed. Ten people
reporting one leaking tap become one job with ten reports behind it, ranked by a score anyone can
check.

**Live demo:** [campusfix-app-0b5s.onrender.com](https://campusfix-app-0b5s.onrender.com). It sleeps when idle, so the first visit can take a
minute. Email is not connected yet.

![The front page: a pink hostel where visitors repair a fan, a light, a tap, the Wi-Fi and a door](docs/screenshots/landing.png)

The hostel falls together piece by piece, and visitors can repair it. A working demo phone reports a made-up problem in
four taps. Further down, broken things rain onto the
headline and can be thrown around, a van drives through the four stops of a repair, and desert sand wipes off a door.
Built with hand-drawn SVG, [GSAP](https://gsap.com) and [Matter.js](https://brm.io/matter-js/). Visitors whose device
has animations switched off get a still version and a button to play them.

![Broken taps, fans, chairs and ducks piled on the words "Things break."](docs/screenshots/landing-pile.png)

| Students | Maintenance staff | Admins |
|---|---|---|
| Report with a place, category, danger level and photos | See only their own jobs, most urgent first | See every complaint and a separate emergency queue |
| Get warned about likely duplicates before sending | Start, pause and resolve jobs | Assign, correct danger, override priority |
| Press "Me too" on someone else's complaint | Close with a note and repair photos | Merge and split complaints |
| Follow the timeline, rate the repair, reopen it | | Manage people and places, print QR stickers, view analytics |

![Admin overview with the emergency queue](docs/screenshots/admin-overview.png)

![Phone screens for students and staff](docs/screenshots/phone.png)

## Run it locally

You need Python 3.12 or newer and PostgreSQL 14 or newer. Node is only needed to change styles.

```bash
git clone https://github.com/sakhiiiijain/campusfix && cd campusfix
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

Create the database that `.env` points to:

```bash
sudo -u postgres psql -c "create role campusfix login password 'campusfix' createdb" -c "create database campusfix owner campusfix"
```

```bash
python manage.py migrate
python manage.py seed_demo --password pick-a-password
python manage.py runserver
```

Open http://localhost:8000 and log in as `student@demo.invalid`, `staff@demo.invalid` or
`admin@demo.invalid` with the password you picked. The demo people and places are made up.

For an empty site, skip `seed_demo` and run `python manage.py ensure_admin --email you@example.com`.

## Test it

```bash
python manage.py test tests --parallel
```

The suite needs PostgreSQL, because it races real threads against real row locks. See
[docs/TESTING.md](docs/TESTING.md) for the browser test and measured results.

## Change the styles

```bash
npm ci && npm run css:watch
```

Commit `static/css/app.css` with your change. CI fails if it is out of date.

## Documentation

- [Architecture](docs/ARCHITECTURE.md): how a request flows, locking, matching, ranking, trade-offs
- [Database](docs/DATABASE.md): tables, constraints, indexes
- [API](docs/API.md) and its [OpenAPI schema](docs/openapi.yaml). A running site serves both at `/api/v1/docs/`
- [Security](docs/SECURITY.md)
- [Deployment](docs/DEPLOYMENT.md): free-tier setup, step by step
- [Testing](docs/TESTING.md)
- [Interview preparation](docs/INTERVIEW.md)
- [Launch kit](launch/README.md): research, pilot plan, survey, messages, proposal
- [Project status](PROJECT_STATUS.md) and [changelog](CHANGELOG.md)

CampusFix is an independent student project. No university runs or endorses it. It does not replace
emergency services or a campus's own emergency procedure.

[MIT license](LICENSE)
