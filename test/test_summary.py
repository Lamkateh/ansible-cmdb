"""
The summary option of html_fancy adds statistics about all hosts.
"""
import datetime
import doctest
import os
import re
import subprocess
import sys
import tempfile
import unittest

import ansiblecmdb.summary
from ansiblecmdb.summary import summarize

EXAMPLE_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', 'example')
NOW = datetime.datetime(2026, 1, 31, tzinfo=datetime.timezone.utc)
GIB = 1024 ** 3


def mount(path, total, available, fstype='ext4', device=None):
    return {'mount': path, 'device': device or '/dev' + path, 'fstype': fstype,
            'size_total': total * GIB, 'size_available': available * GIB}


def host(groups=(), hostvars=None, **facts):
    return {'groups': list(groups), 'hostvars': hostvars or {},
            'ansible_facts': {'ansible_' + name: value for name, value in facts.items()}}


def render(params=None, template='html_fancy', cwd=None):
    cmd = [sys.executable, '-m', 'ansiblecmdb.cli', '-q', '-t', template, '-i', os.path.join(EXAMPLE_DIR, 'hosts')]
    if params:
        cmd += ['-p', params]
    cmd.append(os.path.join(EXAMPLE_DIR, 'out'))
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, cwd=cwd)
    return result.stdout.decode('utf-8')


def bars(info, title):
    chart = next(chart for chart in info['charts'] if chart['title'] == title)
    return [(bar['label'], bar['hosts']) for bar in chart['bars']]


class SummarizeTestCase(unittest.TestCase):
    def testDocs(self):
        self.assertEqual(doctest.testmod(ansiblecmdb.summary).failed, 0)

    def testEmpty(self):
        info = summarize({}, now=NOW)
        self.assertEqual((info['hosts'], info['vcpus'], info['ram'], info['charts']), (0, 0, 0, []))

    def testTotals(self):
        info = summarize({
            'a': host(processor_vcpus=4, memtotal_mb=1024),
            'b': host(processor_cores='2', memtotal_mb=2048),
            'c': host(processor_vcpus='NA'),
            'd': {'msg': 'unreachable'},
        }, now=NOW)
        self.assertEqual((info['hosts'], info['vcpus'], info['ram']), (4, 6, 3 * GIB))
        self.assertEqual(info['no_facts'], [3])
        self.assertEqual(info['no_facts_rows'], [{'host': 'd', 'msg': 'unreachable'}])

    def testDisks(self):
        info = summarize({'a': host(mounts=[
            mount('/', 100, 5),
            mount('/bind', 100, 5, device='/dev/'),      # The same device again
            mount('/snap/x', 1, 0, fstype='squashfs'),
            mount('/nfs', 900, 0, fstype='nfs4'),
            mount('/empty', 0, 0),
            {'mount': '/unknown'},
        ]), 'b': host(mounts=[mount('/', 100, 50)])}, now=NOW)
        self.assertEqual((info['disk_total'], info['disk_used']), (200 * GIB, 145 * GIB))
        self.assertEqual(info['full'], [0])
        self.assertEqual([(r['host'], r['mount'], r['percent']) for r in info['disk_rows']],
                         [('a', '/', 95), ('b', '/', 50)])

    def testOldFacts(self):
        info = summarize({
            'new': host(date_time={'iso8601': '2026-01-30T00:00:00Z'}),
            'old': host(date_time={'iso8601': '2026-01-01T00:00:00Z'}),
            'invalid': host(date_time={'iso8601': 'yesterday'}),
            'missing': host(),
        }, now=NOW)
        self.assertEqual([(r['host'], r['days']) for r in info['old_rows']], [('old', 30)])
        self.assertEqual(info['old'], [3])

    def testCharts(self):
        info = summarize({
            'a': host(groups=['web', 'all'], hostvars={'dtap': 'prod'}, distribution='OpenBSD',
                      distribution_release='7.6', distribution_version='x', memtotal_mb=15900),
            'b': host(groups=['web', 'db'], distribution='Debian', distribution_version='12', memtotal_mb=900),
            'c': host(distribution='Debian', distribution_version='12'),
        }, now=NOW)
        self.assertEqual(bars(info, 'Operating system'), [('Debian 12', [1, 2]), ('OpenBSD 7.6', [0])])
        self.assertEqual(bars(info, 'DTAP'), [('Not set', [1, 2]), ('prod', [0])])
        self.assertEqual(bars(info, 'Largest groups'), [('web', [0, 1]), ('db', [1])])
        self.assertEqual(bars(info, 'RAM per host'),
                         [('Up to 4 GiB', [1]), ('8 to 16 GiB', [0]), ('Unknown', [2])])

    def testUnusedDtap(self):
        info = summarize({'a': host()}, now=NOW)
        self.assertNotIn('DTAP', [chart['title'] for chart in info['charts']])

    def testManyValues(self):
        hosts = {'h{:02}'.format(i): host(groups=['g{:02}'.format(i)], distribution='OS{:02}'.format(i))
                 for i in range(15)}
        info = summarize(hosts, now=NOW)
        systems = bars(info, 'Operating system')
        self.assertEqual(len(systems), 11)
        self.assertEqual(systems[-1], ('Other (5)', [10, 11, 12, 13, 14]))
        groups = next(c for c in info['charts'] if c['title'] == 'Largest groups')
        self.assertEqual((len(groups['bars']), groups['omitted']), (10, 5))

    def testSkipEmpty(self):
        # Positions must match the overview, which leaves out "a"
        info = summarize({'a': {}, 'b': host(distribution='Debian')}, skip_empty=True, now=NOW)
        self.assertEqual((info['hosts'], info['no_facts']), (1, []))
        self.assertEqual(bars(info, 'Operating system'), [('Debian', [0])])


class SummaryPageTestCase(unittest.TestCase):
    def testOffByDefault(self):
        html = render()
        for text in ('id="summary"', 'cmdbShowView', 'view-summary'):
            self.assertNotIn(text, html)

    def testPage(self):
        for params in ('summary=1', 'summary=1,compress=1', 'summary=1,skip_empty=1', 'summary=1,host_details=0'):
            html = render(params)
            self.assertIn('id="summary"', html)
            rows = len(re.findall('<tr>', html.split('<table id="host_overview_tbl"')[1].split('</table>')[0])) - 1
            count = re.search(r'<span>Hosts</span><span class="value">(\d+)', html).group(1)
            self.assertEqual(int(count), rows)
            # Every position is an existing row
            for hosts in re.findall(r'data-hosts="([^"]*)"', html):
                self.assertTrue(all(0 <= int(i) < rows for i in hosts.split(',')))

    def testLinks(self):
        self.assertIn('<a class="host" href="#eek.electricmonk.nl">', render('summary=1'))
        self.assertNotIn('<a class="host"', render('summary=1,host_details=0'))
        with tempfile.TemporaryDirectory() as tmp:
            render('summary=1', template='html_fancy_split', cwd=tmp)
            with open(os.path.join(tmp, 'cmdb', 'index.html'), encoding='utf-8') as f:
                self.assertIn('<td><a href="eek.electricmonk.nl.html">', f.read())

    def testEscaping(self):
        with tempfile.TemporaryDirectory() as tmp:
            evil = '\\"><script>alert(1)</script>'
            with open(os.path.join(tmp, 'evil'), 'w') as f:
                f.write('{"ansible_facts": {"ansible_distribution": "%s", "ansible_system_vendor": "%s", '
                        '"ansible_date_time": {"iso8601": "%s"}, "ansible_mounts": [{"mount": "%s", '
                        '"size_total": 10, "size_available": 1}]}}' % ((evil,) * 4))
            with open(os.path.join(tmp, 'dead'), 'w') as f:
                f.write('{"msg": "%s"}' % evil)
            result = subprocess.run([sys.executable, '-m', 'ansiblecmdb.cli', '-q', '-p', 'summary=1', tmp],
                                    stdout=subprocess.PIPE, check=True)
            html = result.stdout.decode('utf-8')
            self.assertIn('&lt;script&gt;alert(1)', html.split('id="summary"')[1].split('id="col_toggles"')[0])
            self.assertNotIn('<script>alert(1)', html)


if __name__ == '__main__':
    unittest.main()
