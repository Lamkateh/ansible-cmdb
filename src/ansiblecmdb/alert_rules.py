"""
User-defined rules for the alerts tab of html_fancy, from the configuration
file. They tell which facts hosts must have, and which values are allowed.
"""
import datetime
import math
import re
from fnmatch import fnmatchcase

_HOST_KEYS = ('hosts', 'exclude_hosts', 'groups', 'exclude_groups')
_CONDITIONS = ('equals', 'not_equals', 'matches', 'not_matches', 'contains', 'min', 'max',
               'min_version', 'max_version', 'max_age_days')
_KEYS = ('fact',) + _HOST_KEYS + ('when',) + _CONDITIONS + ('allow_empty', 'optional', 'problem', 'message')

# If a .fact file can't be used, Ansible reports one of these instead of facts
_FACT_ERRORS = (
    'Could not stat fact (', 'Failure executing fact script (', 'Could not execute fact script (',
    'error loading fact', 'Failed to convert (',
)
_MISSING = object()
# Longer values are cut off in messages
_MAX_VALUE = 200


class InvalidRules(ValueError):
    """
    Raised if the rules can't be used.
    """


#
# Parsing
#

def _strings(value):
    """
    Return a string or a list of strings as a list, or None if it's neither.
    """
    values = value if isinstance(value, list) else [value]
    return values if values and all(isinstance(v, str) and v for v in values) else None


def _scalars(value):
    values = value if isinstance(value, list) else [value]
    return values if values and all(isinstance(v, (str, int, float)) for v in values) else None


def _path(value):
    return _strings(value.split('.') if isinstance(value, str) else value)


def _parse_condition(key, value):
    """
    Return the value of a condition in the form that _violation() needs.
    Raises InvalidRules with what was expected.
    """
    if key in ('equals', 'not_equals', 'contains'):
        values = _scalars(value)
        if values is None:
            raise InvalidRules('text, a number, true, false or a list of those')
        return values
    if key in ('matches', 'not_matches'):
        try:
            return re.compile(value)
        except (re.error, TypeError) as err:
            raise InvalidRules('a regular expression ({})'.format(err)) from None
    if key in ('min_version', 'max_version'):
        # YAML reads 9.10 as the number 9.1
        if isinstance(value, float):
            raise InvalidRules('a version between quotes')
        if isinstance(value, bool) or not isinstance(value, (str, int)) or not _version(value):
            raise InvalidRules('a version')
        return str(value)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise InvalidRules('a number')
    if key == 'max_age_days' and value < 0:
        raise InvalidRules('a number of 0 or more')
    return value


def _parse_rule(rule, section, number):
    def error(text):
        return InvalidRules("rule {}: {}".format(number, text))

    if isinstance(rule, str):
        rule = {'fact': rule}
    if not isinstance(rule, dict):
        raise error("expected the name of a fact or a dictionary")
    for key in rule:
        if key not in _KEYS:
            raise error("unknown key '{}'. Known keys: {}".format(key, ', '.join(_KEYS)))

    path = _path(rule.get('fact'))
    if path is None:
        raise error("'fact' must be a path such as 'backup.status', or a list of names")
    result = {
        'name': 'rule {} of {}'.format(number, section),
        'label': '.'.join(path),
        'path': ['ansible_local'] + path if section == 'local_facts' else path,
        'missing': 'Missing local facts' if section == 'local_facts' else 'Missing facts',
        'conditions': [],
        'when': [],
    }
    for key in _HOST_KEYS:
        result[key] = _strings(rule[key]) if key in rule else []
        if result[key] is None:
            raise error("'{}' must be a pattern or a list of patterns".format(key))
    for key in _CONDITIONS:
        if key in rule:
            try:
                result['conditions'].append((key, _parse_condition(key, rule[key])))
            except InvalidRules as err:
                raise error("'{}' must be {}".format(key, err)) from None
    when = rule.get('when', {})
    if not isinstance(when, dict):
        raise error("'when' must be a dictionary of facts and values")
    for fact, value in when.items():
        fact_path, values = _path(fact), _scalars(value)
        if fact_path is None or values is None:
            raise error("'{}' in 'when' must be text, a number, true, false or a list of those".format(fact))
        result['when'].append((fact_path, values))
    # An empty value can't be compared to anything
    for key, default in (('allow_empty', not result['conditions']), ('optional', False)):
        result[key] = rule.get(key, default)
        if not isinstance(result[key], bool):
            raise error("'{}' must be true or false".format(key))
    for key in ('message', 'problem'):
        result[key] = rule.get(key)
        if key in rule and (not isinstance(result[key], str) or not result[key]):
            raise error("'{}' must be text".format(key))
    return result


def parse_rules(rules, section='local_facts'):
    """
    Check a list of rules and fill in the defaults. Raises InvalidRules if
    there's anything wrong with them. `section` is 'local_facts' if the paths
    are relative to the local facts, or 'facts' if they can be any fact.
    """
    if not isinstance(rules, list):
        raise InvalidRules("expected a list of rules")
    return [_parse_rule(rule, section, number) for number, rule in enumerate(rules, 1)]


#
# Values
#

def _version(value):
    """
    >>> _version('5.15.0-91-generic')
    [5, 15, 0, 91]
    """
    return [int(number) for number in re.findall('[0-9]+', str(value))]


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def age_days(value, now):
    """
    Return how many days ago a date was, or None if it isn't a date. It can be
    in ISO 8601 format or a Unix timestamp. Without a time, only whole days
    count.

    >>> now = datetime.datetime(2026, 1, 31, 12, tzinfo=datetime.timezone.utc)
    >>> [age_days(v, now) for v in ('2026-01-30T00:00:00Z', '2026-01-30', '20260130', 1769774400, 'never')]
    [1.5, 1, 1, 1.0, None]
    """
    text = str(value).strip()
    try:
        if re.fullmatch('[0-9]{8}', text):
            return (now.date() - datetime.datetime.strptime(text, '%Y%m%d').date()).days
        if re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', text):
            return (now.date() - datetime.date.fromisoformat(text)).days
        number = _number(value)
        if number is not None:
            # Some programs use milliseconds
            number = number / 1000 if number > 1e11 else number
            date = datetime.datetime.fromtimestamp(number, datetime.timezone.utc)
        else:
            # Python 3.10 only knows +01:00, and 3 or 6 decimals
            text = re.sub(r'[.,][0-9]+', '', text)
            text = re.sub(r'([+-][0-9]{2})([0-9]{2})$', r'\1:\2', re.sub('[zZ]$', '+00:00', text))
            date = datetime.datetime.fromisoformat(text)
        if date.tzinfo is None:
            date = date.replace(tzinfo=datetime.timezone.utc)
        return (now - date).total_seconds() / 86400
    except (ValueError, OverflowError, OSError):
        return None


def _same(value, expected):
    """
    Local facts in INI format are always text, so types are ignored.
    """
    if isinstance(value, (dict, list)):
        return False
    if isinstance(value, bool) or isinstance(expected, bool):
        return str(value).lower() == str(expected).lower()
    if isinstance(expected, (int, float)):
        return _number(value) == expected
    return str(value) == expected


def _or(values):
    return ' or '.join(str(value).lower() if isinstance(value, bool) else str(value) for value in values)


def _violation(key, expected, value, now):
    """
    Return in what way `value` doesn't meet a condition, or None if it does.
    """
    if key == 'equals':
        return None if any(_same(value, v) for v in expected) else 'expected ' + _or(expected)
    if key == 'not_equals':
        return 'not allowed' if any(_same(value, v) for v in expected) else None
    if key in ('matches', 'not_matches'):
        # Like in YAML, rather than Python's "True"
        text = str(value).lower() if isinstance(value, bool) else str(value)
        if bool(expected.search(text)) == (key == 'matches'):
            return None
        return '{} {}'.format('does not match' if key == 'matches' else 'matches', expected.pattern)
    if key == 'contains':
        if isinstance(value, (list, dict)):
            missing = [e for e in expected if not any(_same(v, e) for v in value)]
        else:
            missing = [e for e in expected if str(e) not in str(value)]
        return 'does not contain ' + ', '.join(str(e) for e in missing) if missing else None
    if key in ('min', 'max'):
        number = _number(value)
        if number is None:
            return 'not a number'
        if key == 'min':
            return 'expected at least {}'.format(expected) if number < expected else None
        return 'expected at most {}'.format(expected) if number > expected else None
    if key in ('min_version', 'max_version'):
        version, limit = _version(value) if isinstance(value, (str, int, float)) else [], _version(expected)
        if not version:
            return 'not a version'
        version += [0] * (len(limit) - len(version))
        if key == 'min_version':
            return 'expected at least version {}'.format(expected) if version < limit else None
        # A maximum of 22 includes 22.04
        return 'expected at most version {}'.format(expected) if version[:len(limit)] > limit else None
    if key == 'max_age_days':
        age = age_days(value, now)
        if age is None:
            return 'not a date'
        return '{} days ago, expected at most {}'.format(int(age), expected) if age > expected else None
    raise AssertionError(key)


def _find(facts, path):
    """
    Return the value of a fact, or _MISSING. The "ansible_" at the start of the
    first name can be left out, and numbers select an item of a list.
    """
    value = facts
    for depth, key in enumerate(path):
        if isinstance(value, dict):
            if depth == 0 and key not in value:
                key = 'ansible_' + key
            value = value.get(key, _MISSING)
        elif isinstance(value, list) and re.fullmatch('[0-9]{1,9}', key) and int(key) < len(value):
            value = value[int(key)]
        else:
            return _MISSING
    return value


#
# Checking
#

def _applies(rule, name, host):
    groups = set(host.get('groups') or []) | {'all'}

    def matches(key, values):
        return any(fnmatchcase(value, pattern) for pattern in rule[key] for value in values)

    return ((not rule['hosts'] or matches('hosts', [name]))
            and (not rule['groups'] or matches('groups', groups))
            and not matches('exclude_hosts', [name])
            and not matches('exclude_groups', groups))


def _check(rule, facts, shown_facts, now):
    """
    Return a [type of problem, message] for the fact that `rule` is about, or
    None if there's nothing wrong with it. Messages only contain values that
    are the same in `shown_facts`.
    """
    for path, values in rule['when']:
        value = _find(facts, path)
        if value is _MISSING or not any(_same(value, v) for v in values):
            return None

    path, kind, shown = rule['path'], rule['missing'], ''
    if path[0] in ('ansible_local', 'local'):
        error = _find(facts, path[:2])
        if isinstance(error, str) and error.startswith(_FACT_ERRORS):
            return [rule['problem'] or kind, '{}: {}'.format(rule['label'], error.strip())]

    value = _find(facts, path)
    if value is _MISSING:
        if rule['optional']:
            return None
        problem = 'is missing'
    elif value is None or value in ('', [], {}):
        if rule['allow_empty']:
            return None
        problem = 'is empty'
    else:
        violations = (_violation(key, expected, value, now) for key, expected in rule['conditions'])
        violation = next((v for v in violations if v), None)
        if not violation:
            return None
        kind = 'Unexpected value'
        if _find(shown_facts, path) == value:
            shown = str(value).lower() if isinstance(value, bool) else str(value)
            shown = shown if len(shown) <= _MAX_VALUE else shown[:_MAX_VALUE] + '…'
            problem = 'is {} ({})'.format(shown, violation)
        else:
            shown, problem = '********', 'has an unexpected value'
    message = rule['message'].replace('{value}', shown) if rule['message'] else problem
    return [rule['problem'] or kind, '{}: {}'.format(rule['label'], message)]


def check_hosts(hosts, rules, shown_hosts=None, now=None):
    """
    Check `hosts` against `rules`. Returns a tuple of:

    * The problems by host name, as lists of [type of problem, message].
    * The names of the rules that don't apply to any host.

    `shown_hosts` are the same hosts with masked secrets. Values that are
    different in there don't appear in messages.

    Hosts without any facts are left out, since they are reported already.

    >>> rules = parse_rules(['backup.status', {'fact': 'raid', 'groups': 'physical'}])
    >>> check_hosts({'a': {'ansible_facts': {'ansible_local': {'backup': {}}}}}, rules)
    ({'a': [['Missing local facts', 'backup.status: is missing']]}, ['rule 2 of local_facts'])
    """
    now = now or datetime.datetime.now(datetime.timezone.utc)
    shown_hosts = hosts if shown_hosts is None else shown_hosts
    problems, used = {}, set()
    for name, host in hosts.items():
        facts = host.get('ansible_facts')
        for rule in rules:
            if not _applies(rule, name, host):
                continue
            used.add(rule['name'])
            if not facts or not isinstance(facts, dict):
                continue
            problem = _check(rule, facts, shown_hosts[name]['ansible_facts'], now)
            if problem:
                problems.setdefault(name, []).append(problem)
    return problems, [rule['name'] for rule in rules if rule['name'] not in used]
