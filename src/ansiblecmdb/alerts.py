"""
Hosts that need attention, for the alerts tab of html_fancy: their facts
couldn't be gathered, or there's something wrong according to the facts.
"""
import datetime

from ansiblecmdb.summary import facts_age, file_systems, format_bytes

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


def _fact_problems(host, rule_problems, old_days, full_percent, now):
    """
    Return the problems of a host with facts, as messages by type of problem.
    """
    facts = host['ansible_facts']
    problems = {}
    if old_days is not None:
        age = facts_age(facts, now)
        if age is not None and age > old_days:
            problems['Old facts'] = ['Gathered {} days ago, on {}'.format(
                int(age), facts['ansible_date_time']['iso8601'][:10])]
    if full_percent is not None:
        for mount, used, total in file_systems(facts):
            percent = used / total * 100
            if percent >= full_percent:
                problems.setdefault('Full file system', []).append(
                    '{}: {:.0f}% of {} used'.format(mount, percent, format_bytes(total)))
    for problem, message in rule_problems:
        problems.setdefault(problem, []).append(message)
    return problems


def find_alerts(hosts, fact_errors=None, rule_problems=None, skip_empty=False, old_days=None, full_percent=None,
                now=None):
    """
    Return the problems of all hosts, sorted by host name. There's one item for
    each host and type of problem.

    `fact_errors` contains the errors for files that couldn't be read, by host
    name. Those hosts aren't always in `hosts`.

    The other problems are only reported for hosts whose facts were gathered
    without errors. `rule_problems` is what alert_rules.check_hosts() found.
    With `old_days`, facts older than that are reported, and with
    `full_percent`, file systems that are at least that full.

    `listed` tells whether the rest of the page has the host, which leaves out
    hosts without facts if `skip_empty` is True.

    >>> find_alerts({'a': {'ansible_facts': {'x': 1}}, 'b': {'unreachable': True, 'msg': 'Timeout'}})
    [{'host': 'b', 'problem': 'Unreachable', 'msg': 'Timeout', 'groups': [], 'listed': True}]
    """
    fact_errors = fact_errors or {}
    rule_problems = rule_problems or {}
    now = now or datetime.datetime.now(datetime.timezone.utc)
    alerts = []
    for name in sorted(set(hosts) | set(fact_errors)):
        host = hosts.get(name, {})
        message = _message(host)
        if name in fact_errors:
            problems = {'Unreadable facts': ['The file with the facts is not valid: {}'.format(fact_errors[name])]}
        elif host.get('unreachable') is True:
            problems = {'Unreachable': [message]}
        elif host.get('failed') is True:
            problems = {'Gathering failed': [message]}
        elif not host.get('ansible_facts'):
            problems = {'No facts': [message or 'There are no facts for this host.']}
        else:
            problems = _fact_problems(host, rule_problems.get(name, []), old_days, full_percent, now)
        for problem, messages in problems.items():
            alerts.append({
                'host': name,
                'problem': problem,
                'msg': '\n'.join(messages),
                'groups': sorted(str(g) for g in set(host.get('groups') or []) - {'all', 'ungrouped'}),
                'listed': name in hosts and (not skip_empty or 'ansible_facts' in host),
            })
    return alerts
