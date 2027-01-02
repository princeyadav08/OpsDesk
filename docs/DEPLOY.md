# Installing OpsDesk on a server

This is the guide for putting OpsDesk on its own Linux server for one company. Everything runs on that one
machine: the data never leaves it, and OpsDesk itself makes no outside connections.

> **Status: written, not yet rehearsed.** The settings and the tests in this repository are checked
> automatically (`config/test_deploy.py`), but the steps below have **not** been run on a real server yet.
> Do the rehearsal first (next section), fix this guide with what you find, and only then use it for a customer.
> When a full rehearsal has worked, replace this note with the date and the Ubuntu version it was done on.

## How the pieces fit

```
Browser --https (443)--> Nginx --http, this machine only (127.0.0.1:8000)--> Gunicorn --> OpsDesk (Django) --> PostgreSQL
                          |
                          +-- serves /static/ (CSS, JavaScript) itself
```

| Piece | Job | Listens on |
| --- | --- | --- |
| Nginx | the only door from the network: https, certificate, static files | 80, 443 (open) |
| Gunicorn | runs OpsDesk | 127.0.0.1:8000 (this machine only) |
| PostgreSQL 18 | the data | 127.0.0.1:5432 (this machine only) |

Only ports 22 (SSH), 80 and 443 are opened in the firewall.

## What you need

* A server (or virtual machine) with **Ubuntu Server 24.04 LTS**, 2 GB RAM or more, and a user that can use `sudo`.
* A **name** people will type in the browser, for example `desk.example.com` or an office name. A real
  (public) name is only needed for a Let's Encrypt certificate; inside an office a self-signed certificate works too
  (the browser shows a warning once per computer).
* The OpsDesk code (this repository).

## Rehearsal on your own Windows laptop (do this first)

Windows can run Ubuntu inside it (WSL 2). It behaves like a small real server, so a mistake costs nothing.

1. In PowerShell: `wsl --install -d Ubuntu-24.04`, restart if asked, then choose a Linux user name and password.
2. In the Ubuntu window check that systemd works: `systemctl is-system-running`. The answer `running` (or
   `degraded`) is fine. If it says systemd is not running: `sudo nano /etc/wsl.conf`, add the two lines
   `[boot]` and `systemd=true`, save, then in PowerShell `wsl --shutdown`, and open Ubuntu again.
3. Follow the steps below with the name **localhost**, and skip step 12 (firewall). Open `https://localhost` in the
   Windows browser. If the browser shows some other site, something on Windows already uses port 443.

## Steps

Each step says what it does and what you should see. Run the commands one block at a time. If anything differs from
"Expected", stop and note the exact output.

### 1. Name, system update, time zone

```bash
SITE=desk.example.com
```

Use your own name instead of `desk.example.com` (for the rehearsal: `localhost`). Later steps use `$SITE`. If you open
a new terminal window, type this line again.

```bash
sudo apt update && sudo apt upgrade -y
sudo timedatectl set-timezone Asia/Kolkata
timedatectl | head -4
```

Expected: the time zone line says `Asia/Kolkata`. The backup timer uses this clock.

### 2. Install the programs

```bash
sudo apt install -y nginx git python3-venv ufw
sudo apt install -y postgresql-common
sudo /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y
sudo apt install -y postgresql-18
```

The middle two lines add the official PostgreSQL repository, because Ubuntu's own list only has PostgreSQL 16 and
OpsDesk is made for 18 (its backup tools must be as new as the database).

```bash
sudo -u postgres psql -c "select version();"
```

Expected: a line starting with `PostgreSQL 18.`

### 3. Database and its user

```bash
sudo -u postgres psql
```

Inside the `postgres=#` prompt type these lines. The `\password` line asks for the password **twice, hidden**.
Use at least 20 letters and digits only (no spaces or symbols, because the settings file reads them literally) and keep
it in your password manager:

```sql
CREATE ROLE opsdesk_app LOGIN CREATEDB;
\password opsdesk_app
CREATE DATABASE opsdesk OWNER opsdesk_app;
\q
```

Expected: `CREATE ROLE`, then two password prompts, then `CREATE DATABASE`.
(`CREATEDB` is needed because the backup check restores into a temporary database.)

### 4. The program's own user and its folders

```bash
sudo adduser --system --group --home /opt/opsdesk opsdesk
sudo chmod 750 /opt/opsdesk
sudo install -d -o root -g opsdesk -m 750 /etc/opsdesk
sudo install -d -o opsdesk -g opsdesk -m 755 /var/www/opsdesk /var/www/opsdesk/static
sudo install -d -o opsdesk -g opsdesk -m 700 /var/backups/opsdesk
sudo install -d -m 755 /var/www/certbot
```

`opsdesk` is a user that cannot log in. OpsDesk runs as that user, never as root. The backup folder is readable only
by that user.

### 5. Get the code and install the packages

```bash
cd /tmp
sudo -u opsdesk git clone https://github.com/princeyadav08/OpsDesk.git /opt/opsdesk/app
sudo -u opsdesk python3 -m venv /opt/opsdesk/venv
sudo -u opsdesk /opt/opsdesk/venv/bin/pip install -r /opt/opsdesk/app/requirements/prod.txt
```

If the repository is private, `git clone` asks for a login. Then copy the code to the server another way (for example
`scp` of a zip file) into `/opt/opsdesk/app`, owned by `opsdesk`.

Expected: the last command ends with `Successfully installed ... gunicorn-27.0.1 ...`.
After this works, run `sudo -u opsdesk /opt/opsdesk/venv/bin/pip freeze` and send the list: the helper packages of
Gunicorn are not pinned yet (see `requirements/prod.txt`).

### 6. The settings file (secrets stay in this one file)

```bash
sudo touch /etc/opsdesk/opsdesk.env
sudo chown root:opsdesk /etc/opsdesk/opsdesk.env
sudo chmod 640 /etc/opsdesk/opsdesk.env
```

Now add the secret key. This command makes a new random key and writes it into the file **without showing it**:

```bash
echo "DJANGO_SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')" | sudo tee -a /etc/opsdesk/opsdesk.env > /dev/null
```

Add the database password (typed hidden; the same one you chose in step 3):

```bash
read -rsp "Database password: " DBPW; echo
printf 'DJANGO_DB_PASSWORD=%s\n' "$DBPW" | sudo tee -a /etc/opsdesk/opsdesk.env > /dev/null
unset DBPW
```

Add the other settings (none of them is secret):

```bash
sudo tee -a /etc/opsdesk/opsdesk.env > /dev/null <<'SETTINGS'
DJANGO_SETTINGS_MODULE=config.settings.prod
DJANGO_ALLOWED_HOSTS=desk.example.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://desk.example.com
DJANGO_BEHIND_PROXY=true
DJANGO_SECURE_SSL_REDIRECT=true
DJANGO_HSTS_SECONDS=0
DJANGO_DB_HOST=127.0.0.1
OPSDESK_TRUSTED_PROXIES=127.0.0.1
OPSDESK_STATIC_ROOT=/var/www/opsdesk/static
OPSDESK_BACKUP_DIR=/var/backups/opsdesk
OPSDESK_PG_BIN=/usr/lib/postgresql/18/bin
SETTINGS
sudo sed -i "s/desk.example.com/$SITE/g" /etc/opsdesk/opsdesk.env
```

Check the names of the settings (this shows the names only, never the values):

```bash
sudo cut -d= -f1 /etc/opsdesk/opsdesk.env
```

Expected: 13 names, from `DJANGO_SECRET_KEY` to `OPSDESK_PG_BIN`.

What the important ones mean:

| Setting | Why |
| --- | --- |
| `DJANGO_BEHIND_PROXY=true` | OpsDesk believes Nginx's "this was https". Without it every page redirects forever. |
| `OPSDESK_TRUSTED_PROXIES=127.0.0.1` | OpsDesk believes the visitor address that Nginx adds, so the activity log shows the real address. |
| `DJANGO_HSTS_SECONDS=0` | Raised later, only after https works for sure (see step 14). |

### 6b. Make the database tables, gather static files, create the first admin

```bash
sudo -u opsdesk sh /opt/opsdesk/app/deployment/manage.sh migrate
sudo -u opsdesk sh /opt/opsdesk/app/deployment/manage.sh collectstatic --noinput
sudo -u opsdesk sh /opt/opsdesk/app/deployment/manage.sh check --deploy
sudo -u opsdesk sh /opt/opsdesk/app/deployment/manage.sh createsuperuser
```

`deployment/manage.sh` runs `manage.py` with the settings file from step 6.

Expected: `migrate` ends with `OK` lines; `collectstatic` says `... static files copied`; `check --deploy` shows
**only** the warning `security.W004` (HSTS, on purpose for now); `createsuperuser` asks for a name and a password
(hidden). Any other warning: stop and note it.

### 7. Start OpsDesk (Gunicorn)

```bash
sudo cp /opt/opsdesk/app/deployment/systemd/opsdesk.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now opsdesk
systemctl status opsdesk --no-pager | head -8
curl -sI -H "Host: $SITE" -H "X-Forwarded-Proto: https" http://127.0.0.1:8000/login/ | head -1
```

Expected: `Active: active (running)`, then `HTTP/1.1 200 OK`. If not: `journalctl -u opsdesk -n 40 --no-pager`.

### 8. The certificate

Self-signed (works at once, also for the rehearsal; browsers warn once):

```bash
sudo install -d -m 755 /etc/ssl/opsdesk
sudo openssl req -x509 -nodes -newkey rsa:3072 -days 825 -keyout /etc/ssl/opsdesk/privkey.pem -out /etc/ssl/opsdesk/fullchain.pem -subj "/CN=$SITE" -addext "subjectAltName=DNS:$SITE"
sudo chmod 600 /etc/ssl/opsdesk/privkey.pem
```

If people will open the site by an IP address (for example `192.168.1.10`), use `IP:192.168.1.10` instead of
`DNS:$SITE` in the last `-addext` part.

A trusted certificate is in step 14.

### 9. Nginx

```bash
sudo cp /opt/opsdesk/app/deployment/nginx/opsdesk.conf /etc/nginx/sites-available/opsdesk
sudo sed -i "s/desk.example.com/$SITE/g" /etc/nginx/sites-available/opsdesk
sudo ln -s /etc/nginx/sites-available/opsdesk /etc/nginx/sites-enabled/opsdesk
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx
```

Expected: `syntax is ok` and `test is successful`.

### 10. Look at it

In a browser open `https://<your name>` (accept the warning of a self-signed certificate) and sign in with the admin
from step 6b. Check:

1. The page is styled (not plain text). If plain: static files problem, see the table at the end.
2. Make a company and its first people in `/admin/` (see the README, "Set up your first company").
3. Real visitor address: in a private window sign in with a **test** account and a wrong password once (do not use the
   admin: five wrong passwords lock an account for 15 minutes). Then open **Activity** as the admin. The failed
   sign-in must show the address of the computer you used, **not** `127.0.0.1`.

Also check that the two inner doors are closed. From another computer these must **fail** to connect:
`curl -m 5 http://<server address>:8000/` and `curl -m 5 http://<server address>:5432/`.

### 11. Nightly backup

```bash
sudo cp /opt/opsdesk/app/deployment/systemd/opsdesk-backup.service /opt/opsdesk/app/deployment/systemd/opsdesk-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now opsdesk-backup.timer
systemctl list-timers opsdesk-backup.timer --no-pager
sudo systemctl start opsdesk-backup.service
journalctl -u opsdesk-backup.service -n 15 --no-pager
sudo ls -l /var/backups/opsdesk
```

Expected: the timer shows a next run at 02:30; the journal ends with `RESTORE CHECK OK: ... rows, same as at backup time.`;
the folder holds a `.dump` and a `.dump.json` file (owner `opsdesk`, only readable by it).

**A backup on the same disk is not enough.** Copy the files regularly to another machine or disk that the company
controls (see `docs/BACKUP.md`). A backup holds all data, so keep that copy locked away.

### 12. Firewall (skip in the WSL rehearsal)

```bash
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
sudo ufw status
```

Expected: only `OpenSSH` and `Nginx Full` (80, 443) allowed. Do the `OpenSSH` line first, otherwise you lock yourself out.

### 13. Does it survive a restart?

```bash
sudo reboot
```

After a minute, open `https://<your name>` and sign in again. OpsDesk, Nginx, PostgreSQL and the backup timer all start
by themselves.

### 14. Real certificate (optional, needs a public name and port 80 reachable from the internet)

```bash
sudo apt install -y certbot
sudo certbot certonly --webroot -w /var/www/certbot -d $SITE
sudo sed -i "s#/etc/ssl/opsdesk/fullchain.pem#/etc/letsencrypt/live/$SITE/fullchain.pem#; s#/etc/ssl/opsdesk/privkey.pem#/etc/letsencrypt/live/$SITE/privkey.pem#" /etc/nginx/sites-available/opsdesk
sudo nginx -t && sudo systemctl reload nginx
printf '#!/bin/sh\nsystemctl reload nginx\n' | sudo tee /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh > /dev/null
sudo chmod +x /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
sudo certbot renew --dry-run
```

Only the request for the certificate leaves the server (the name of the site); no OpsDesk data does. When https has worked
for a few days, switch HSTS on: put `DJANGO_HSTS_SECONDS=86400` into `/etc/opsdesk/opsdesk.env`, restart
(`sudo systemctl restart opsdesk`), and a week later `31536000`. HSTS makes browsers refuse plain http for that long,
so never raise it before https is solid.

## Updating OpsDesk later

```bash
sudo systemctl start opsdesk-backup.service
cd /tmp
sudo -u opsdesk git -C /opt/opsdesk/app pull --ff-only
sudo -u opsdesk /opt/opsdesk/venv/bin/pip install -r /opt/opsdesk/app/requirements/prod.txt
sudo -u opsdesk sh /opt/opsdesk/app/deployment/manage.sh migrate
sudo -u opsdesk sh /opt/opsdesk/app/deployment/manage.sh collectstatic --noinput
sudo systemctl restart opsdesk
```

The first line makes a checked backup before anything changes. If the `migrate` line fails, do not restart:
note the output, and restore from the backup if needed (`docs/BACKUP.md`).

## When something is wrong

| What you see | Likely reason | Look / fix |
| --- | --- | --- |
| 502 Bad Gateway | Gunicorn is not running | `systemctl status opsdesk`, `journalctl -u opsdesk -n 50 --no-pager` |
| 400 Bad Request | the name in the browser is not in `DJANGO_ALLOWED_HOSTS` | fix `/etc/opsdesk/opsdesk.env`, `sudo systemctl restart opsdesk` |
| 403 CSRF failed on sign-in | `DJANGO_CSRF_TRUSTED_ORIGINS` wrong (needs `https://` and the exact name) | same file, restart |
| the page keeps redirecting | `DJANGO_BEHIND_PROXY` is not `true`, or Nginx lacks the `X-Forwarded-Proto` line | same file; `sudo nginx -T \| grep Forwarded` |
| page without styling | static files missing or not readable by Nginx | run the `collectstatic` line again; `ls -ld /var/www/opsdesk/static` |
| Activity log shows `127.0.0.1` | `OPSDESK_TRUSTED_PROXIES` missing or Nginx lacks `X-Forwarded-For` | same file, restart |
| a crash page (500) | a bug | the traceback is in `journalctl -u opsdesk -n 100 --no-pager` |

## Privacy and safety checklist

* Secrets only in `/etc/opsdesk/opsdesk.env` (owner root, group `opsdesk`, mode 640). Never in the code, in Git, in chat or in a screenshot.
* Gunicorn and PostgreSQL listen on this machine only; the firewall allows only SSH, 80 and 443.
* OpsDesk runs as the `opsdesk` user, not root.
* Backups: nightly, checked by a test restore, readable only by `opsdesk`, and copied to a second place the company controls.
* OpsDesk makes no outside connections and loads no outside fonts or scripts.
* Errors are in the journal (`journalctl -u opsdesk`), not in any outside service.
* Not done yet: automatic security updates (`unattended-upgrades`), encryption of the backup files, monitoring of the server itself.
