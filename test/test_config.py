"""
The configuration file can hold everything that can be specified on the command
line.
"""
import doctest
import os
import re
import subprocess
import sys
import tempfile
import unittest

import ansiblecmdb.config
from ansiblecmdb.config import _KEYS, InvalidConfig, load, parse

EXAMPLE_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'example')


def run(*args, cwd=None):
    return subprocess.run([sys.executable, '-m', 'ansiblecmdb.cli', *args], cwd=cwd,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class ParseTestCase(unittest.TestCase):
    def testDocs(self):
        self.assertEqual(doctest.testmod(ansiblecmdb.config).failed, 0)

    def testEmpty(self):
        config = parse('# Nothing')
        self.assertEqual((config.options, config.facts, config.params, config.rules), ({}, [], {}, []))

    def testPaths(self):
        config = parse('{facts: [a, /b], inventory: [h, ../i], cust_cols: c.conf, template: t/x.tpl}', '/dir')
        self.assertEqual(config.facts, ['/dir/a', '/b'])
        self.assertEqual(config.options, {'inventory': '/dir/h,/dir/../i', 'cust_cols': '/dir/c.conf',
                                          'template': '/dir/t/x.tpl'})
        self.assertEqual(parse('template: html_fancy', '/dir').options['template'], 'html_fancy')

    def testParams(self):
        config = parse('{lazy: true, host_details: 0, alerts: true, summary: {old_days: 30}, params: {a: x, b: 2, c: false}}')
        self.assertEqual(config.params, {'lazy': '1', 'host_details': '0', 'alerts': '1', 'summary': '1',
                                         'summary_old_days': '30', 'a': 'x', 'b': '2', 'c': '0'})
        config = parse('alerts: {old_days: 3, full_percent: 80, facts: [a], local_facts: [b]}')
        self.assertEqual(config.params, {'alerts': '1', 'alerts_old_days': '3', 'alerts_full_percent': '80'})
        self.assertEqual([rule['path'] for rule in config.rules], [['a'], ['ansible_local', 'b']])
        self.assertEqual(parse('{alerts: false, summary: false}').params, {'alerts': '0', 'summary': '0'})

    def testInvalid(self):
        for contents in ('[', 'text', '[lazy]', 'lasy: true', 'lazy: maybe', 'lazy: "1"', 'lazy:', 'facts: []', 'facts: 1',
                         'columns: "name,os"', 'inventory: [1]', 'limit: []', 'mask: secret',
                         'summary: {days: 7}', 'summary: {old_days: 0}', 'summary: {old_days: true}', 'summary: 7',
                         'alerts: {fact: [a]}', 'alerts: {facts: a}', 'alerts: {old_days: 0}', 'alerts: {full_percent: x}', 'alerts: {local_facts: a}', 'alerts: [a]', 'alerts: {local_facts: [{fact: 1}]}',
                         'params: [a]', 'params: {a: [1]}', 'params: {lazy: true}'):
            with self.assertRaises(InvalidConfig, msg=contents):
                parse(contents)

    def testExample(self):
        path = os.path.join(EXAMPLE_DIR, 'ansible-cmdb.yml')
        config = load(path)
        self.assertEqual(config.facts, [os.path.join(EXAMPLE_DIR, 'out')])
        with open(path, encoding='utf-8') as f:
            contents = f.read()
        # It mentions every setting, and what's commented out is valid as well
        self.assertEqual(set(re.findall(r'^#?(\w+):', contents, re.MULTILINE)), set(_KEYS))
        parse(re.sub(r'^#(?=\w+:|  \w)', '', contents, flags=re.MULTILINE))


class CliTestCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = tmp.name
        self.config = os.path.join(tmp.name, 'cmdb.yml')

    def run_config(self, contents, *args):
        with open(self.config, 'w', encoding='utf-8') as f:
            f.write('facts: {0}/out\ninventory: {0}/hosts\n'.format(os.path.abspath(EXAMPLE_DIR)) + contents)
        result = run('--config', self.config, *args, cwd=self.cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode('utf-8')

    def testSameAsOptions(self):
        def normalize(html):
            return re.sub('Generated on.*', '', html)
        out, hosts = (os.path.join(os.path.abspath(EXAMPLE_DIR), name) for name in ('out', 'hosts'))
        cust_cols = os.path.join(os.path.abspath(EXAMPLE_DIR), 'cust_cols.conf')
        for contents, args in (
            ('', ()),
            ('summary: true\nalerts: true\ncompact: true\nskip_empty: true', ('-p', 'summary=1,alerts=1,compact=1,skip_empty=1')),
            ('columns: [name, os, ram]\nexclude_cols: os\nlimit: db', ('-c', 'name,os,ram', '--exclude-cols', 'os', '-l', 'db')),
            ('cust_cols: {}\nmask: true\nmask_names: [dtap]'.format(cust_cols), ('-C', cust_cols, '--mask-names', 'dtap')),
            ('template: csv', ('-t', 'csv')),
        ):
            expected = run('-i', hosts, *args, out).stdout.decode('utf-8')
            self.assertEqual(normalize(self.run_config(contents)), normalize(expected), contents)

    def testPrecedence(self):
        config = 'template: html_fancy\nsummary: true\nalerts: true\ncolumns: [name]\n'
        html = self.run_config(config, '-p', 'alerts=0', '-c', 'os')
        self.assertIn('id="summary"', html)
        self.assertNotIn('id="alerts"', html)
        self.assertIn('data-column-id="os"', html)
        self.assertNotIn('data-column-id="name"', html)
        self.assertNotIn('<html>', self.run_config(config, '-t', 'csv'))
        # Directories with facts replace those from the configuration
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, 'other.host'), 'w') as f:
                f.write('{"ansible_facts": {}}')
            csv = self.run_config('template: csv', tmp)
        self.assertIn('other.host', csv)
        self.assertNotIn('openvz.debian.local', csv)

    def testInlineColumns(self):
        html = self.run_config('cust_cols:\n  - {title: My arch, id: arch2, sType: string, visible: true, '
                               'jsonxs: ansible_facts.ansible_architecture}')
        self.assertIn('>My arch</th>', html)

    def testSummarySettings(self):
        html = self.run_config('summary: {old_days: 99999, full_percent: 5, max_items: 2}')
        self.assertIn('Facts older than 99999 days</span><span class="value">0', html)
        self.assertIn('File system 5% full or more', html)
        self.assertEqual(html.split('<h2>Fullest file systems')[1].split('</table>')[0].count('<tr><td>'), 2)

    def testErrors(self):
        with open(self.config, 'w') as f:
            f.write('lasy: true')
        for path, message in ((self.config, b"unknown key 'lasy'"), (self.config + 'x', b'No such file')):
            result = run('--config', path)
            self.assertEqual((result.returncode, result.stdout), (1, b''))
            self.assertIn(message, result.stderr)
        with open(self.config, 'w') as f:
            f.write('lazy: true')
        self.assertIn(b'<dir> argument is mandatory', run('--config', self.config).stderr)


if __name__ == '__main__':
    unittest.main()
