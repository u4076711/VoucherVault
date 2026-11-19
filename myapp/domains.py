"""Helpers for the shop website (domain) stored on each voucher."""
import re
from urllib.parse import urlsplit

DOMAIN_RE = re.compile(
    r'^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$'
)


def normalize_domain(value):
    """Turn user input like 'https://www.Amazon.co.uk/gift' into 'amazon.co.uk'.

    Returns None for empty input and raises ValueError if the result is not a
    valid domain name.
    """
    if value is None:
        return None
    value = str(value).strip().lower()
    if not value:
        return None
    if '://' not in value:
        value = '//' + value
    host = urlsplit(value).hostname or ''
    host = host.rstrip('.')
    if host.startswith('www.'):
        host = host[4:]
    if not DOMAIN_RE.match(host):
        raise ValueError(f'"{value.lstrip("/")}" is not a valid domain')
    return host


def domain_from_logo_slug(logo_slug):
    """logo.dev slugs are domains (e.g. amazon.com). Return None if it isn't one."""
    try:
        return normalize_domain(logo_slug)
    except ValueError:
        return None
