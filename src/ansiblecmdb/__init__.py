from .core import Ansible
from .parser import DynInvParser, HostsParser

__all__ = ["Ansible", "AnsibleViaAPI", "HostsParser", "DynInvParser"]


def __getattr__(name):
    # Ansible itself is an optional dependency, so only import it when needed.
    if name == "AnsibleViaAPI":
        from .ansible_via_api import AnsibleViaAPI
        return AnsibleViaAPI
    raise AttributeError("module {!r} has no attribute {!r}".format(__name__, name))
