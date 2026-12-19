"""
Statistics about all hosts together, for the summary view of html_fancy.
"""
import datetime
import math

from ansiblecmdb.facts import is_pseudo_mount

# Defaults of the settings in the configuration file.
# Facts older than this many days are reported as old
OLD_DAYS = 7
# File systems that are at least this full (in percent) are reported
FULL_PERCENT = 90
# Number of bars in a chart, and of rows in a table
MAX_ITEMS = 10

# These are reported by every host that mounts them, and by their server
NETWORK_FS = frozenset((
    '9p', 'afs', 'ceph', 'cifs', 'fuse.ceph', 'fuse.glusterfs', 'fuse.sshfs', 'glusterfs', 'lustre',
    'nfs', 'nfs3', 'nfs4', 'smb3', 'smbfs',
))

RAM_SIZES = (
    (4, 'Up to 4 GiB'), (8, '4 to 8 GiB'), (16, '8 to 16 GiB'), (32, '16 to 32 GiB'),
    (64, '32 to 64 GiB'), (128, '64 to 128 GiB'), (math.inf, 'Over 128 GiB'),
)


def _number(value):
    """
    Return `value` as a positive number, or 0 if it isn't one.
    """
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    return value if math.isfinite(value) and value > 0 else 0


def _join(facts, *names):
    return ' '.join(str(facts[name]) for name in names if facts.get(name) not in (None, '', 'NA'))


def _os(facts):
    # The release is what identifies an OpenBSD version, like in the "OS" column
    version = 'release' if facts.get('ansible_distribution') == 'OpenBSD' else 'version'
    return _join(facts, 'ansible_distribution', 'ansible_distribution_' + version)


def _virtualization(facts):
    kind, role = (str(facts.get('ansible_virtualization_' + name) or '') for name in ('type', 'role'))
    if role in ('guest', 'host'):
        return '{} {}'.format(kind, role).strip()
    return kind


def _vcpus(facts):
    if facts.get('ansible_distribution') == 'OpenBSD':
        return 0
    return int(_number(facts.get('ansible_processor_vcpus', facts.get('ansible_processor_cores'))))


def _ram_size(ram_mb):
    # Hosts report a bit less than they have: 16 GiB shows up as e.g. 15.6
    return next(label for limit, label in RAM_SIZES if ram_mb / 1024 <= limit)


def _age_days(facts, now):
    """
    Return how many days ago the facts were gathered, or None if unknown.
    """
    value = (facts.get('ansible_date_time') or {}).get('iso8601', '')
    try:
        gathered = datetime.datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        if gathered.tzinfo is None:
            gathered = gathered.replace(tzinfo=datetime.timezone.utc)
        return (now - gathered).total_seconds() / 86400
    except (ValueError, OverflowError):
        return None


def _file_systems(facts):
    """
    Return the local file systems as (mount point, used, total), in bytes. Each
    device is returned once, even if it's mounted in several places.
    """
    result, devices = [], set()
    for mount in facts.get('ansible_mounts') or []:
        total = _number(mount.get('size_total'))
        if not total or 'size_available' not in mount:
            continue
        if is_pseudo_mount(mount) or str(mount.get('fstype')) in NETWORK_FS:
            continue
        device = str(mount.get('device') or mount.get('mount'))
        if device in devices:
            continue
        devices.add(device)
        available = min(_number(mount['size_available']), total)
        result.append((str(mount.get('mount', '')), total - available, total))
    return result


class _Counter:
    """
    Keeps track of which hosts have which value. Hosts are identified by their
    position in the overview.
    """
    def __init__(self):
        self.values = {}

    def add(self, value, index):
        self.values.setdefault(value, []).append(index)

    def chart(self, title, max_items, other=True, order=None):
        """
        Return the most common values. With `other`, the remaining ones are
        combined. With `order`, all values are returned in that order.
        """
        if order is not None:
            items = [(value, self.values[value]) for value in order if value in self.values]
            rest = []
        else:
            items = sorted(self.values.items(), key=lambda item: (-len(item[1]), item[0]))
            # Don't combine a single value: it takes as much space by itself
            limit = max_items if len(items) > max_items + 1 else len(items)
            items, rest = items[:limit], items[limit:]
        bars = [{'label': value, 'hosts': hosts} for value, hosts in items]
        if rest and other:
            bars.append({
                'label': 'Other ({})'.format(len(rest)),
                'hosts': sorted(i for _, hosts in rest for i in hosts),
            })
        return {'title': title, 'bars': bars, 'omitted': 0 if other else len(rest),
                'max': max((len(bar['hosts']) for bar in bars), default=0)}


def summarize(hosts, skip_empty=False, now=None, old_days=OLD_DAYS, full_percent=FULL_PERCENT, max_items=MAX_ITEMS):
    """
    Return statistics about `hosts`, a dictionary of hosts by name.

    Lists of hosts contain the positions of the hosts in the overview table,
    which is sorted by name and leaves out hosts without facts if `skip_empty`
    is True. See the constants of the same name for the other arguments.
    """
    now = now or datetime.datetime.now(datetime.timezone.utc)
    names = [name for name, host in sorted(hosts.items()) if not skip_empty or 'ansible_facts' in host]

    systems, dtap, groups, virtualization, ram_sizes, products = (_Counter() for _ in range(6))
    vcpus = ram_mb = disk_used = disk_total = 0
    full, no_facts, old = [], [], []
    disk_rows, memory_rows, old_rows, no_facts_rows = [], [], [], []

    for index, name in enumerate(names):
        host = hosts[name]
        hostvars = host.get('hostvars') or {}
        dtap.add(str(hostvars.get('dtap') or 'Not set'), index)
        for group in set(host.get('groups') or []) - {'all', 'ungrouped'}:
            groups.add(str(group), index)

        if 'ansible_facts' not in host:
            no_facts.append(index)
            no_facts_rows.append({'host': name, 'msg': str(host.get('msg') or '')})
            continue
        facts = host['ansible_facts']

        systems.add(_os(facts) or 'Unknown', index)
        virtualization.add(_virtualization(facts) or 'Unknown', index)
        products.add(_join(facts, 'ansible_system_vendor', 'ansible_product_name') or 'Unknown', index)
        vcpus += _vcpus(facts)
        host_ram = _number(facts.get('ansible_memtotal_mb'))
        ram_mb += host_ram
        ram_sizes.add(_ram_size(host_ram) if host_ram else 'Unknown', index)

        memory = facts.get('ansible_memory_mb') or {}
        total = _number((memory.get('real') or {}).get('total'))
        if total and 'used' in (memory.get('nocache') or {}):
            memory_rows.append({'host': name, 'total': total,
                                'percent': min(_number(memory['nocache']['used']) / total * 100, 100)})

        is_full = False
        for mount, used, total in _file_systems(facts):
            disk_used += used
            disk_total += total
            percent = used / total * 100
            is_full = is_full or percent >= full_percent
            disk_rows.append({'host': name, 'mount': mount, 'total': total, 'percent': percent})
        if is_full:
            full.append(index)

        age = _age_days(facts, now)
        if age is not None and age > old_days:
            old.append(index)
            old_rows.append({'host': name, 'date': facts['ansible_date_time']['iso8601'], 'days': int(age)})

    charts = [
        systems.chart('Operating system', max_items),
        # Pointless if it isn't set for any host
        dtap.chart('DTAP', max_items) if set(dtap.values) != {'Not set'} else None,
        # Hosts can be in several groups, so a total of the rest says nothing
        groups.chart('Largest groups', max_items, other=False),
        virtualization.chart('Virtualization', max_items),
        ram_sizes.chart('RAM per host', max_items, order=[label for _, label in RAM_SIZES] + ['Unknown']),
        products.chart('Hardware', max_items),
    ]
    disk_rows.sort(key=lambda row: -row['percent'])
    memory_rows.sort(key=lambda row: -row['percent'])
    old_rows.sort(key=lambda row: -row['days'])
    return {
        'hosts': len(names),
        'vcpus': vcpus,
        'ram': ram_mb * 1024 ** 2,
        'disk_used': disk_used,
        'disk_total': disk_total,
        'full': full,
        'old': old,
        'no_facts': no_facts,
        'charts': [chart for chart in charts if chart and chart['bars']],
        'disk_rows': disk_rows[:max_items],
        'memory_rows': memory_rows[:max_items],
        'old_rows': old_rows[:max_items],
        'no_facts_rows': no_facts_rows[:max_items],
    }


def format_bytes(value):
    """
    >>> format_bytes(1536 * 1024 ** 3)
    '1.5 TiB'
    >>> format_bytes(0)
    '0 GiB'
    """
    value /= 1024 ** 3
    unit = 'GiB'
    for larger in ('TiB', 'PiB', 'EiB'):
        if value < 1024:
            break
        value /= 1024
        unit = larger
    return '{} {}'.format('{:,.0f}'.format(value) if value >= 100 else '{:.1f}'.format(value).replace('.0', ''), unit)
