"""
Small helper to read settings from environment variables and an optional .env file.

Why this file exists:
  Secrets (SECRET_KEY, database password, ...) must never be written in code or Git.
  They live in the environment. On a laptop they can sit in a local `.env` file
  (which is ignored by Git). On a server they are set as real environment variables.

Rules:
  * A real environment variable always wins over the .env file.
  * In .env, put one NAME=value per line. Comments start with # on their own line.
  * Do not write a comment after a value (the # would become part of the value).
"""

import ipaddress
import os
from pathlib import Path

TRUE_WORDS = {"1", "true", "yes", "on"}
FALSE_WORDS = {"0", "false", "no", "off"}


class EnvError(RuntimeError):
    """Raised when a required setting is missing or has a wrong format."""


def load_env_file(path):
    """Read NAME=value lines from `path` into os.environ (existing variables are kept)."""
    path = Path(path)
    if not path.is_file():
        return
    # utf-8-sig removes the invisible BOM that Windows editors sometimes add.
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if name:
            os.environ.setdefault(name, value)


def get(name, default=None, required=False):
    """Return the value of `name`; fail with a clear message if it is required and empty."""
    value = os.environ.get(name)
    if value is None or value == "":
        if required:
            raise EnvError(
                f"Missing setting {name}. Add it to the .env file "
                f"(see .env.example) or set it as an environment variable."
            )
        return default
    return value


def get_bool(name, default=False):
    """True/False setting. Accepts: 1/0, true/false, yes/no, on/off."""
    value = get(name)
    if value is None:
        return default
    word = value.strip().lower()
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    raise EnvError(f"Setting {name} must be true or false, got {value!r}.")


def get_int(name, default=0):
    """Whole-number setting."""
    value = get(name)
    if value is None:
        return default
    try:
        return int(value.strip())
    except ValueError:
        raise EnvError(f"Setting {name} must be a whole number, got {value!r}.") from None


def get_list(name, default=None, required=False):
    """Comma separated setting, e.g. a.com,b.com -> ['a.com', 'b.com']."""
    value = get(name, required=required)
    if value is None:
        return list(default or [])
    return [item.strip() for item in value.split(",") if item.strip()]


def get_ip_networks(name):
    """Comma separated IP addresses or networks, e.g. 127.0.0.1,10.0.0.0/8 -> a list of network objects."""
    networks = []
    for item in get_list(name):
        try:
            networks.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            raise EnvError(
                f"Setting {name} must list IP addresses or networks like 127.0.0.1 or 10.0.0.0/8, got {item!r}."
            ) from None
    return networks
    