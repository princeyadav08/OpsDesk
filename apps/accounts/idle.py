"""
Idle sessions: what OpsDesk can honestly know about when someone left.

A web server is never told that a browser tab was closed. So OpsDesk remembers when each person last DID
something (a click that loads a page; the dashboard's background refresh does not count), and when a person
has done nothing for SESSION_IDLE_MINUTES it closes that session and writes "Session ended" to the activity
log, stamped with the time of the last activity (the closest honest answer to "when did he leave").
The number of minutes is the company's own (Company settings page); a company that has not chosen one uses
SESSION_IDLE_MINUTES. 0 switches the automatic sign-out off (for example for a monitoring screen).

Who notices an idle session: the next click of the same person, and a sweep that runs at most once a minute
whenever anybody uses the app (and by hand with:  python manage.py close_idle_sessions ).
No password and no page address is stored; only a time is kept in the session.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.utils import timezone
from django.utils.dateparse import parse_datetime

SEEN_KEY = "opsdesk_last_seen"  # when this session last did something (ISO text inside the session)
# Pages that load by themselves in an open tab. They do not count as the person being active.
BACKGROUND_PATHS = ("/dashboard/stats/",)
SAVE_EVERY = timedelta(seconds=60)  # the time is written at most this often
SWEEP_EVERY = timedelta(seconds=60)  # the sweep runs at most this often per server process

_last_sweep = None


def idle_limit(user=None):
    """
    How long this person may do nothing, or None when automatic sign-out is switched off for them.
    The number is their company's own (Company settings page); without one it is SESSION_IDLE_MINUTES.
    """
    from apps.organizations.company_settings import env_defaults, rules_for_user

    rules = rules_for_user(user) if user is not None else env_defaults()
    minutes = rules.idle_minutes
    return timedelta(minutes=minutes) if minutes and minutes > 0 else None


def any_limit():
    """True when automatic sign-out is on for somebody: this installation's default or any company's own number."""
    from apps.organizations.company_settings import env_defaults
    from apps.organizations.models import OrganizationSettings

    return env_defaults().idle_minutes > 0 or OrganizationSettings.objects.filter(idle_minutes__gt=0).exists()


def last_seen(data):
    """The time stored in session data, or None (never stored, or not readable)."""
    value = data.get(SEEN_KEY)
    if not value:
        return None
    try:
        return parse_datetime(value)
    except (TypeError, ValueError):
        return None


def touch(request, now):
    """Remember that this person just did something (written at most once a minute)."""
    seen = last_seen(request.session)
    if seen is None or now - seen >= SAVE_EVERY:
        request.session[SEEN_KEY] = now.isoformat()
        get_user_model().objects.filter(pk=request.user.pk).update(last_activity=now)


def record_end(user, seen, limit):
    """Write "Session ended" to the log of every company of this person, stamped with the last activity."""
    from apps.audit.events import record_for_companies
    from apps.audit.models import Action

    minutes = int(limit.total_seconds() // 60)
    record_for_companies(
        Action.SESSION_ENDED,
        user,
        None,
        detail="Closed after %d %s without activity (time shown = last activity)"
        % (minutes, "minute" if minutes == 1 else "minutes"),
        created_at=seen,
    )


def end_session(request, seen, limit):
    """Close the session of the person making this request. It is written to the log only once."""
    key = request.session.session_key
    taken = Session.objects.filter(session_key=key).delete()[0] if key else 0
    if taken:
        record_end(request.user, seen, limit)
    request.session.flush()


def end_idle_sessions(now=None, skip_key=None):
    """Close every session that has been idle longer than its person's limit. Returns how many were closed."""
    if not any_limit():
        return 0
    now = now or timezone.now()
    rows = Session.objects.filter(expire_date__gt=now)
    if skip_key:
        rows = rows.exclude(session_key=skip_key)
    people = {}  # user id -> (user, limit), looked up once per person in one sweep
    closed = 0
    for row in rows:
        data = row.get_decoded()
        user_id = data.get("_auth_user_id")
        seen = last_seen(data)
        if not user_id or seen is None:
            continue
        if user_id not in people:
            user = get_user_model().objects.filter(pk=user_id).first()
            people[user_id] = (user, idle_limit(user))
        user, limit = people[user_id]
        if limit is None or now - seen <= limit:
            continue
        if not Session.objects.filter(pk=row.pk).delete()[0]:
            continue  # another process closed it first
        if user is not None:
            record_end(user, seen, limit)
        closed += 1
    return closed


def sweep_if_due(now, skip_key=None):
    """Run the sweep, but not more than once a minute."""
    global _last_sweep
    if _last_sweep is not None and now - _last_sweep < SWEEP_EVERY:
        return 0
    _last_sweep = now
    return end_idle_sessions(now, skip_key)
