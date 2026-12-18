"""
Validation of facts.

Facts come from the hosts, so they can contain anything. A single host with
malformed facts shouldn't prevent the other hosts from being rendered.
"""
import json
import logging
import math

log = logging.getLogger(__name__)

# Facts nested deeper than this can't be rendered
MAX_DEPTH = 50


class Invalid(Exception):
    """
    Raised for values that can't be used.
    """


def text(value, path):
    if isinstance(value, str):
        return value
    if isinstance(value, (bool, int, float)):
        return str(value)
    raise Invalid("text")


def number(value, path):
    if isinstance(value, str):
        for convert in (int, float):
            try:
                value = convert(value)
                break
            except ValueError:
                pass
    try:
        if isinstance(value, (int, float)) and math.isfinite(float(value)):
            return value
    except OverflowError:
        pass
    raise Invalid("a number")


def simple(value, path):
    """
    For facts that are only displayed. E.g. OpenBSD reports "NA" cores.
    """
    if not isinstance(value, (str, int, float)):
        raise Invalid("a number or text")
    return value


def mapping(value, path):
    if not isinstance(value, dict):
        raise Invalid("a dictionary")
    return value


def one_of(expected, *types):
    def check(value, path):
        if not isinstance(value, types):
            raise Invalid(expected)
        return value
    return check


def list_of(check):
    """
    A list. Invalid items are left out.
    """
    def check_list(value, path):
        if not isinstance(value, list):
            raise Invalid("a list")
        items = ((check, item, "{}[{}]".format(path, i)) for i, item in enumerate(value))
        return [result for ok, result in (_check(*item) for item in items) if ok]
    return check_list


def dict_of(**checks):
    """
    A dictionary. Invalid values of the given keys are left out.
    """
    def check_dict(value, path):
        result = dict(mapping(value, path))
        for key, check in checks.items():
            if key in result:
                ok, checked = _check(check, result[key], "{}.{}".format(path, key))
                if ok:
                    result[key] = checked
                else:
                    del result[key]
        return result
    return check_dict


def interfaces(value, path):
    """
    Either a list of names (most systems) or of dictionaries (Windows).
    """
    value = list_of(one_of("a name or a dictionary", str, dict))(value, path)
    if value and isinstance(value[0], str):
        return list_of(text)([i for i in value if isinstance(i, str)], path)
    return [dict_of(interface_name=text)(i, path) for i in value if isinstance(i, dict)]


def _check(check, value, path):
    """
    Returns a tuple (is_valid, checked_value).
    """
    try:
        return True, check(value, path)
    except Invalid as err:
        if value is not None:  # null just means that the fact is unknown
            log.warning("Ignoring invalid fact {}: expected {}, got {}".format(
                path, err, type(value).__name__))
        return False, None


# All facts that the templates expect to be of a certain type
_ansible_facts = dict_of(
    ansible_all_ipv4_addresses=list_of(text),
    ansible_all_ipv6_addresses=list_of(text),
    ansible_architecture=text,
    ansible_date_time=dict_of(iso8601=text),
    ansible_default_ipv4=dict_of(address=text, macaddress=text),
    ansible_devices=one_of("a list or a dictionary", list, dict),
    ansible_distribution=text,
    ansible_distribution_release=text,
    ansible_distribution_version=text,
    ansible_env=dict_of(LC_ALL=text),
    ansible_interfaces=interfaces,
    ansible_ip_addresses=list_of(text),
    ansible_local=mapping,
    ansible_memfree_mb=number,
    ansible_memory_mb=dict_of(
        nocache=dict_of(used=number),
        real=dict_of(total=number, used=number),
        swap=dict_of(total=number, used=number),
    ),
    ansible_memtotal_mb=number,
    ansible_mounts=list_of(dict_of(mount=text, size_available=number, size_total=number)),
    ansible_os_family=text,
    ansible_processor=list_of(text),
    ansible_processor_cores=simple,
    ansible_processor_count=simple,
    ansible_processor_vcpus=simple,
    ansible_selinux=one_of("a boolean or a dictionary", bool, dict),
    ansible_userspace_architecture=text,
    ansible_virtualization_role=text,
    ansible_virtualization_type=text,
)


def clean_hosts(hosts):
    """
    Return a copy of `hosts` without the facts that have an unexpected type.
    """
    return {
        hostname: dict_of(ansible_facts=_ansible_facts)(host, hostname)
        for hostname, host in hosts.items()
    }


def _depth_exceeds(value, limit):
    level = [value]
    for _ in range(limit):
        level = [
            child for item in level if isinstance(item, (dict, list))
            for child in (item.values() if isinstance(item, dict) else item)
        ]
        if not level:
            return False
    return True


def parse(contents, hostname, fact_cache=False):
    """
    Parse the contents of a fact file. Raises a ValueError if it's unusable.

    If `fact_cache` is True, the file was written by fact_caching=jsonfile,
    which omits the "ansible_facts" parent key added by the setup module.
    """
    try:
        facts = json.loads(contents)
    except RecursionError:
        raise ValueError("nested too deeply") from None
    if not isinstance(facts, dict):
        raise ValueError("expected a dictionary, got {}".format(type(facts).__name__))
    if _depth_exceeds(facts, MAX_DEPTH):
        raise ValueError("nested too deeply")
    if '\\ud' in contents.lower():
        # Replace surrogates that aren't part of a pair. They can't be encoded.
        facts = json.loads(json.dumps(facts, ensure_ascii=False).encode('utf-8', 'replace'))
    if fact_cache:
        facts = {'ansible_facts': facts}

    return dict_of(
        ansible_facts=mapping,
        custom_facts=mapping,
        groups=list_of(text),
        hostvars=mapping,
    )(facts, hostname)


def iface_info(host, name):
    """
    Return the details of the network interface called `name`.
    """
    info = host.get('ansible_facts', {}).get('ansible_' + name)
    return info if isinstance(info, dict) else {}


def iface_networks(iface):
    """
    Return the IPv4 networks from the details of a network interface.
    """
    secondaries = iface.get('ipv4_secondaries')
    networks = [iface.get('ipv4')] + (secondaries if isinstance(secondaries, list) else [])
    return [net for net in networks if isinstance(net, dict) and 'address' in net]


# File systems that don't say anything about disk usage: they're in memory,
# virtual, or images that are always 100% full.
PSEUDO_FS = frozenset((
    'autofs', 'bpf', 'cgroup', 'cgroup2', 'configfs', 'ctfs', 'debugfs', 'devfs', 'devpts', 'devtmpfs',
    'efivarfs', 'fd', 'fdescfs', 'fuse.lxcfs', 'fuse.snapfuse', 'fusectl', 'hugetlbfs', 'iso9660',
    'mntfs', 'mqueue', 'nsfs', 'objfs', 'overlay', 'proc', 'procfs', 'pstore', 'ramfs', 'rpc_pipefs',
    'securityfs', 'sharefs', 'squashfs', 'sysfs', 'tmpfs', 'tracefs',
))


def is_pseudo_mount(mount):
    """
    Return whether `mount` (an item of `ansible_mounts`) is of a pseudo file
    system. The root file system never is, since it's an overlay in containers.
    """
    return mount.get('mount') != '/' and str(mount.get('fstype')) in PSEUDO_FS
