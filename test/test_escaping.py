"""
Facts come from the hosts, so they must never end up as HTML in the output.
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser

EXAMPLE_OUT = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'example', 'out')
PAYLOAD = '"\'><xss-test></script>&amp;'


def poison(value):
    """
    Add the payload to all strings and dict keys in `value`.
    """
    if isinstance(value, dict):
        result = {k: poison(v) for k, v in value.items()}
        result['key' + PAYLOAD] = PAYLOAD
        return result
    elif isinstance(value, list):
        return [poison(v) for v in value]
    elif isinstance(value, str):
        return value + PAYLOAD
    return value


class PageParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.text = ''
        self.hrefs = []
        self._tag = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self._tag = tag
        self.tags.append(tag)
        self.hrefs.extend(v for k, v in attrs if k == 'href')

    def handle_endtag(self, tag):
        self._tag = None

    def handle_data(self, data):
        if self._tag not in ('script', 'style'):
            self.text += data


class EscapingTestCase(unittest.TestCase):
    def setUp(self):
        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)
        self.dir = tmp_dir.name
        self.facts_dir = os.path.join(self.dir, 'facts')
        os.mkdir(self.facts_dir)

    def add_host(self, name, facts):
        with open(os.path.join(self.facts_dir, name), 'w') as f:
            json.dump(facts, f)

    def run_cli(self, *args):
        result = subprocess.run(
            [sys.executable, '-m', 'ansiblecmdb.cli', '-q'] + list(args) + [self.facts_dir],
            cwd=self.dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        return result.stdout.decode('utf-8')

    def add_poisoned_hosts(self):
        for name in ('debian.dev.local', 'custfact.test.local', 'win.dev.local',
                     'openbsd.dev.local', 'facter.test.local'):
            with open(os.path.join(EXAMPLE_OUT, name), encoding='utf-8') as f:
                facts = json.load(f)
            poisoned = poison(facts)
            # These decide which parts of the templates are rendered
            for key in ('ansible_os_family', 'ansible_distribution'):
                if key in facts['ansible_facts']:
                    poisoned['ansible_facts'][key] = facts['ansible_facts'][key]
            poisoned['hostvars'] = {k: PAYLOAD for k in ('dtap', 'cust', 'comment', 'ext_id', PAYLOAD)}
            poisoned['groups'] = [PAYLOAD]
            poisoned['custom_facts'] = {PAYLOAD: [PAYLOAD, {PAYLOAD: PAYLOAD}]}
            self.add_host(name, poisoned)
        self.add_host('dead.dev.local', {'failed': True, 'msg': PAYLOAD})

    def assertEscaped(self, html):
        page = PageParser(html)
        self.assertNotIn('xss-test', page.tags)
        self.assertIn(PAYLOAD, page.text)
        # Nothing is escaped twice
        self.assertNotIn('&lt;', page.text.replace(PAYLOAD, ''))

    def testHtmlFancy(self):
        self.add_poisoned_hosts()
        self.assertEscaped(self.run_cli())

    def testHtmlFancyLazy(self):
        """
        With the lazy and compress options, the stored host details are just
        as escaped once the page turns them into HTML.
        """
        from test_large_inventories import LAZY_RE, unlazy
        self.add_poisoned_hosts()
        for params in ('compact=1', 'lazy=1', 'compress=1'):
            with self.subTest(params=params):
                html = self.run_cli('-p', params)
                if params != 'compact=1':
                    self.assertEqual(len(LAZY_RE.findall(html)), 6)
                self.assertEscaped(unlazy(html))

    def testHtmlFancySplit(self):
        self.add_poisoned_hosts()
        self.run_cli('-t', 'html_fancy_split')
        pages = [f for f in os.listdir(os.path.join(self.dir, 'cmdb')) if f.endswith('.html')]
        self.assertEqual(len(pages), 7)
        for name in pages:
            with self.subTest(page=name):
                with open(os.path.join(self.dir, 'cmdb', name), encoding='utf-8') as f:
                    self.assertEscaped(f.read())

    def testCustomColumns(self):
        """
        Custom columns are escaped, but can contain HTML of their own.
        """
        self.add_host('a', {'ansible_facts': {'evil': PAYLOAD}})
        cols = [
            {'title': 'A', 'id': 'a', 'sType': 'string', 'visible': True, 'jsonxs': 'ansible_facts.evil'},
            {'title': 'B', 'id': 'b', 'sType': 'string', 'visible': True,
             'tpl': "<my-tag>${host['ansible_facts']['evil']}</my-tag>${'<my-raw>' | n}"},
        ]
        with open(os.path.join(self.dir, 'cols.conf'), 'w') as f:
            f.write(repr(cols))
        html = self.run_cli('-C', 'cols.conf')
        self.assertEscaped(html)
        page = PageParser(html)
        self.assertEqual(page.text.count(PAYLOAD), 2)
        self.assertIn('my-tag', page.tags)
        self.assertIn('my-raw', page.tags)

    def testHostnameInLinks(self):
        """
        A host name can't turn the link to its details into something else.
        """
        self.add_host('javascript:alert(1)', {'ansible_facts': {}})
        self.run_cli('-t', 'html_fancy_split')
        with open(os.path.join(self.dir, 'cmdb', 'index.html'), encoding='utf-8') as f:
            page = PageParser(f.read())
        self.assertIn('javascript%3Aalert%281%29.html', page.hrefs)

    def testSql(self):
        """
        Facts can't break out of their values in the SQL output.
        """
        payloads = {
            'single': "x'); DROP TABLE hosts; --",
            'double': 'x"); DROP TABLE hosts; --',
            'backslash': "x\\'); DROP TABLE hosts; --",
            'trailing': 'x\\',
            'control': "x\n'\x00;\r\n",
            'unicode': "\u00e9\u4e16\U0001f600'\\",
        }
        for name, payload in payloads.items():
            self.add_host(name, {'ansible_facts': {
                'ansible_kernel': payload,
                'ansible_processor_vcpus': '1); DROP TABLE hosts; --',
            }})
        self.add_host('normal', {'ansible_facts': {'ansible_processor_vcpus': 4, 'ansible_memtotal_mb': 1536}})
        sql = self.run_cli('-t', 'sql')
        # MySQL treats backslashes differently, so there shouldn't be any
        self.assertNotIn('\\', sql)

        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript(sql)
        rows = dict(db.execute("SELECT name, kernel FROM hosts WHERE name != 'normal'"))
        self.assertEqual(rows, payloads)
        self.assertEqual(
            db.execute("SELECT vcpus, ram FROM hosts WHERE name = 'normal'").fetchall(), [(4, 1.5)])
        self.assertEqual(
            db.execute("SELECT DISTINCT vcpus FROM hosts WHERE name != 'normal'").fetchall(), [(None,)])

    def testMarkdown(self):
        """
        Facts can't add HTML, links or formatting to the Markdown output.
        """
        self.add_poisoned_hosts()
        payload = '[link](javascript:alert(1)) **bold** `code`\n# heading'
        self.add_host('md.local', {'ansible_facts': {'ansible_kernel': payload, 'ansible_local': {payload: [payload]}}})
        outputs = [self.run_cli('-t', 'markdown')]
        self.run_cli('-t', 'markdown_split')
        cmdb_dir = os.path.join(self.dir, 'cmdb')
        for name in os.listdir(cmdb_dir):
            with open(os.path.join(cmdb_dir, name), encoding='utf-8') as f:
                outputs.append(f.read())
        self.assertEqual(len(outputs), 9)
        for output in outputs:
            self.assertNotIn('<xss-test>', output)
            self.assertNotIn('[link](', output)
            self.assertNotIn('**bold**', output)
            self.assertNotIn('\n# heading', output)
        self.assertIn('\\[link\\](javascript:alert(1)) \\*\\*bold\\*\\* \\`code\\` # heading', outputs[0])
        # Host names are escaped in links to the detail pages
        self.add_host('a)b c', {'ansible_facts': {}})
        self.run_cli('-t', 'markdown_split')
        with open(os.path.join(cmdb_dir, 'overview.md'), encoding='utf-8') as f:
            self.assertIn('* [a)b c](a%29b%20c.md)', f.read())


if __name__ == '__main__':
    unittest.main()
