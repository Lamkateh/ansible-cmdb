## Getting started

This chapter assumes you've already [installed](installation.md) Ansible-cmdb.

First, generate Ansible output for your hosts:

    mkdir out
    ansible -m setup --tree out/ all

Next, call ansible-cmdb on the resulting `out/` directory to generate the CMDB
overview page:

    ansible-cmdb out/ > overview.html

By default, the `html_fancy` template is used, which generates output
containing an overview of all your hosts, with a section of detailed
information for each host.

You can now open `overview.html` in your browser to view the results.

## Full usage

    Usage: ansible-cmdb [option] <dir> > output.html

    Options:
      --version             show program's version number and exit
      -h, --help            show this help message and exit
      -t TEMPLATE, --template=TEMPLATE
                            Template to use. Default is 'html_fancy'
      -i INVENTORY, --inventory=INVENTORY
                            Inventory to read extra info from
      -f, --fact-cache      <dir> contains fact-cache files
      -p PARAMS, --params=PARAMS
                            Params to send to template
      -d, --debug           Show debug output
      -q, --quiet           Don't report warnings
      -c COLUMNS, --columns=COLUMNS
                            Show only given columns
      -C CUST_COLS, --cust-cols=CUST_COLS
                            Path to a custom columns definition file
      -l LIMIT, --limit=LIMIT
                            Limit hosts to pattern
      --exclude-cols=EXCLUDE_COLUMNS
                            Exclude cols from output
      --mask                Mask the values of variables and facts that look like
                            secrets (passwords, tokens, keys)
      --mask-names=MASK_NAMES
                            Comma-separated parts of additional names to mask.
                            Implies '--mask'
      --config=CONFIG       Path to a configuration file. Other options take
                            precedence over it


## Configuration file

Instead of passing every option on the command line, you can put them in a YAML
file:

    facts: out
    inventory: hosts
    compress: true
    skip_pseudo_mounts: true
    summary: true
    alerts:
      local_facts:
        - backup

Then only pass that file:

    ansible-cmdb --config ansible-cmdb.yml > overview.html

The file is only used if you pass `--config`. Everything in it is optional:

| Setting | Meaning |
|---------|---------|
| `facts` | The directory with facts, or a list of them. The `<dir>` argument of the command line. |
| `inventory`, `columns`, `exclude_cols`, `mask_names` | Like the command line options. Use a list for more than one value. |
| `template`, `limit` | Like the command line options. |
| `fact_cache`, `mask`, `quiet`, `debug`, `use_ansible_api`, `keep_ansible_vars`, `keep_services_var`, `keep_vault_vars` | Like the command line options: `true` or `false`. |
| `cust_cols` | The path of a file with [custom columns](#custom-columns), or a list with the definitions themselves. |
| `collapsed`, `host_details`, `skip_empty`, `compact`, `lazy`, `compress`, `skip_pseudo_mounts` | The parameters of [html_fancy](#available-templates): `true` or `false`. |
| `summary` | `true`, `false` or a dictionary with [settings](#summary). |
| `alerts` | `true`, `false` or a dictionary with [settings](#alerts) and [rules](#alert-rules). |
| `params` | Parameters for [custom templates](#custom-templates), as a dictionary. |

* Options on the command line take precedence over the file. Parameters are
  combined, so `-p summary=0` only turns off the summary. An option such as
  `--mask` can't be turned off on the command line if the file turns it on.
* Relative paths are relative to the configuration file.
* A mistake in the file, such as an unknown setting, stops ansible-cmdb with a
  message.

See
[example/ansible-cmdb.yml](https://github.com/Lamkateh/ansible-cmdb/blob/master/example/ansible-cmdb.yml)
for a file with all settings.

## Inventory scanning

Ansible-cmdb can read your [inventory
file](http://docs.ansible.com/ansible/latest/user_guide/intro_inventory.html)
(`hosts`, by default), [inventory
directory](http://docs.ansible.com/ansible/latest/user_guide/intro_inventory.html#splitting-out-host-and-group-specific-data)
or [dynamic inventory](http://docs.ansible.com/ansible/latest/user_guide/intro_dynamic_inventory.html#intro-dynamic-inventory)
and extract useful information from it such as:

- All the groups a host belongs to.
- Host variables. These are optional key/value pairs for each host which can be
  used in playbooks. They are scanned by ansible-cmdb and get added to a hosts
  discovered facts under the 'hostvars' section.

Reading the inventory is done using the `-i` switch to ansible-cmdb.  It takes
a single parameter: your hosts file, directory containing your hosts files or
path to your dynamic inventory script. You may specify multiple inventory
files by separating them with a comma (do not include spaces!).

For example:

    $ ansible-cmdb -i ./hosts out/ > overview.html

If `host_vars` and `group_vars` directories exist at that location, they will
be included automatically.

## Host and group variables

Ansible-cmdb reads and includes the host and group variables from the
inventory. When you point ansible-cmdb to your host inventory (`hosts` file,
usually) with the `-i` option, ansible-cmdb automatically includes information
from the `host_vars` and `group_vars` directories if found in the same dir.

Whether the variables are included in the output depends on the template used.
In the `html_fancy` templates, variables will become available under the
"Custom variables" heading.

The ''html_fancy'' template supports four special variables:

- `groups`: A list of Ansible groups the host belongs to.
- `dtap`: Whether a host is a development, test, acceptance or production
   system.
- `comment`: A comment for the host.
- `ext_id`: An external unique identifier for the host.

For example, let's say we have the following `hosts` file:

    [cust.megacorp]
    db1.dev.megacorp.com   dtap=dev  comment="Old database server"
    db2.dev.megacorp.com   dtap=dev  comment="New database server"
    test.megacorp.com      dtap=test
    acc.megacorp.com       dtap=acc  comment="24/7 support"
    megacorp.com           dtap=prod comment="Hosting by Foo" ext_id="SRV_10029"
    
    [os.redhat]
    megacorp.com
    acc.megacorp.com
    test.megacorp.com
    db2.dev.megacorp.com
    
    [os.debian]
    db1.dev.megacorp.com

The host `acc.megacorp.com` will have groups 'cust.megacorp' and 'os.redhat',
will have a comment saying it has 24/7 support and will be marked as a `acc`
server. Megacorp.com host will have an external ID of "SRV_10029", which will
be required by for communicating with Foo company about hosting.

These variables are included in the host overview table in the `html_fancy`
templates.

See the official Ansible documentation on [Host
variables](http://docs.ansible.com/intro_inventory.html#host-variables) for
more information on host variables.


## Masking secrets

The output can contain all host and group variables, including passwords that
are stored in them as plain text. Use `--mask` before you share it:

    ansible-cmdb --mask -i hosts out/ > overview.html

This works with every template, including your own. The following values are
replaced with `********`:

* Variables and facts with a name that looks like that of a secret, at any
  level: names that contain `password`, `passwd`, `passphrase`, `secret`,
  `token`, `credential`, `api_key`, `access_key` or `private_key`, names with
  `pass`, `pwd` or `pw` as a separate word (`ansible_ssh_pass`), and names that
  start with `vault_`.
* The `value` of an item with such a name, as in
  `{"name": "DB_PASSWORD", "value": "..."}`.
* Passwords in URLs, such as `postgres://user:password@host/`, and private keys
  in PEM format.

Use `--mask-names` to mask additional names. Each of them matches anywhere in a
name, ignoring case:

    ansible-cmdb --mask-names=license,snmp_community -i hosts out/ > overview.html

**Careful:** masking can't recognize a secret that's stored under an
inconspicuous name, or in the middle of a text such as a command line. Check the
output before you publish it. Warnings and debug output are not masked.

## Specifying templates

ansible-cmdb offers multiple templates. You can choose your template with the
`-t` or `--template` argument:

    ansible-cmdb -t tpl_custom out/ > overview.html

The 'html_fancy' template is the default.  

Templates can be referred to by name or by relative/absolute path to the
`.tpl` file. This lets you implement your own templates. For example:

    $ ansible-cmdb -t /home/fboender/my_template out/ > my_template.html

## Template parameters

Some templates support parameters that influence their output. Parameters are
specified using the `-p` or `--parameter` option to `ansible-cmdb`. Multiple
parameters may be specified by separating them with commas. There must be *no*
spaces in the parameters.

For example, to specify the `html_fancy` template with closed trees and
without unreachable hosts:

    ansible-cmdb -t html_fancy -p collapsed=1,skip_empty=1 out > overview.html


## Available templates

Ansible-cmdb currently provides the following templates out of the box:

* **`html_fancy`**: A dynamic, modern HTML page containing all hosts.
* **`html_fancy_split`**: A dynamic, modern HTML page with each host's details in a separate file.
* **`txt_table`**: A quick text table summary of the available hosts with some minimal information.
* **`json`**: Dumps all hosts including groups, variable, custom info in JSON format.
* **`csv`**: The CSV template outputs a CSV file of your hosts.
* **`markdown`**: The Markdown template generates host information in the Markdown format.
* **`sql`**: The SQL template generates an .sql file that can be loaded into an SQLite or MySQL database.

**html_fancy**:

`html_fancy` is currently the default template.

A fancy HTML page that uses jQuery and DataTables to give you a searchable,
sortable table overview of all hosts with detailed information just a click
away.

The search box finds hosts that contain all of the given words. Put words in
double quotes to search for a phrase, and put a `!` in front of a word or phrase
to leave out the hosts that contain it: `debian !prod`. Accents and case are
ignored.

It takes optional parameters:

* `collapsed=0|1`: Controls whether host information is collapsed by default
  or not. A value of `1` will collapse all host information by default
  (default='0').
* `host_details=0|1`: Render host details or not. (default=`1`)
* `skip_empty=0|1`: Skip hosts for which no facts were gathered (unreachable,
  etc). (default=`0`).
* `compact=0|1`: Render the host details without indentation. The page looks
  the same, but is smaller and generated faster. (default=`0`)
* `lazy=0|1`: Only build the host details when they come close to the visible
  part of the page, or when they are opened. Use this for large inventories.
  Implies `compact`. (default=`0`)
* `compress=0|1`: Like `lazy`, and also store the host details compressed in
  the page. Implies `lazy`. (default=`0`)
* `skip_pseudo_mounts=0|1`: Leave out mounts that say nothing about disk usage
  from the "Disk usage" column, such as snaps (`squashfs`), `overlay` and
  `tmpfs`. The host details still list them. (default=`0`)
* `summary=0|1`: Add a [summary](#summary) with statistics about all hosts.
  (default=`0`)
* `alerts=0|1`: Add a tab with [alerts](#alerts): hosts whose facts could not
  be gathered. (default=`0`)

See [Large inventories](#large-inventories) for when to use `compact`, `lazy`
and `compress`.

The output is a single self-contained file that works without network access.
The `local_js` parameter from older versions is still accepted, but no longer
has any effect.

**html_fancy_split**:

This template is basically the same as the **html_fancy** template, but it
generates a `cmdb/` directory with an `index.html` file and a separate html
file for each host's details. This is useful if you have a large amount of
hosts and the html_fancy template is rendering too slow.

Usage:

    ansible-cmdb -t html_fancy_split -i hosts out/ 

It accepts the same parameters as the `html_fancy` template. Each page holds a
single host, so `lazy` and `compress` have no effect, but `compact` still makes
the pages smaller.

The pages load their Javascript and images from `cmdb/static/`, so always copy
the entire `cmdb/` directory. No network access is required.

**sql**:

The `sql` template generates an .sql file that can be loaded into an SQLite or
MySQL database.

    $ ansible-cmdb -t sql -i hosts out > cmdb.sql
    $ echo "CREATE DATABASE ansiblecmdb" | mysql
    $ mysql ansiblecmdb < cmdb.sql

## Summary

With the `summary` parameter, the page opens with statistics about all hosts
together:

    ansible-cmdb -p summary=1 -i hosts out/ > overview.html

The summary shows:

* The number of hosts, and their total vCPUs, RAM and local disk space.
* Hosts that need attention: those with a file system that's at least 90% full,
  with facts older than 7 days, or without any facts.
* The number of hosts per operating system, `dtap` (if you use it), group, type
  of virtualization, amount of RAM and hardware model.
* The fullest file systems, the highest memory usage and the oldest facts.

Click a bar, or the number of hosts that need attention, to see those hosts.
The "Hosts" tab has the usual overview and details. Links to a host or a search
open that tab directly.

You can change some numbers in the [configuration file](#configuration-file).
These are the defaults:

    summary:
      old_days: 7        # Report facts older than this
      full_percent: 90   # Report file systems that are at least this full
      max_items: 10      # Length of the charts and tables

Pseudo file systems, such as snaps and `tmpfs`, and network file systems don't
count as disk space. Windows hosts don't report disk or memory usage in the
facts that ansible-cmdb uses, so they are missing from those numbers. The age of
facts is determined when the page is generated.

This works with `html_fancy` and `html_fancy_split`, and can be combined with
the parameters for large inventories.

## Alerts

With the `alerts` parameter, the page has an "Alerts" tab with the hosts whose
facts could not be gathered or read:

    ansible-cmdb -p alerts=1 -i hosts out/ > overview.html

With a [configuration file](#configuration-file), it can also report old facts,
full file systems, and hosts that don't meet [requirements](#alert-rules) that
you specify:

    alerts:
      old_days: 7          # Report facts older than this
      full_percent: 90     # Report file systems that are at least this full
      facts:               # Requirements for any fact
        - fact: ansible_selinux.status
          equals: enabled
          groups: redhat
      local_facts:         # Requirements for local facts
        - backup

Each of these settings is off if you don't specify it.

A red badge on the tab shows the number of hosts. It's absent if there are no
problems. The alerts can be filtered by type of problem and by group. These are
the types:

* **Unreachable**: Ansible couldn't connect to the host.
* **Gathering failed**: Ansible could connect, but reported an error. The host may
  still have some facts.
* **Unreadable facts**: The file in the facts directory is not valid, for example
  because it's empty or incomplete. If the host isn't in the inventory either,
  this tab is the only place in the page that mentions it. With `--limit`, such
  hosts are left out.
* **No facts**: There are no facts for the host, for example because it's in the
  inventory but facts were never gathered.
* **Old facts** (`old_days`): The facts were gathered too long ago, counting from
  when the page is generated.
* **Full file system** (`full_percent`): Pseudo and network file systems are left
  out, and Windows doesn't report any, like in the [summary](#summary).
* **Missing facts**, **Missing local facts** and **Unexpected value**: The host
  doesn't meet one of your [rules](#alert-rules).

A host is listed once for each type of problem. Hosts with one of the first four
are only listed with that one.

Use `old_days` if you use `--fact-cache`. Ansible doesn't store errors in a fact
cache, so a host that can't be reached keeps its earlier facts. Their age is the
only sign that something is wrong.

This tab also lists the hosts that `skip_empty` leaves out of the rest of the
page. It works with `html_fancy` and `html_fancy_split`, and can be combined with
`summary`, which remains the first tab.

### Alert rules

The rules below `facts` and `local_facts` describe which facts hosts must have,
and which values are allowed:

    alerts:
      facts:
        # Only Debian hosts need at least version 11
        - fact: ansible_distribution_version
          when: {ansible_distribution: Debian}
          min_version: "11"
          problem: Outdated OS

      local_facts:
        # Every host needs /etc/ansible/facts.d/backup.fact, whatever is in it
        - backup

        # Backups of production databases must be recent
        - fact: backup.status.last_run
          groups: database
          exclude_hosts: ["*.dev.example.com", "*.test.example.com"]
          max_age_days: 7
          problem: Backups
          message: last backup was {value}, see the wiki

        # Use a list if a name contains a dot
        - fact: [my.app, status]
          equals: [ok, disabled]

The only difference between the two is where paths start: below all facts, or
below `ansible_local` for [local
facts](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_vars_facts.html#facts-d-or-local-facts).
Names are those in the files that Ansible writes, such as
`ansible_distribution`, but you can leave out `ansible_`. Numbers select an item
of a list, starting at 0: `ansible_dns.nameservers.0`.

A rule is either just a path, or a dictionary. It always has a **`fact`**: the
path, separated by dots or as a list. Everything else is optional.

These keys select the hosts. A host must match all of them:

| Key              | Meaning                                                          |
|------------------|------------------------------------------------------------------|
| `groups`         | Only check hosts in at least one of these groups.                |
| `exclude_groups` | Don't check hosts in any of these groups.                        |
| `hosts`          | Only check hosts with one of these names.                        |
| `exclude_hosts`  | Don't check hosts with one of these names.                       |
| `when`           | Only check hosts where other facts have these values. A dictionary of paths, starting below all facts, and a value or a list of allowed values. |

Groups and hosts can be one name or a list, and may contain the wildcards `*`,
`?` and `[...]`. Names are case-sensitive. Groups come from the
[inventory](#inventory-scanning), so you need to specify that too.

These keys are the conditions for the value. If there are several, the value must
meet all of them. Without any, the fact only has to exist:

| Key                          | The value must                                       |
|------------------------------|------------------------------------------------------|
| `equals`, `not_equals`       | Be, or not be, this value or one of a list.          |
| `matches`, `not_matches`     | Contain, or not contain, this regular expression. Use `^` and `$` to match all of it. |
| `contains`                   | Contain this item, or all of a list. For lists of values, names in a dictionary, and parts of a text. |
| `min`, `max`                 | Be a number of at least, or at most, this.           |
| `min_version`, `max_version` | Be a version of at least, or at most, this. Put versions between quotes, since YAML reads 9.10 as 9.1. A maximum of `"22"` includes 22.04. |
| `max_age_days`               | Be a date that's at most this many days ago. In ISO 8601 format (`2026-01-31`, `2026-01-31T12:00:00Z`) or a Unix timestamp. Dates without a time zone are in UTC. |

Facts in INI format are always text, so `equals: 5` and `equals: true` also accept
the texts "5" and "true".

These keys change how problems are reported:

| Key           | Meaning                                                             |
|---------------|---------------------------------------------------------------------|
| `optional`    | With `true`, it's not a problem if the fact is missing. (default=`false`) |
| `allow_empty` | With `true`, it's not a problem if the fact is empty or null. `0` and `false` are not empty. (default=`false` if there are conditions, otherwise `true`) |
| `problem`     | The type of problem to show, which is also a filter in the page.    |
| `message`     | The text to show after the path. `{value}` is replaced by the value. |

If a `.fact` file can't be used, for example because the script fails, Ansible
reports an error instead of the facts. That error is shown in the alert.

With `--mask`, rules check the real values, but alerts don't show the values that
are masked. Ansible-cmdb warns about rules that don't apply to any host.

## Large inventories

By default, the `html_fancy` page contains the details of every host as HTML.
With modern facts, that is around 350 KB per host, and the browser has to build
all of it before it shows the page. A few hundred hosts make the page slow to
open, and with a thousand the browser may not manage at all.

These template parameters help, without changing what the page shows:

| Parameter    | What it does                                                    |
|--------------|-----------------------------------------------------------------|
| `compact=1`  | Leaves out the indentation of the host details.                 |
| `lazy=1`     | Builds the host details only when they come into view.          |
| `compress=1` | Like `lazy`, and stores the host details compressed.            |

For example:

    ansible-cmdb -p compress=1 -i hosts out/ > overview.html

Measured with 1000 hosts of about 90 KB of facts each, in Chromium:

| Parameters   | Size   | Generation       | Opening the page   |
|--------------|--------|------------------|--------------------|
| (none)       | 382 MB | 20 s, 2.5 GB RAM | did not open       |
| `compact=1`  | 143 MB | 9 s, 1 GB RAM    | did not open       |
| `lazy=1`     | 151 MB | 10 s, 1 GB RAM   | 15 s               |
| `compress=1` | 26 MB  | 12 s, 0.6 GB RAM | 8 s                |

If your hosts have many snaps or containers, add `skip_pseudo_mounts=1`. The
"Disk usage" column has a bar for each mount, even if the column is hidden. With
the hosts above, which have 39 snaps each, this reduces the size with
`compress=1` from 26 MB to 14 MB, and makes the page open three times faster.

With `lazy` or `compress`:

* The browser's own search (Ctrl+F) only finds text in host details that have
  been shown. The search box of the host overview works as usual.
* `compress` needs a browser that supports `DecompressionStream`: Chrome or
  Edge 80, Firefox 113, Safari 16.4 or newer. Older browsers show an error
  instead of the host details.

The `html_fancy_split` template is another option: it puts each host on a
page of its own.

## Fact caching

Ansible can cache facts from hosts when running playbooks. This is configured
in Ansible like:

    [defaults]
    fact_caching=jsonfile
    fact_caching_connection = /path/to/facts/dir

You can use these cached facts as facts directories with ansible-cmdb by
specifying the `-f` (`--fact-cache`) option:

    $ ansible-cmdb -f /path/to/facts/dir > overview.html

Please note that the `--fact-cache` option will apply to *all* fact directories
you specify. This means you can't mix fact-cache fact directories and normal
`setup` fact directories. Also, if you wish to manually extend facts (see the
`Extending` chapter), you must omit the `ansible_facts` key and put items in
the root of the JSON.

## Limiting hosts

You can use the `-l` parameter to limit the hosts included in the output. This
works basically the same as Ansible's limits. It supports the '`all`'
construct, individual hosts, groups and inversion using `!`. It does **not**
currently support wildcards (e.g. `db*.example.com`) or host expansions (e.g.
`db[0-3].example.com`) In order for host limiting to work, you must point the
`-i` param to your host inventory.

Some examples:

    # Include only hosts in the group 'cust.acme'
    ansible-cmdb -i hosts -l 'cust.acme' out/ > cmdb.html

    # Include all hosts except those in the group 'cust.acme', but include
    # host 'foo.example.com'
    ansible-cmdb -i hosts -l 'all:!cust.acme:foo.example.com' out/ > cmdb.html

## Columns

Some templates, such as txt_table and html_fancy,  support columns. If a
template supports columns, you can use the `--columns` / `-c` command line
option to specify which columns to show. 

The `--columns` takes a comma separated list of columns (no spaces!) which
should be shown.  The columns must be specified by their `id` field. For
information on what `id` fields are supported by a template, take a look in the
template. Usually it's the column title, but in lowercase and with spaces
replaced by underscores.

For example:

    $ ansible-cmdb -t txt_table --columns name,os,ip,mem,cpus facts/
    Name                    OS             IP             Mem  CPUs
    ----------------------  -------------  -------------  ---  -  
    jib.electricmonk.nl     Linuxmint 17   192.168.0.3    16g  1  
    app.uat.local           Debian 6.0.10  192.168.57.1   1g   1  
    eek.electricmonk.nl     Ubuntu 14.04   192.168.0.10   3g   1  
    db01.prod.local         Debian 6.0.10  192.168.58.1   0g   1  
    debian.dev.local        Debian 6.0.10  192.168.56.2   1g   1  
    db02.prod.local         Debian 6.0.10  192.168.58.2   0g   1  
    centos.dev.local        CentOS 6.6     192.168.56.8   1g   1  
    win.dev.local           Windows 2012   10.0.0.3       4g   0  
    host5.example.com       Debian 6.0.10  192.168.57.1   1g   1  
    db03.prod.local         Debian 6.0.10  192.168.58.3   0g   1  
    zoltar.electricmonk.nl  Ubuntu 14.04   194.187.79.11  4g   2 

You can use the `--exclude-cols` option to exclude specific columns. It works
the same as `--columns`. For example:

    ansible-cmdb -t html_fancy_split \
                 --exclude-cols mem_usage,swap_usage,disk_usage,physdisk_size \
                 -i hosts \
                 facts/

If you want to add custom columns, please refer to [Custom
columns](#custom-columns) section.


## Extending facts

You can specify multiple directories that need to be scanned for facts. This
lets you override, extend and fill in missing information on hosts. You can
also use this to create completely new hosts or to add custom facts to your
hosts.

Extended facts are basically the same as normal Ansible fact files. When you
specify multiple fact directories, Ansible-cmdb scans all of the in order and
overlays the facts.

Note that the host *must still* be present in your hosts file, or it will not
generate anything.

If you're using the `--fact-cache` option, you must omit the `ansible_facts`
key and put items in the root of the JSON. This also means that you can only
extend native ansible facts and not information read from the `hosts` file by
ansible-cmdb.


## Override and fill in facts

Sometimes Ansible doesn't properly gather certain facts for hosts. For
instance, OpenBSD facts don't include the `userspace_architecture` fact. You
can add it manually to a host.

Create a directory for your extended facts:

    $ mkdir out_extend

Create a file in it for a host. The file must be named the same as it appears
in your `hosts` file:

    $ vi out_extend/openbsd.dev.local
    {
      "ansible_facts": {
          "ansible_userspace_architecture": "x86_64"
      }
    }

Specify both directories when generating the output:

    ./ansible-cmdb out/ out_extend/ > overview.html

Your OpenBSD host will now include the 'Userspace Architecture' fact.


## Manual hosts

For example, lets say you have 100 linux machines, but only one windows machine.
It's not worth setting up ansible on that one windows machine, but you still
want it to appear in your overview...

Create a directory for you custom facts:

    $ mkdir out_manual

Create a file in it for your windows host:

    $ vi out_manual/win.dev.local
    {
      "groups": [
      ],
      "ansible_facts": {
        "ansible_all_ipv4_addresses": [
          "10.10.0.2",
          "191.37.104.122"
        ], 
        "ansible_default_ipv4": {
          "address": "191.37.104.122"
        }, 
        "ansible_devices": {
        }, 
        "ansible_distribution": "Windows", 
        "ansible_distribution_major_version": "2008", 
        "ansible_distribution_release": "", 
        "ansible_distribution_version": "2008", 
        "ansible_domain": "win.dev.local", 
        "ansible_fips": false, 
        "ansible_form_factor": "VPS", 
        "ansible_fqdn": "win.dev.local", 
        "ansible_hostname": "win", 
        "ansible_machine": "x86_64", 
        "ansible_nodename": "win.dev.local", 
        "ansible_userspace_architecture": "x86_64", 
        "ansible_userspace_bits": "64", 
        "ansible_virtualization_role": "guest", 
        "ansible_virtualization_type": "xen", 
        "module_setup": true
      }, 
      "changed": false
    }

Now you can create the overview including the windows host by specifying two
fact directories:

    ./ansible-cmdb out/ out_manual/ > overview.html


## Custom facts

You can add custom facts (not to be confused with 'custom variables') to you
hosts. These facts will be displayed in the `html_fancy` template by default
under the 'Custom facts' header.

**Note** that these are not the same as Host local facts. Host local facts are
facts that Ansible reads from each of your host's `/etc/ansible/facts.d`
directory. Those are also included in Ansible-cmdb's html_fancy templates, but
under the "Host local facts" heading. The custom facts explained here are
manually defined on the host where you run ansible-cmdb, and have little to do
with Ansible itself.

Let's say you want to add information about installed software to your facts.

Create a directory for you custom facts:

    $ mkdir out_custom

Create a file in it for the host where you want to add the custom facts:

    $ vi custfact.test.local
    {
      "custom_facts": {
        "software": {
          "apache": {
            "version": "2.4",
            "install_src": "backport_deb"
          },
          "mysql-server": {
            "version": "5.5",
            "install_src": "manual_compile"
          },
          "redis": {
            "version": "3.0.7",
            "install_src": "manual_compile"
          }
        }
      }
    }

For this to work the facts **must** be listed under the **custom_facts** key.

Generate the overview:

    ./ansible-cmdb out/ out_custom/ > overview.html

The software items will be listed under the "*Custom facts*" heading.


## Custom columns

You can add custom columns to the host overview with the `-C` (`--cust-cols`)
option. This allows you to specify
[jsonxs](https://github.com/fboender/jsonxs) expressions or [Mako
template](https://www.makotemplates.org/) fragments to extract and
display custom host facts.

Custom columns are currently only supported by the `html_fancy` and
`html_fancy_split` templates.

The `-C` option takes a parameter which is the path to a file containing
your custom column definitions. The file's syntax is Python (even though it
looks like JSON). An example can be found in the
`examples/cust_cols.conf` file in the repo:

    [
        # Show whether AppArmor is enabled
        {
            "title": "AppArmor",
            "id": "apparmor",
            "sType": "string",
            "visible": False,
            "jsonxs": "ansible_facts.ansible_apparmor.status"
        },
        # Show the nameservers configured on the host
        {
            "title": "Nameservers",
            "id": "nameservers",
            "sType": "string",
            "visible": True,
            "tpl": """
              <ul>
                <%
                # Get ansible_facts.ansible_dns.nameservers
                facts = host.get('ansible_facts', {})
                dns = facts.get('ansible_dns', {})
                nameservers = dns.get('nameservers', [])
                %>
                % for nameserver in nameservers:
                  <li>${nameserver}</li>
                % endfor
              </ul>
            """
        },
        # Show the nameservers configured on the host, but use jsonxs.
        {
            "title": "Nameservers2",
            "id": "nameservers2",
            "sType": "string",
            "visible": True,
            "tpl": """
              <ul>
                <%
                # Get ansible_facts.ansible_dns.nameservers using jsonxs
                nameservers = jsonxs(host, 'ansible_facts.ansible_dns.nameservers', default=[])
                %>
                % for nameserver in nameservers:
                  <li>${nameserver}</li>
                % endfor
              </ul>
            """
        }
    ]

This defines two new columns: 'AppArmor' and 'Nameservers'. Each column
consist of the following key/values:

* `title` is what is displayed as the columns user-friendly title. **Required**.
* The `id` key must have a unique value, to differentiate between columns.
  **Required**
* The `sType` value determines how the values will be sorted in the host
  overview. Possible values include `string` and `num`. **Required**
* `visible` determines whether the column will be active (shown) by default.
  **Required**
* The `jsonxs` expression, if specified points to an entry in the facts files
  for each host, and determines what will be shown for the column's value for
  each host.  The easiest way to figure out a jsonxs expression is by opening
  one of the gathered facts files in a json editor. Please see
  [jsonxs](https://github.com/fboender/jsonxs) for info on how to write jsonxs
  expressions. **Optional**
* The `tpl` expression, if specified, is a [Mako](http://www.makotemplates.org/)
  template fragment. A single variable `host` is made available in this
  template. Care must be taken when accessing host information. If one of the
  hosts is missing the information you're trying to access, the template will
  not render and ansible-cmdb will crash (usually with a 'KeyError' message).
  You should always use the `get()` method and specify a default value. E.g.
  `host.get('ansible_facts', {}).get('ansible_dns', {}).get('nameservers',
  [])`. Alternatively (and recommended) is that you use `jsonxs` to access
  your info (and specify `default=...`). See the example above. **Optional**

  The values of `${...}` expressions are HTML-escaped, since facts come from
  the hosts and can't be trusted. HTML in the template itself is left alone. If
  an expression has to output HTML, turn off escaping with `${... | n}`, and
  escape any facts in it yourself with the `h` filter or `markupsafe.escape()`.

Either `jsonxs` or `tpl` is required.

Column sorting is handled by the [DataTables](https://datatables.net/)
Javascript library. Care must be taken for columns with the `num` sorting
type (sType). If any non-number chars (`[0-9]`) appear in the column value,
sorting will break.

If you wish to sort on a different value than what is displayed to the user,
you can use the `string` sType in combination with a hidden field at the start
of the column value. Note that `string` sorting is peculiar in that "100" is
considered smaller than "20", since "1" is smaller than "2". You can correct
this by putting string-sortable values in the hidden field. For example, you
could zero-pad the value on the left side:

    sort_uptime = "{0:012d}".format(uptime)

Or you can map the values to a fixed float range from 0.0 to 1.0. A full
example of a hidden sort helper that shows a human-friendly uptime but also
allows sorting (thank you Kariton; see issue
https://github.com/fboender/ansible-cmdb/issues/235):


    {
        "title": "Uptime",
        "id": "uptime",
        "sType": "string",
        "visible": False,
        "tpl": """
          <%
          def ConvertSectoDay(n):
              weeks = n // (7 * 24 * 3600 )
              n = n % (7 * 24 * 3600)
              days = n // (24 * 3600)
              n = n % (24 * 3600)
              hours = n // 3600
              n %= 3600
              minutes = n // 60
              n %= 60
              seconds = n

              return("%d Weeks, %d Days, %d Hours, %d Minutes, %d Seconds" % (weeks, days, hours, minutes, seconds))

          num_uptime = int(jsonxs(host, 'ansible_facts.ansible_uptime_seconds', default=0))
          sort_uptime = "{0:012d}".format(num_uptime)
          uptime = ConvertSectoDay(int(jsonxs(host, 'ansible_facts.ansible_uptime_seconds', default=0)))
          %>
          ## hidden sort helper
          <span style="display:none">${sort_uptime}</span>
          <span>${uptime}</span>
        """
    },

To use your custom column file:

    ansible-cmdb -C example/cust_cols.conf -i example/hosts example/out/ > cmdb.html

When opening the `cmdb.html` file in your browser, you may have to hit the
'Clear settings' button in the top-right before the new columns show up or
when you get strange behaviour.


## Custom templates

It's possible to create custom templates to build completely different CMDBs
or to enhance the existing ones. Ansible-cmdb uses the [Mako templating
engine](http://www.makotemplates.org/) to render output.

For example, if you want to add a custom column to the `html_fancy` template
(note that it's easier to just use the `--cust-cols` option. For more info see
above):

1. Make a copy of the default `html_fancy` template in a new dir. Here, we'll
   use files from the ansible-cmdb git repository.

        $ mkdir ~/mytemplate
        $ cp ~/ansible-cmdb/src/ansiblecmdb/data/tpl/html_fancy.tpl ~/mytemplate/
        $ cp ~/ansible-cmdb/src/ansiblecmdb/data/tpl/html_fancy_defs.html ~/mytemplate/

1. Edit the `html_fancy_defs.html` file and add an entry to the `cols =`
   section. In this example, we'll add a column for the "BIOS version".

        <%
          cols = [
           ...
           {"title": "Product Serial","id": "prodserial",    "func": col_prodserial,     "sType": "string", "visible": False},
           {"title": "BIOS version",  "id": "bios_version",  "func": col_bios_version,   "sType": "string", "visible": True},
         ]

1. Now you need to implement the `col_biosversion` template function. In the
   same `html_fancy_defs.html` file, search for the `## Column functions`
   section. Add a column template function called `col_biosversion`:

           <%def name="col_dtap(host, **kwargs)">
             ${jsonxs(host, 'hostvars.dtap', default='')}
           </%def>
         
        +  <%def name="col_bios_version(host, **kwargs)">
        +    ${jsonxs(host, 'ansible_facts.ansible_bios_version', default='')}
        +  </%def>

1. Finally, render the custom template. For this to work, you **must be in
   the same directory as the custom template!**.

        $ ansible-cmdb -t ./html_fancy -i ~/ansible/hosts ~/ansible/out/ > cmdb.html

If you want to modify the `html_fancy_split` template, you'll need to copy a
few more files:

    ansible-cmdb (master) $ mkdir ~/mytemplate
    ansible-cmdb (master) $ cp src/ansiblecmdb/data/tpl/html_fancy_defs.html ~/mytemplate/
    ansible-cmdb (master) $ cp src/ansiblecmdb/data/tpl/html_fancy_split_detail.tpl ~/mytemplate/
    ansible-cmdb (master) $ cp src/ansiblecmdb/data/tpl/html_fancy_split_overview.tpl ~/mytemplate/
    ansible-cmdb (master) $ cp src/ansiblecmdb/data/tpl/html_fancy_split.py ~/mytemplate/

This template is a bit special, as it's not a `.tpl`, but a Python script. You
can use it by pointing the `-t` param to that script:

        $ cd ~/mytemplate
        $ ansible-cmdb -t ./html_fancy_split.py -i ~/ansible/hosts ~/ansible/out/

