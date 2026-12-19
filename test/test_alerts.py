"""
The alerts option of html_fancy adds a tab with the hosts whose facts couldn't
be gathered.
"""
import doctest
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

import ansiblecmdb.alerts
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


if __name__ == '__main__':
    unittest.main()
