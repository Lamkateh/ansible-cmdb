## Solaris machines have no disk information

Ansible currently does not include disk size information for Solaris hosts. As
such, we can't include it in the output of Ansible-cmdb. See issue #24 for more
information.

## Does the output HTML work on other computers, or without internet access?

Yes. The generated pages never load anything from the network:

* `html_fancy` is a single file with everything embedded. You can copy it
  anywhere.
* `html_fancy_split` loads its files from `cmdb/static/`. Copy the entire
  `cmdb/` directory, not just the HTML files.
