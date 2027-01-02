"""
Gunicorn settings for OpsDesk. Used by deployment/systemd/opsdesk.service.
Gunicorn is the program that runs OpsDesk; Nginx stands in front of it and talks to the visitors.
"""

# Listen on this machine only. Nginx is the one program that talks to Gunicorn.
# NEVER change this to 0.0.0.0: then anybody on the network could talk to OpsDesk without Nginx.
bind = "127.0.0.1:8000"

# Only Nginx (on this same machine) may tell Gunicorn that a request came in over https.
forwarded_allow_ips = "127.0.0.1"

# Rule of thumb: 2 x CPU cores + 1. Three is plenty for a small office.
workers = 3

# A request that takes longer than this many seconds is stopped.
timeout = 30
graceful_timeout = 30

# Logs go to the standard streams. systemd keeps them: journalctl -u opsdesk
accesslog = "-"
errorlog = "-"
loglevel = "info"
