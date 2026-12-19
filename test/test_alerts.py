"""
The alerts option of html_fancy adds a tab with the hosts whose facts couldn't
be gathered, or that lack the local facts required by --alert-rules.
"""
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
from ansiblecmdb.alert_rules import InvalidRules, check_hosts, parse_rules
from ansiblecmdb.alerts import MAX_MESSAGE, find_alerts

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

    def testSkipEmpty(self):
        alerts = find_alerts({'a': {}, 'b': dict(GOOD, failed=True)}, skip_empty=True)
        self.assertEqual([a['listed'] for a in alerts], [False, True])


class AlertRulesTestCase(unittest.TestCase):
    def check(self, rules, local, name='web1', groups=('web', 'prod')):
        hosts = {name: {'groups': set(groups), 'ansible_facts': {'x': 1, 'ansible_local': local}}}
        return check_hosts(hosts, parse_rules(json.dumps({'local_facts': rules})))[0].get(name, [])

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

    def testHostsWithoutFacts(self):
        self.assertEqual(check_hosts({'dead': {'unreachable': True}}, parse_rules('local_facts: [a]')), ({}, []))
        alerts = find_alerts({'a': dict(GOOD, failed=True)}, rule_problems={'a': ['x: is missing']})
        self.assertEqual([a['problem'] for a in alerts], ['Gathering failed'])

    def testInvalid(self):
        for rules in ('', '[a]', 'local_fact: [a]', 'local_facts: a', 'local_facts: [1]', 'local_facts: [a..b]',
                      'local_facts: [{group: x, fact: a}]', 'local_facts: [{groups: x}]',
                      'local_facts: [{fact: a, groups: []}]', 'local_facts: [{fact: a, hosts: [1]}]',
                      'local_facts: [{fact: a, allow_empty: "no"}]', 'local_facts: [{fact: a, message: 1}]',
                      'local_facts: [', '{a: 1, local_facts: [a]}'):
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
            alerts = html.split('<div id="alerts">')[1].split('</div>')[0]
            self.assertEqual(re.findall('class="problem">([^<]*)', alerts), ['Unreachable', 'Unreadable facts'])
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
        rules = os.path.join(self.cwd, 'alerts.yml')
        self.write('web', json.dumps({'ansible_facts': {'ansible_local': {'secret': {'a': 1}, 'b': 'error loading fact <b>'}}}))
        with open(rules, 'w') as f:
            f.write('local_facts: [secret.a, secret.c, {fact: b, hosts: web}]')
        # Masking must not hide that a fact is missing
        for args in ((), ('--mask',), ('-t', 'html_fancy_split')):
            html = self.render(None, '--alert-rules', rules, *args)
            if args[:1] == ('-t',):
                with open(os.path.join(self.cwd, 'cmdb', 'index.html'), encoding='utf-8') as f:
                    html = f.read()
            self.assertIn('<span class="badge">2</span>', html)
            alerts = html.split('<div id="alerts">')[1].split('</div>')[0]
            self.assertEqual(re.findall('class="msg">([^<]*)', alerts), [
                'secret.a: is missing\nsecret.c: is missing', 'secret.c: is missing\nb: error loading fact &lt;b&gt;'])
        self.assertNotIn('id="alerts"', self.render('alerts=0', '--alert-rules', rules))

    def testInvalidRules(self):
        for path in (os.path.join(self.out, 'good'), os.path.join(self.cwd, 'missing')):
            result = subprocess.run([sys.executable, '-m', 'ansiblecmdb.cli', '--alert-rules', path, self.out],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual((result.returncode, result.stdout), (1, b''))
            self.assertIn(b'Invalid alert rules file', result.stderr)


if __name__ == '__main__':
    unittest.main()
