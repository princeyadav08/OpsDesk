#!/bin/sh
# Runs manage.py on the server with the server's settings (the secrets in /etc/opsdesk/opsdesk.env).
# Use it as the opsdesk user, for example:
#   sudo -u opsdesk sh /opt/opsdesk/app/deployment/manage.sh migrate
set -eu
set -a
. /etc/opsdesk/opsdesk.env
set +a
cd /opt/opsdesk/app
exec /opt/opsdesk/venv/bin/python manage.py "$@"
