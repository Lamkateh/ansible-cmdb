"""
The alerts option of html_fancy adds a tab with the hosts whose facts couldn't
be gathered, or that lack the local facts required by the configuration.
"""
import datetime
import doctest
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

import ansiblecmdb.alert_rules
import ansiblecmdb.alerts
from ansiblecmdb.alert_rules import InvalidRules, age_days, check_hosts, parse_rules
from ansiblecmdb.alerts import MAX_MESSAGE, find_alerts

NOW = datetime.datetime(2026, 1, 31, 12, tzinfo=datetime.timezone.utc)
GOOD = {'ansible_facts': {'ansible_distribution': 'Debian'}}


class FindAlertsTestCase(unittest.TestCase):
    def testDocs(self):
        self.assertEqual(doctest.testmod(ansiblecmdb.alerts).failed, 0)

    def testProblems(self):
        alerts = find_alerts({
            'failed': dict(GOOD, failed=True, msg='Timeout'),
            'empty': {'ansible_facts': {}},
            'good': dict(GOOD, failed=False, unreachable=False),
            'never': {'hostvars': {}},
            'truncated': {},
            'unreachable': {'unreachable': True, 'msg': 'No route'},
        }, {'truncated': 'Bad JSON', 'unlisted': 'Bad JSON'})
        self.assertEqual([(a['host'], a['problem'], a['listed']) for a in alerts], [
            ('empty', 'No facts', True),
            ('failed', 'Gathering failed', True),
            ('never', 'No facts', True),
            ('truncated', 'Unreadable facts', True),
            ('unlisted', 'Unreadable facts', False),
            ('unreachable', 'Unreachable', True),
        ])

    def testMessages(self):
        def message(**host):
            return find_alerts({'a': dict(host, failed=True)})[0]['msg']
        self.assertEqual(message(), '')
        self.assertEqual(message(msg=['a', 1]), "['a', 1]")
        self.assertEqual(message(msg='MODULE FAILURE', module_stderr='no python\n'), 'MODULE FAILURE\nno python')
        self.assertEqual(message(msg='x', failed_modules={'setup': {'msg': 'x', 'module_stderr': 'y'}, 'z': None}),
                         'x\ny')
        self.assertEqual(len(message(msg='x' * 5000)), MAX_MESSAGE + 1)

    def testFactProblems(self):
        facts = {
            'ansible_date_time': {'iso8601': '2026-01-01T00:00:00Z'},
            'ansible_mounts': [{'mount': '/', 'fstype': 'ext4', 'size_total': 100 * 1024 ** 3, 'size_available': 8 * 1024 ** 3},
                               {'mount': '/x', 'fstype': 'ext4', 'size_total': 100, 'size_available': 50}],
        }
        hosts = {'a': {'groups': {'all', 'web', 'db'}, 'ansible_facts': facts}, 'dead': {'unreachable': True}}
        rules = {'a': [['Backups', 'x'], ['Missing facts', 'y'], ['Backups', 'z']]}

        def problems(**kwargs):
            return [(a['host'], a['problem'], a['msg']) for a in find_alerts(hosts, now=NOW, **kwargs)]
        dead = ('dead', 'Unreachable', '')
        self.assertEqual(problems(), [dead])
        self.assertEqual(problems(old_days=31, full_percent=93), [dead])
        self.assertEqual(problems(old_days=30, full_percent=92, rule_problems=rules), [
            ('a', 'Old facts', 'Gathered 30 days ago, on 2026-01-01'),
            ('a', 'Full file system', '/: 92% of 100 GiB used'),
            ('a', 'Backups', 'x\nz'),
            ('a', 'Missing facts', 'y'),
            dead,
        ])
        self.assertEqual(find_alerts(hosts, old_days=1, now=NOW)[0]['groups'], ['db', 'web'])

    def testSkipEmpty(self):
        alerts = find_alerts({'a': {}, 'b': dict(GOOD, failed=True)}, skip_empty=True)
        self.assertEqual([a['listed'] for a in alerts], [False, True])


class AlertRulesTestCase(unittest.TestCase):
    def check(self, rules, local, name='web1', groups=('web', 'prod')):
        hosts = {name: {'groups': set(groups), 'ansible_facts': {'x': 1, 'ansible_local': local}}}
        return [message for _, message in check_hosts(hosts, parse_rules(rules))[0].get(name, [])]

    def testDocs(self):
        self.assertEqual(doctest.testmod(ansiblecmdb.alert_rules).failed, 0)

    def testPaths(self):
        local = {'app': {'general': {'port': 0}, 'none': None}, 'my.app': {'v': 1}, 'text': 'x'}
        for fact in ('app', 'app.general.port', 'app.none', ['my.app', 'v'], 'text'):
            self.assertEqual(self.check([fact if isinstance(fact, str) else {'fact': fact}], local), [])
        for fact in ('other', 'app.general.host', 'app.none.x', 'my.app', 'text.x'):
            self.assertEqual(self.check([fact], local), [fact + ': is missing'])
        for local in (None, [], 'x'):
            self.assertEqual(self.check(['app'], local), ['app: is missing'])

    def testEmpty(self):
        for value in (None, '', [], {}):
            self.assertEqual(self.check(['a'], {'a': value}), [])
            self.assertEqual(self.check([{'fact': 'a', 'allow_empty': False}], {'a': value}), ['a: is empty'])
        for value in (0, False, 'x'):
            self.assertEqual(self.check([{'fact': 'a', 'allow_empty': False}], {'a': value}), [])

    def testHosts(self):
        for applies, rule in (
            (True, {'groups': 'web'}), (True, {'groups': ['db', 'pr*']}), (True, {'groups': 'all'}),
            (False, {'groups': 'db'}), (False, {'exclude_groups': 'prod'}), (False, {'groups': 'WEB'}),
            (True, {'hosts': 'web?'}), (False, {'hosts': ['db*']}), (False, {'exclude_hosts': 'web*'}),
            (False, {'groups': 'web', 'hosts': 'db*'}), (False, {'groups': 'web', 'exclude_groups': 'prod'}),
        ):
            self.assertEqual(bool(self.check([dict(rule, fact='a')], {})), applies, rule)

    def testMessages(self):
        self.assertEqual(self.check(['a', {'fact': 'b.c', 'message': 'See the wiki'}], {}),
                         ['a: is missing', 'b.c: See the wiki'])
        error = 'Failure executing fact script (/etc/ansible/facts.d/a.fact), rc: 1, err: oops'
        self.assertEqual(self.check(['a', 'a.b'], {'a': error}), ['a: ' + error, 'a.b: ' + error])

    def testConditions(self):
        for value, ok, wrong in (
            ('ok', {'equals': 'ok'}, {'equals': ['OK', 'fine']}),
            ('true', {'equals': True}, {'not_equals': True}),
            (True, {'equals': 'true'}, {'equals': 1}),
            ('7.0', {'equals': 7}, {'not_equals': [1, 7]}),
            (0, {'equals': 0}, {'min': 1}),
            ('8', {'min': 8, 'max': 8}, {'min': 4, 'max': 7.5}),
            ('many', {'not_equals': 'few'}, {'max': 5}),
            ('5.15.0-91-generic', {'min_version': '5.15'}, {'min_version': '5.15.0.92'}),
            ('22.04', {'max_version': 22}, {'max_version': '22.03'}),
            ('9', {'min_version': '9.0'}, {'min_version': 10}),
            (9.1, {'min_version': '9.1'}, {'min_version': '9.2'}),
            ('rolling', {'matches': '^roll'}, {'min_version': '1'}),
            ('abc', {'matches': 'b'}, {'not_matches': 'b'}),
            (True, {'matches': '^true$'}, {'matches': 'True'}),
            ('abc', {'contains': 'bc'}, {'contains': ['bc', 'd']}),
            (['1.1.1.1', 8], {'contains': ['1.1.1.1', 8]}, {'contains': '1.1'}),
            ({'sshd': 1}, {'contains': 'sshd'}, {'equals': 'sshd'}),
            ('2026-01-24T12:00:00Z', {'max_age_days': 7}, {'max_age_days': 6.9}),
            ('2026-01-24', {'max_age_days': 7}, {'max_age_days': 6}),
            ('never', {'equals': 'never'}, {'max_age_days': 9999}),
        ):
            hosts = {'a': {'ansible_facts': {'ansible_x': value}}}
            for condition, expected in ((ok, 0), (wrong, 1)):
                problems, _ = check_hosts(hosts, parse_rules([dict(condition, fact='ansible_x')], 'facts'), now=NOW)
                self.assertEqual(len(problems), expected, (value, condition))
                if expected:
                    self.assertEqual(problems['a'][0][0], 'Unexpected value')

    def testDates(self):
        for text in ('2026-01-30T12:00:00+00:00', '2026-01-30T13:00:00.123456789+0100', '2026-01-30 12:00:00',
                     '1769774400', 1769774400000):
            self.assertAlmostEqual(age_days(text, NOW), 1, places=3, msg=text)
        for value in (None, '', 'x', [], {}, True, 1e300, '2026-13-01', '99999999', float('nan')):
            self.assertIsNone(age_days(value, NOW), value)

    def testEmptyWithCondition(self):
        rule = {'fact': 'a', 'equals': 'x'}
        self.assertEqual(self.check([rule], {'a': ''}), ['a: is empty'])
        self.assertEqual(self.check([dict(rule, allow_empty=True)], {'a': ''}), [])

    def testOptionalAndWhen(self):
        rule = {'fact': 'a', 'min': 5}
        self.assertEqual(self.check([dict(rule, optional=True)], {}), [])
        self.assertEqual(self.check([dict(rule, optional=True)], {'a': 1}), ['a: is 1 (expected at least 5)'])
        for when, applies in (({'x': 1}, True), ({'x': [2, 1]}, True), ({'x': 2}, False), ({'y': 1}, False),
                              ({'x': 1, 'local.a': 2}, False), ({'ansible_local.a': 1}, True)):
            self.assertEqual(bool(self.check([dict(rule, when=when)], {'a': 1})), applies, when)

    def testAnyFact(self):
        facts = {'ansible_distribution': 'Debian', 'ansible_dns': {'nameservers': ['1.1.1.1']},
                 'ansible_local': {'a': 'error loading facts'}}
        rules = parse_rules(['distribution', 'ansible_dns.nameservers.0', 'dns.nameservers.1', 'ansible_local.a'], 'facts')
        problems, _ = check_hosts({'a': {'ansible_facts': facts}}, rules)
        self.assertEqual(problems, {'a': [['Missing facts', 'dns.nameservers.1: is missing'],
                                          ['Missing facts', 'ansible_local.a: error loading facts']]})

    def testCustomTexts(self):
        rules = parse_rules([{'fact': 'a', 'max': 1, 'problem': 'Backups', 'message': 'was {value}'}])
        hosts = {'a': {'ansible_facts': {'ansible_local': {'a': 'x' * 300}}}}
        self.assertEqual(check_hosts(hosts, rules)[0], {'a': [['Backups', 'a: was ' + 'x' * 200 + '…']]})

    def testMaskedValues(self):
        rules = parse_rules([{'fact': 'a', 'equals': 'x'}, {'fact': 'a', 'equals': 'x', 'message': '{value}!'}])
        hosts = {'a': {'ansible_facts': {'ansible_local': {'a': 'hunter2'}}}}
        shown = {'a': {'ansible_facts': {'ansible_local': {'a': '********'}}}}
        self.assertEqual([m for _, m in check_hosts(hosts, rules, shown)[0]['a']],
                         ['a: has an unexpected value', 'a: ********!'])

    def testHostsWithoutFacts(self):
        self.assertEqual(check_hosts({'dead': {'unreachable': True}}, parse_rules(['a'])), ({}, []))
        alerts = find_alerts({'a': dict(GOOD, failed=True)}, rule_problems={'a': [['Missing local facts', 'x: is missing']]})
        self.assertEqual([a['problem'] for a in alerts], ['Gathering failed'])

    def testInvalid(self):
        for rules in (None, 'a', {'fact': 'a'}, [1], ['a..b'], [{'group': 'x', 'fact': 'a'}], [{'groups': 'x'}],
                      [{'fact': 'a', 'groups': []}], [{'fact': 'a', 'hosts': [1]}],
                      [{'fact': 'a', 'allow_empty': 'no'}], [{'fact': 'a', 'message': 1}],
                      [{'fact': 'a', 'min': '5'}], [{'fact': 'a', 'max': True}], [{'fact': 'a', 'min_version': 9.10}],
                      [{'fact': 'a', 'max_version': 'x'}], [{'fact': 'a', 'matches': '('}], [{'fact': 'a', 'matches': 1}],
                      [{'fact': 'a', 'equals': None}], [{'fact': 'a', 'equals': []}], [{'fact': 'a', 'contains': {}}],
                      [{'fact': 'a', 'max_age_days': -1}], [{'fact': 'a', 'when': 'b'}], [{'fact': 'a', 'when': {'b': None}}],
                      [{'fact': 'a', 'optional': 1}], [{'fact': 'a', 'problem': ''}]):
            with self.assertRaises(InvalidRules, msg=rules):
                parse_rules(rules)


class AlertsPageTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = tmp.name
        self.out = os.path.join(tmp.name, 'out')
        os.mkdir(self.out)
        self.write('good', json.dumps(GOOD))

    def write(self, name, contents):
        with open(os.path.join(self.out, name), 'w', encoding='utf-8') as f:
            f.write(contents)

    def render(self, params=None, *args):
        cmd = [sys.executable, '-m', 'ansiblecmdb.cli', '-q', *args]
        if params:
            cmd += ['-p', params]
        return subprocess.run(cmd + [self.out], stdout=subprocess.PIPE, check=True, cwd=self.cwd).stdout.decode('utf-8')

    def writeProblems(self):
        self.write('dead', json.dumps({'unreachable': True, 'msg': '<script>alert(1)</script>'}))
        self.write('truncated', '{"ansible_facts": {')

    def testOffByDefault(self):
        self.writeProblems()
        for text in ('id="alerts"', 'id="views"', 'cmdbShowView'):
            self.assertNotIn(text, self.render())
        self.assertNotIn('id="alerts"', self.render('summary=1'))

    def testNoProblems(self):
        html = self.render('alerts=1')
        self.assertIn('>Alerts</button>', html)
        self.assertNotIn('class="badge"', html)
        self.assertIn('No problems', html)

    def testProblems(self):
        self.writeProblems()
        for params in ('alerts=1', 'alerts=1,summary=1', 'alerts=1,compress=1', 'alerts=1,skip_empty=1'):
            html = self.render(params)
            self.assertIn('>Alerts <span class="badge">2</span></button>', html)
            self.assertEqual('id="summary"' in html, 'summary' in params)
            alerts = html.split('<div id="alerts">')[1].split('</table>')[0]
            self.assertEqual(re.findall('class="problem">([^<]*)', alerts), ['Unreachable', 'Unreadable facts'])
            self.assertIn('Unreachable <span class="count">1</span></button>', alerts)
            self.assertEqual('href="#dead"' in alerts, 'skip_empty' not in params)
            self.assertNotIn('href="#truncated"', alerts)
            self.assertNotIn('<script>alert(1)', html)

    def testLimit(self):
        self.writeProblems()
        self.assertNotIn('class="badge"', self.render('alerts=1', '-l', 'good'))

    def testSplit(self):
        self.writeProblems()
        self.render('alerts=1', '-t', 'html_fancy_split')
        with open(os.path.join(self.cwd, 'cmdb', 'index.html'), encoding='utf-8') as f:
            html = f.read()
        self.assertIn('<span class="badge">2</span>', html)
        self.assertIn('<a href="dead.html">', html.split('<div id="alerts">')[1])

    def testRules(self):
        config = os.path.join(self.cwd, 'cmdb.yml')
        self.write('web', json.dumps({'ansible_facts': {'ansible_local': {'secret': {'a': 1}, 'b': 'error loading fact <b>'}}}))
        with open(config, 'w') as f:
            f.write('alerts: {local_facts: [secret.a, secret.c, {fact: b, hosts: web}]}')
        # Masking must not hide that a fact is missing
        for args in ((), ('--mask',), ('-t', 'html_fancy_split')):
            html = self.render(None, '--config', config, *args)
            if args[:1] == ('-t',):
                with open(os.path.join(self.cwd, 'cmdb', 'index.html'), encoding='utf-8') as f:
                    html = f.read()
            self.assertIn('<span class="badge">2</span>', html)
            alerts = html.split('<div id="alerts">')[1].split('</table>')[0]
            self.assertEqual(re.findall('class="msg">([^<]*)', alerts), [
                'secret.a: is missing\nsecret.c: is missing', 'secret.c: is missing\nb: error loading fact &lt;b&gt;'])
        self.assertNotIn('id="alerts"', self.render('alerts=0', '--config', config))

    def testSettings(self):
        self.write('old', json.dumps({'ansible_facts': {
            'ansible_date_time': {'iso8601': '2020-01-01T00:00:00Z'}, 'ansible_memtotal_mb': 512,
            'ansible_local': {'db': {'password': 'hunter2', 'result': 'failed'}}}}))
        config = os.path.join(self.cwd, 'cmdb.yml')
        with open(config, 'w') as f:
            f.write("""
alerts:
  old_days: 7
  full_percent: 90
  facts:
    - {fact: ansible_memtotal_mb, min: 1024, optional: true}
  local_facts:
    - {fact: db.result, equals: ok, hosts: old}
    - {fact: db.password, equals: x, hosts: old}
""")
        html = self.render(None, '--config', config, '--mask')
        # A host with several problems counts once
        self.assertIn('<span class="badge">1</span>', html)
        alerts = html.split('<div id="alerts">')[1].split('</table>')[0]
        self.assertEqual(re.findall('class="problem">([^<]*)', alerts), ['Old facts', 'Unexpected value'])
        self.assertIn('ansible_memtotal_mb: is 512 (expected at least 1024)\ndb.result: is failed (expected ok)\n'
                      'db.password: has an unexpected value', alerts)
        self.assertNotIn('hunter2', html)


if __name__ == '__main__':
    unittest.main()
