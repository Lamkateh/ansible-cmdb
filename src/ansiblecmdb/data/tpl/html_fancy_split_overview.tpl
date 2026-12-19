## -*- coding: utf-8 -*-
<%! from ansiblecmdb.util import to_bool %>

<%namespace name="defs" file="/html_fancy_defs.html" import="*" />

<%
# Default parameter values
collapsed = to_bool(context.get('collapsed', '0'))
host_details = to_bool(context.get('host_details', '1'))
skip_empty = to_bool(context.get('skip_empty', '0'))

# Get column definitions from html_fancy_defs.html
cols = var_cols(columns, exclude_columns)

# Extend default columns with custom columns
cols.extend(cust_cols)

# Set the link type for the host overview table's 'host' column (the link that
# takes you to the host details).
link_type = "external"
if host_details is False:
  link_type = "none"
%>

<% html_header("Ansible Overview", static_url="static") %>
<% html_header_bar("Host overview") %>
% if views_mode():
  <% html_views(hosts, skip_empty=skip_empty, link_type=link_type) %>
% endif
<% html_col_toggles(cols) %>
<% html_host_overview(cols, hosts, skip_empty=skip_empty, link_type=link_type) %>
<script>
$(document).ready( function () {
  <% js_init_host_overview(cols) %>
  % if views_mode():
  <% js_views(link_type=link_type) %>
  % endif
  % if alerts_mode():
  <% js_alerts() %>
  % endif
  % if summary_mode():
  <% js_summary() %>
  % endif
  <% js_ev_collapse() %>
});
</script>
<% html_footer() %>
