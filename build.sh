#!/usr/bin/env bash
# Runs on every deploy. Free hosts have no pre-deploy step or shell, so migrations and the
# first admin are handled here. Every step is safe to repeat.
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py check --deploy
if [[ -n "$ADMIN_EMAIL" ]]; then
  python manage.py ensure_admin --email "$ADMIN_EMAIL"
fi
