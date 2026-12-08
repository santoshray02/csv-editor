---
sidebar_position: 2
title: I/O and sessions
---

_Generated from the server's tool definitions by `scripts/gen_api_docs.py`. Do not edit by hand._

# I/O and sessions

## load_csv

Load a CSV file into a session.

*modifies session data*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `file_path` | string | yes |  |
| `encoding` | string | no | `"utf-8"` |
| `delimiter` | string | no | `","` |
| `session_id` | string \| null | no | `null` |

## load_file

Load a CSV, TSV, Excel (.xlsx), Parquet, JSON or JSON Lines file (auto-detected
from the extension, or set `format`). For Excel, choose the sheet with `sheet_name`.

*modifies session data*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `file_path` | string | yes |  |
| `format` | string \| null | no | `null` |
| `sheet_name` | string \| integer \| null | no | `null` |
| `encoding` | string | no | `"utf-8"` |
| `session_id` | string \| null | no | `null` |

## load_csv_from_url

Load a CSV file from a URL.

*network access*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `url` | string | yes |  |
| `encoding` | string | no | `"utf-8"` |
| `delimiter` | string | no | `","` |
| `session_id` | string \| null | no | `null` |

## load_csv_from_content

Load CSV data from string content.

*modifies session data*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `content` | string | yes |  |
| `delimiter` | string | no | `","` |
| `session_id` | string \| null | no | `null` |
| `has_header` | boolean | no | `true` |

## export_csv

Export session data to various formats.

***destructive**, idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `file_path` | string \| null | no | `null` |
| `format` | string | no | `"csv"` |
| `encoding` | string | no | `"utf-8"` |
| `index` | boolean | no | `false` |

## get_session_info

Get information about a specific session.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |

## list_sessions

List all active sessions.

*read-only*

No parameters.

## close_session

Close and clean up a session.

***destructive**, idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
