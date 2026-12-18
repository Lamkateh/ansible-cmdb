## -*- coding: utf-8 -*-
<%! from ansiblecmdb.util import to_bool %>

<%namespace name="defs" file="/html_fancy_defs.html" import="*" />

<%
# Default parameter values
collapsed = to_bool(context.get('collapsed', '0'))
skip_empty = to_bool(context.get('skip_empty', '0'))
%>

<% html_header(host['name'], static_url="static") %>
<% html_header_bar(host['name']) %>
<div id="hosts">
  <% html_host_detail(host, collapsed=collapsed, skip_empty=skip_empty, is_split=True) %>
</div>
<% html_footer_bar(version) %>

<script>
$(document).ready( function () {
  <% js_ev_collapse() %>
});
</script>

<% html_footer() %>
