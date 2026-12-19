"""
User-defined rules (`--alert-rules`) for the alerts tab of html_fancy. They
tell which local facts hosts must have.
"""
from fnmatch import fnmatchcase

import yaml

_HOST_KEYS = ('hosts', 'exclude_hosts', 'groups', 'exclude_groups')
_KEYS = ('fact', 'message', 'allow_empty') + _HOST_KEYS

# If a .fact file can't be used, Ansible reports one of these instead of facts
_FACT_ERRORS = (
    'Could not stat fact (', 'Failure executing fact script (', 'Could not execute fact script (',
    'error loading fact', 'Failed to convert (',
)
_MISSING = object()


class InvalidRules(ValueError):
    """
    Raised if the file with rules can't be used.
    """


def _strings(value):
    """
    Return a string or a list of strings as a list, or None if it's neither.
    """
    values = value if isinstance(value, list) else [value]
    return values if values and all(isinstance(v, str) and v for v in values) else None


def _parse_rule(rule, number):
    if isinstance(rule, str):
        rule = {'fact': rule}
    if not isinstance(rule, dict):
        raise InvalidRules("rule {}: expected the name of a fact or a dictionary".format(number))
    for key in rule:
        if key not in _KEYS:
            raise InvalidRules("rule {}: unknown key '{}'. Known keys: {}".format(number, key, ', '.join(_KEYS)))

    fact = rule.get('fact')
    path = _strings(fact.split('.') if isinstance(fact, str) else fact)
    if path is None:
        raise InvalidRules("rule {}: 'fact' must be a path such as 'backup.status', or a list of names".format(number))
    result = {'path': path, 'message': rule.get('message'), 'allow_empty': rule.get('allow_empty', True)}
    if result['message'] is not None and not isinstance(result['message'], str):
        raise InvalidRules("rule {}: 'message' must be text".format(number))
    if not isinstance(result['allow_empty'], bool):
        raise InvalidRules("rule {}: 'allow_empty' must be true or false".format(number))
    for key in _HOST_KEYS:
        result[key] = _strings(rule[key]) if key in rule else []
        if result[key] is None:
            raise InvalidRules("rule {}: '{}' must be a pattern or a list of patterns".format(number, key))
    return result


def parse_rules(contents):
    """
    Parse the contents of a file with rules. Raises InvalidRules if there's
    anything wrong with it, so that a typo doesn't go unnoticed.
    """
    try:
        data = yaml.safe_load(contents)
    except yaml.YAMLError as err:
        raise InvalidRules(str(err)) from None
    if not isinstance(data, dict) or list(data) != ['local_facts'] or not isinstance(data['local_facts'], list):
        raise InvalidRules("expected a single key 'local_facts' with a list of rules")
    return [_parse_rule(rule, number) for number, rule in enumerate(data['local_facts'], 1)]


def _applies(rule, name, host):
    groups = set(host.get('groups') or []) | {'all'}

    def matches(key, values):
        return any(fnmatchcase(value, pattern) for pattern in rule[key] for value in values)

    return ((not rule['hosts'] or matches('hosts', [name]))
            and (not rule['groups'] or matches('groups', groups))
            and not matches('exclude_hosts', [name])
            and not matches('exclude_groups', groups))


def _check(rule, local_facts):
    """
    Return what's wrong with the fact that `rule` is about, or None.
    """
    label = '.'.join(rule['path'])
    value = local_facts
    for depth, key in enumerate(rule['path']):
        value = value.get(key, _MISSING) if isinstance(value, dict) else _MISSING
        if depth == 0 and isinstance(value, str) and value.startswith(_FACT_ERRORS):
            return '{}: {}'.format(label, value.strip())
    if value is _MISSING:
        problem = 'is missing'
    elif not rule['allow_empty'] and (value is None or value in ('', [], {})):
        problem = 'is empty'
    else:
        return None
    return '{}: {}'.format(label, rule['message'] or problem)


def check_hosts(hosts, rules):
    """
    Check `hosts` against `rules`. Returns a tuple of:

    * The problems, as lists of messages by host name.
    * The numbers of the rules that don't apply to any host.

    Hosts without any facts are left out, since they are reported already.

    >>> rules = parse_rules('local_facts: [backup.status, {fact: raid, groups: physical}]')
    >>> check_hosts({'a': {'ansible_facts': {'ansible_local': {'backup': {}}}}}, rules)
    ({'a': ['backup.status: is missing']}, [2])
    """
    problems, unused = {}, set(range(1, len(rules) + 1))
    for name, host in hosts.items():
        facts = host.get('ansible_facts')
        for number, rule in enumerate(rules, 1):
            if not _applies(rule, name, host):
                continue
            unused.discard(number)
            if not facts or not isinstance(facts, dict):
                continue
            problem = _check(rule, facts.get('ansible_local'))
            if problem:
                problems.setdefault(name, []).append(problem)
    return problems, sorted(unused)
