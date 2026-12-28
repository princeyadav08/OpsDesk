"""
Company settings: the rules one company chooses for its own people.

  idle_minutes   automatic sign-out after this many minutes without activity (0 = never)
  max_failures   this many wrong passwords in a row lock one account ...
  lock_minutes   ... for this many minutes
  default_theme / default_accent   the look new people start with (each person can still change their own)

A company that never saved anything has no row and uses the numbers of this installation
(OPSDESK_IDLE_MINUTES in .env, LOGIN_MAX_FAILURES and LOGIN_LOCK_MINUTES in settings), so nothing changes until an
Organization Admin saves the page. Every change is written to the company's activity log.

A person who belongs to more than one company gets the STRICTEST of their companies' rules
(fewest wrong passwords, longest lock, shortest automatic sign-out), so a loose company can never
weaken the rules of another one.
"""

from dataclasses import dataclass

from django import forms
from django.conf import settings

from apps.accounts.models import UserPreference

from .models import OrganizationSettings, organizations_of

FIELDS = ("idle_minutes", "max_failures", "lock_minutes", "default_theme", "default_accent")


@dataclass(frozen=True)
class Rules:
    idle_minutes: int
    max_failures: int
    lock_minutes: int
    default_theme: str
    default_accent: str


def env_defaults():
    """The numbers of this installation, used by every company that has not saved its own."""
    return Rules(
        idle_minutes=max(0, settings.SESSION_IDLE_MINUTES or 0),
        max_failures=settings.LOGIN_MAX_FAILURES,
        lock_minutes=settings.LOGIN_LOCK_MINUTES,
        default_theme=UserPreference.Theme.LIGHT,
        default_accent=UserPreference.Accent.GREEN,
    )


def _rules_of(row):
    return Rules(**{name: getattr(row, name) for name in FIELDS})


def rules_for_organization(organization):
    """The rules of one company: its saved row, or the defaults of this installation."""
    row = OrganizationSettings.objects.filter(organization=organization).first()
    return _rules_of(row) if row is not None else env_defaults()


def strictest(rules):
    """One set of rules out of several: the tightest of each kind."""
    if len(rules) == 1:
        return rules[0]
    limits = [r.idle_minutes for r in rules if r.idle_minutes > 0]
    return Rules(
        idle_minutes=min(limits) if limits else 0,
        max_failures=min(r.max_failures for r in rules),
        lock_minutes=max(r.lock_minutes for r in rules),
        default_theme=rules[0].default_theme,
        default_accent=rules[0].default_accent,
    )


def rules_for_user(user):
    """The rules that apply to one person: the strictest of the companies they belong to."""
    companies = list(organizations_of(user))
    if not companies:
        return env_defaults()
    rows = {row.organization_id: row for row in OrganizationSettings.objects.filter(organization__in=companies)}
    found = [_rules_of(rows[c.pk]) if c.pk in rows else env_defaults() for c in companies]
    return strictest(found)


class CompanySettingsForm(forms.ModelForm):
    """Only these five settings can be changed here. The company is never taken from the form."""

    class Meta:
        model = OrganizationSettings
        fields = FIELDS
        labels = {
            "idle_minutes": "Sign people out after (minutes without activity)",
            "max_failures": "Lock an account after this many wrong passwords",
            "lock_minutes": "Keep it locked for (minutes)",
        }
        help_texts = {
            "idle_minutes": "Use 0 to never sign people out by themselves (for a monitoring screen), or a number from 5 to 1440.",
            "max_failures": "A number from 3 to 20. The wrong passwords must come within the lock time below.",
            "lock_minutes": "A number from 1 to 1440. An admin can open a locked account earlier in /admin.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, low, high in (("idle_minutes", 0, 1440), ("max_failures", 3, 20), ("lock_minutes", 1, 1440)):
            self.fields[name].widget.attrs.update({"min": low, "max": high, "step": 1, "inputmode": "numeric"})


def _minutes(value):
    return "never" if value == 0 else "%d min" % value


def changes_text(before, after):
    """
    Words for what changed, for the activity log, or "" if nothing did.
    `before` is a dict of the five values taken before the form was applied; `after` is the saved object.
    """
    themes = dict(UserPreference.Theme.choices)
    accents = dict(UserPreference.Accent.choices)

    def name_of(names, value):
        return names.get(str(value), str(value))

    parts = []
    if before["idle_minutes"] != after.idle_minutes:
        parts.append(
            "Automatic sign-out changed from %s to %s" % (_minutes(before["idle_minutes"]), _minutes(after.idle_minutes))
        )
    if before["max_failures"] != after.max_failures:
        parts.append("Wrong passwords before a lock changed from %d to %d" % (before["max_failures"], after.max_failures))
    if before["lock_minutes"] != after.lock_minutes:
        parts.append("Lock time changed from %d to %d min" % (before["lock_minutes"], after.lock_minutes))
    if str(before["default_theme"]) != str(after.default_theme):
        parts.append(
            "Default theme changed from %s to %s"
            % (name_of(themes, before["default_theme"]), name_of(themes, after.default_theme))
        )
    if str(before["default_accent"]) != str(after.default_accent):
        parts.append(
            "Default colour changed from %s to %s"
            % (name_of(accents, before["default_accent"]), name_of(accents, after.default_accent))
        )
    return "; ".join(parts)
