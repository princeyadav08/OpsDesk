# OpsDesk

IT support and infrastructure operations platform for companies, built with Django.

> Status: early development (Phase 1, foundation). Not ready for real use yet.

## What it will do

- Tickets: employees raise IT problems, the IT team assigns and solves them, with a chat-style conversation on each ticket.
- Users and roles for each organization.
- Later: assets, reports and live monitoring of PCs and servers.

## Requirements

- Python 3.12
- Git

## Run it on your computer (Windows PowerShell)

```powershell
git clone https://github.com/princeyadav08/OpsDesk.git
cd OpsDesk
python -m venv venv
venv\Scripts\Activate.ps1
python -m pip install -r requirements\base.txt
```

Create the `.env` file with a new secret key (the key is written to the file and is not shown on screen):

```powershell
"DJANGO_SECRET_KEY=" + (python -c "import secrets; print(secrets.token_urlsafe(50))") | Set-Content -Encoding ascii .env
```

Create the database, an admin user, and start the server:

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000/admin/ in the browser.

## Settings

- `config/settings/base.py`: shared by everything.
- `config/settings/dev.py`: your laptop. Used by `manage.py`.
- `config/settings/prod.py`: the real server. Used by `wsgi.py` and `asgi.py`.
- Secrets live in `.env` (never committed). See `.env.example` for the list.

Check the production settings:

```powershell
$env:DJANGO_ALLOWED_HOSTS = "desk.example.com"
python manage.py check --deploy --settings=config.settings.prod
```

## Design

All colours, fonts and spacing are in `static/css/tokens.css`. The theme (light or dark) and accent (green, gold or blue) are chosen with `data-theme` and `data-accent` on the `<html>` tag, handled by `static/js/theme.js`. Changing the look means changing only the files in `static/css/`.

## More

The full plan, decisions and daily progress are in `docs/BLUEPRINT.md`.
