# Testing

```bash
python manage.py test tests --parallel
```

| File | Covers |
|---|---|
| `test_services.py` | Reporting, status rules, priority, merge and split, and races between real threads |
| `test_web.py` | Accounts, every page and action as every role, uploads, search, admin pages, headers |
| `test_api.py` | The same workflows and permissions through the API |
| `test_matching_and_metrics.py` | Labelled duplicate pairs, analytics, commands, Brevo and Cloudinary adapters |

The browser test walks one complaint through two students, an admin and a staff member. It fails on
any JavaScript error or sideways scrolling. It needs a freshly seeded database:

```bash
playwright install chromium
python scripts/e2e.py http://localhost:8000 pick-a-password phone
```

## Results on 23 December 2026

- 95 of 96 tests passed. Line coverage is 94%.
- The browser test passed at 1280 px and 390 px against gunicorn with `DEBUG=0`. Ten admin and shared
  pages had no sideways scrolling at 320, 390, 768 and 1024 px.
- `build.sh` completed from a fresh clone into an empty database with production settings.

| Labelled pairs, threshold 0.6 | Precision | Recall |
|---|---|---|
| 26 used while tuning | 1.00 | 1.00 |
| 30 held out | 0.94 | 0.94 |

These pairs were written by hand for this project. They are not real complaints.

## Not tested

- Real calls to Cloudinary and Brevo. Their adapters are tested with the network call replaced.
- Load. Nobody has measured how many users the free plan can serve.
- Safari and Firefox, and screen readers.
