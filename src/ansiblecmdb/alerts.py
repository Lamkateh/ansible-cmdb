"""
Hosts whose facts couldn't be gathered properly or are incomplete, for the
alerts tab of html_fancy.
"""

# Longer messages, such as Python tracebacks, are cut off
MAX_MESSAGE = 1000


def _message(host):
    """
    Return what Ansible reported about a host, without repetitions.
    """
    results = [host]
    # The gather_facts action reports the errors of each module separately
    failed_modules = host.get('failed_modules')
    if isinstance(failed_modules, dict):
        results += [result for result in failed_modules.values() if isinstance(result, dict)]

    parts = []
    for result in results:
        for key in ('msg', 'module_stderr'):
            part = str(result.get(key) or '').strip()
            if part and part not in parts:
                parts.append(part)
    message = '\n'.join(parts)
    return message if len(message) <= MAX_MESSAGE else message[:MAX_MESSAGE] + '…'


def find_alerts(hosts, fact_errors=None, rule_problems=None, skip_empty=False):
    """
    Return the hosts with problems, sorted by name. `fact_errors` contains the
    errors for files that couldn't be read, by host name. Those hosts aren't
    always in `hosts`. `rule_problems` is what alert_rules.check_hosts() found.
    It's only reported for hosts whose facts were gathered without problems.

    `listed` tells whether the rest of the page has the host, which leaves out
    hosts without facts if `skip_empty` is True.

    >>> find_alerts({'a': {'ansible_facts': {'x': 1}}, 'b': {'unreachable': True, 'msg': 'Timeout'}})
    [{'host': 'b', 'problem': 'Unreachable', 'msg': 'Timeout', 'listed': True}]
    """
    fact_errors = fact_errors or {}
    rule_problems = rule_problems or {}
    alerts = []
    for name in sorted(set(hosts) | set(fact_errors)):
        host = hosts.get(name, {})
        message = _message(host)
        if name in fact_errors:
            problem = 'Unreadable facts'
            message = 'The file with the facts is not valid: {}'.format(fact_errors[name])
        elif host.get('unreachable') is True:
            problem = 'Unreachable'
        elif host.get('failed') is True:
            problem = 'Gathering failed'
        elif not host.get('ansible_facts'):
            problem = 'No facts'
            message = message or 'There are no facts for this host.'
        elif name in rule_problems:
            problem, message = 'Missing local facts', '\n'.join(rule_problems[name])
        else:
            continue
        alerts.append({
            'host': name,
            'problem': problem,
            'msg': message,
            'listed': name in hosts and (not skip_empty or 'ansible_facts' in host),
        })
    return alerts
