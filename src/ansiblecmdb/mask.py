"""
Mask secrets in host information, so they don't end up in the output.

Secrets are recognized by the name of the variable or fact they're in. The only
things that are recognized by their value are passwords in URLs and private
keys in PEM format.
"""

import re

MASK = '********'

# These match anywhere in a name, ignoring case
_SECRET_NAMES = [
    r'passw(or)?d', r'passphrase', r'secret', r'token', r'credential',
    r'(api|access|private|encryption|master|signing)[_-]?key',
    # Too short to match within words: 'ansible_ssh_pass' is a secret, but
    # 'bypass' isn't. $PWD and $OLDPWD are directories.
    r'(^|[_-])pass($|[_-])', r'[_-](pwd|pw)($|[_-])',
    # The convention for variables that come from a vault
    r'^vault_',
]
_URL_PASSWORD = re.compile(r'(://[^/\s:@]*:)[^/\s@]+(?=@)')


def _is_secret(value):
    # An empty value or a switch such as `password_authentication: true` gives
    # nothing away
    return value is not None and not isinstance(value, bool) and value not in ('', [], {})


def mask_hosts(hosts, extra_names=()):
    """
    Return a copy of `hosts` in which the values of all variables and facts
    with a name that looks like that of a secret are masked. `extra_names` are
    additional (parts of) names to mask.

    >>> hosts = {'a': {'hostvars': {'db_password': 'x', 'port': 1, 'url': 'http://me:x@host/'}}}
    >>> mask_hosts(hosts)
    {'a': {'hostvars': {'db_password': '********', 'port': 1, 'url': 'http://me:********@host/'}}}
    """
    names = re.compile('|'.join(_SECRET_NAMES + [re.escape(n) for n in extra_names]), re.IGNORECASE)

    def mask(value):
        if isinstance(value, dict):
            result = {}
            for k, v in value.items():
                result[k] = MASK if names.search(str(k)) and _is_secret(v) else mask(v)
            # Lists of variables, such as [{'name': 'DB_PASSWORD', 'value': 'x'}]
            for name_key in ('name', 'key'):
                name = value.get(name_key)
                if isinstance(name, str) and names.search(name) and _is_secret(value.get('value')):
                    result['value'] = MASK
            return result
        elif isinstance(value, list):
            return [mask(v) for v in value]
        elif isinstance(value, str):
            if 'PRIVATE KEY-----' in value:
                return MASK
            return _URL_PASSWORD.sub(r'\g<1>' + MASK, value)
        return value

    # The names of the hosts themselves are not names of secrets
    return {hostname: mask(host) for hostname, host in hosts.items()}
