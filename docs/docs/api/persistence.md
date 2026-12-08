---
sidebar_position: 6
title: Auto-save and history
---

_Generated from the server's tool definitions by `scripts/gen_api_docs.py`. Do not edit by hand._

# Auto-save and history

## configure_auto_save

Configure auto-save settings for a session.

*idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `enabled` | boolean | no | `true` |
| `mode` | string | no | `"after_operation"` |
| `strategy` | string | no | `"backup"` |
| `interval_seconds` | integer \| null | no | `null` |
| `max_backups` | integer \| null | no | `null` |
| `backup_dir` | string \| null | no | `null` |
| `custom_path` | string \| null | no | `null` |
| `format` | string | no | `"csv"` |
| `encoding` | string | no | `"utf-8"` |

## disable_auto_save

Disable auto-save for a session.

*idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |

## get_auto_save_status

Get auto-save status for a session.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |

## trigger_manual_save

Manually trigger a save for a session.

***destructive***

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |

## undo

Undo the last operation in a session.

*modifies session data*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |

## redo

Redo a previously undone operation.

*modifies session data*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |

## get_history

Get operation history for a session.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `limit` | integer \| null | no | `null` |

## restore_to_operation

Restore session data to a specific operation point.

***destructive**, idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `operation_id` | string | yes |  |

## clear_history

Clear all operation history for a session.

***destructive**, idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |

## export_history

Export operation history to a file.

***destructive**, idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `file_path` | string | yes |  |
| `format` | string | no | `"json"` |
