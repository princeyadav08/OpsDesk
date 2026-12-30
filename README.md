# OpsDesk

[![Tests](https://github.com/princeyadav08/OpsDesk/actions/workflows/tests.yml/badge.svg)](https://github.com/princeyadav08/OpsDesk/actions/workflows/tests.yml)

**IT support and infrastructure operations platform for small and mid-size companies.**
Employees raise IT problems, the IT team assigns and solves them, and everything is tracked in one place instead of WhatsApp messages and Excel sheets.

> **Status: Phase 1 (foundation), working demo.** Tickets, roles, the live dashboard, the activity log, sign-in protection, settings and database backup with a tested restore are built, and 483 automatic tests run on every push. It is not yet ready for unattended production use: see [Production readiness](#production-readiness) for an honest list of what is done and what is still planned.

## Why OpsDesk

Many small offices handle IT complaints in WhatsApp groups and spreadsheets. Problems get lost, nobody knows who is working on what, and there is no record afterwards. OpsDesk gives such a company:

- one place to raise and track every IT problem,
- clear ownership (who is solving it, since when),
- a live overview for the IT manager,
- a trustworthy record of who did what,
- and full control of its own data, because **each company runs its own copy of OpsDesk on its own server**. Nothing is sent to a third party.

## What works today

| Area | What you get |
| --- | --- |
| **Tickets** | Raise a ticket, list with status tabs, search, priority filter and paging. Each company has its own numbering (OPS-1001, OPS-1002, ...). |
| **Conversation** | Every ticket has a chat-style thread between the person who raised it and the IT team. |
| **Manage** | IT staff change status (open, in progress, resolved, closed), priority and assignee. |
| **Dashboard** | Counts by status and priority, tickets raised in the last 7 days, unassigned and "assigned to me" workload cards. Graphs update by themselves every 15 seconds, without reloading the page. |
| **Users** | The company admin adds people, changes roles, switches accounts off and sets passwords, from inside the app. |
| **Roles** | Organization Admin, IT Manager, IT Technician, Employee, Auditor / Viewer (see below). Rules are enforced on the server, not just hidden in the menu. |
| **Activity log** | Sign-ins, sign-outs, failed sign-ins, ticket changes and user changes are recorded with who, when and from which address. Records can never be edited or deleted. Ticket pages show a History card. |
| **Sign-in protection** | After 5 wrong passwords an account is locked for 15 minutes, and the admin can unlock it with one click on the Users page. People who do nothing for 60 minutes are signed out automatically. The company can change these numbers. Each of these events is in the Activity log. |
| **Settings** | Every person chooses light or night mode, the accent colour, an optional alert sound and live refresh. The Organization Admin sets the rules of the company (sign-out time, sign-in limit, default look); every change is logged. |
| **Backup** | `python manage.py backup_db --verify` backs up the database and proves that the backup can be restored. See [docs/BACKUP.md](docs/BACKUP.md). |
| **Multiple companies** | One installation can hold several companies. Their data is kept apart, and this is covered by automated tests. |
| **Look** | Light and true-black night mode, three accent colours (green, gold, blue), works on a phone screen. |

### Who can do what

| Role | Tickets | Other |
| --- | --- | --- |
| Employee | Raises tickets, sees and replies to **only their own** | |
| IT Technician | Sees every ticket of the company, replies, changes status / priority / assignee | |
| IT Manager | Same as IT Technician | |
| Organization Admin | Same as IT Technician | Manages users, reads the Activity log |
| Auditor / Viewer | Sees every ticket, changes nothing | Reads the Activity log |

## Privacy and security by design

- **Your data stays on your server.** The pages load no fonts, scripts or images from the internet. There are no analytics and no third-party services.
- **Company isolation.** Every query starts from the signed-in person's own company. Inside the OpsDesk pages, a platform superuser does not automatically see a company's tickets.
- **Passwords** are stored only as Django's salted hashes and are never written to logs, the activity log or the repository. The activity log does not store reply text either, and does not store a username that someone typed wrongly.
- **Secrets** (secret key, database password) live in a `.env` file that is never committed. `.env.example` lists what is needed.
- **Production settings** switch off debug, force HTTPS, and use secure cookies. They can be checked with `python manage.py check --deploy`.
- **Backups hold all data.** They are written to a folder that Git ignores, and the database password is never put on a command line or in a file. Keep copies on an encrypted or locked-away disk.
- **Tests.** 483 automatic tests cover the roles, the company isolation, the ticket pages, the dashboard numbers, the user admin, the activity log, the sign-in protection, the settings and the backup. They run on GitHub (with a real PostgreSQL) on every push.

## Run it on your computer (Windows PowerShell)

You need Python 3.12, PostgreSQL 18 (Django 5.2 works with PostgreSQL 14 or newer) and Git.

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

### Create the database (once)

Install PostgreSQL 18 first. Then connect as the `postgres` superuser (it asks for the password you chose during the install):

```powershell
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -h localhost
```

Inside psql, create a small user and the database. `\password` asks for the new password without showing it:

```sql
CREATE ROLE opsdesk_app LOGIN CREATEDB;
\password opsdesk_app
CREATE DATABASE opsdesk OWNER opsdesk_app;
\q
```

Save that password in `.env` (it is asked without showing it and is not kept in the command history):

```powershell
$s = Read-Host "opsdesk_app password" -AsSecureString
$p = [System.Net.NetworkCredential]::new("", $s).Password
Add-Content -Encoding ascii .env "DJANGO_DB_PASSWORD=$p"
Remove-Variable p, s
```

Keep the database private: it should listen only on this computer. Connect as `postgres` again and run this, then restart the PostgreSQL service (needs an administrator PowerShell):

```sql
ALTER SYSTEM SET listen_addresses = 'localhost';
```

```powershell
Restart-Service postgresql-x64-18
```

### Create the tables, a platform admin, and start the server

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### Set up your first company (once)

The platform admin you just created can open the admin site, but it does not belong to any company yet. Create the company and make yourself its Organization Admin:

1. Open http://127.0.0.1:8000/admin/ and sign in.
2. **Organizations > Add**: enter the company name (the short name fills in by itself) and save.
3. **Memberships > Add**: choose your user, the company, the role **Organization Admin**, keep "Is active" ticked, and save.
4. Open http://127.0.0.1:8000/ and sign in with the same user. You now see the company dashboard.
5. Use the **Users** page in the sidebar to add your IT staff and employees. They sign in at the same address.

### Try it with sample data (for a demo)

```powershell
python manage.py seed_demo --organization <company-short-name> --count 40
```

This adds sample tickets spread over the last 10 days so the dashboard graphs have something to show. It never creates users or passwords, and each sample ticket ends with the line `[demo data]`. To remove only those tickets later:

```powershell
python manage.py seed_demo --organization <company-short-name> --delete
```

**Tip for demos:** all tabs of one browser share the same sign-in. To show two roles at the same time, use two different browsers, or one normal and one Private window.

### Run the tests

```powershell
python manage.py test
```

Expected: all tests pass (483 at the time of writing). The test run creates and removes its own temporary database.

For a faster run, use the test-only settings. They hash passwords with a fast, weak method and must never be used on a real server:

```powershell
python manage.py test --settings=config.settings.ci
```

On the author's laptop the full run took about 6 minutes with the normal settings and about 1 minute with these.

## Project layout

```
config/                 settings (base, dev, prod, ci for tests), URLs, project-level pages
apps/accounts/          custom User model, sign-in limit, automatic sign-out, personal Settings page
apps/organizations/     companies, memberships (roles), Users page, company isolation
apps/tickets/           tickets, replies, ticket pages, dashboard numbers, sample-data command
apps/audit/             activity log and the Activity page
apps/backup/            database backup and the restore check
templates/              HTML pages
static/css/ static/js/  styling (all colours in tokens.css) and small scripts, no libraries
requirements/           pinned package versions
docs/BLUEPRINT.md       plan, decisions and daily progress
docs/BACKUP.md          backup and restore guide
.github/workflows/      automatic tests on every push
```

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

## Production readiness

OpsDesk is being built to be sold to companies that run it on their own server. Today it is a solid, tested foundation, but a few items must be finished before a real customer relies on it.

| Done | Still planned (Phase 1 and 2) |
| --- | --- |
| Tickets, conversation, roles, user admin | Password reset ("forgot password") |
| Company data isolation with tests | A written step-by-step server install guide (Nginx, HTTPS, service) |
| Live dashboard | Limit on wrong sign-ins per network address (needs the proxy setting of the server guide) |
| Activity log (cannot be edited) | A daily backup schedule and encrypted backup files |
| Sign-in limit, automatic sign-out, unlock by the admin | |
| Personal and company settings | |
| Database backup with a tested restore | |
| Automated tests on every push (GitHub Actions) | |
| Secrets outside the code, production settings | |

## Roadmap

1. **Phase 1, foundation and security:** login, organizations, roles, tickets, dashboard, activity log, sign-in limits, settings, backup and CI (all done), then the server install guide and password reset.
2. **Phase 2, IT support platform:** SLA timers, notifications, assets, knowledge base, reports.
3. **Phase 3, performance and reliability:** caching, background jobs, rate limits, load tests.
4. **Phase 4, Linux and server monitoring:** agent based monitoring of PCs and servers with live graphs.
5. **Phase 5 and 6, cloud and delivery:** AWS visibility, Docker, CI/CD, disaster recovery.

The full plan, decisions and daily progress are in [`docs/BLUEPRINT.md`](docs/BLUEPRINT.md).

## License

Copyright (c) 2026 Prince Yadav. All rights reserved.

This source code is shared for review and evaluation only. It may not be copied, redistributed, or used commercially without written permission from the author.
