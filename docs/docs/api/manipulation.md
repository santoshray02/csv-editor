---
sidebar_position: 3
title: Data manipulation
---

_Generated from the server's tool definitions by `scripts/gen_api_docs.py`. Do not edit by hand._

# Data manipulation

## filter_rows

Filter rows based on conditions.

***destructive***

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `conditions` | array of object | yes |  |
| `mode` | string | no | `"and"` |

## sort_data

Sort data by columns.

*idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `columns` | array | yes |  |

## select_columns

Select specific columns from the dataframe.

***destructive**, idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `columns` | array of string | yes |  |

## rename_columns

Rename columns in the dataframe.

*modifies session data*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `mapping` | object | yes |  |

## add_column

Add a new column to the dataframe.

*modifies session data*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `name` | string | yes |  |
| `value` | any | no | `null` |
| `formula` | string \| null | no | `null` |

## remove_columns

Remove columns from the dataframe.

***destructive***

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `columns` | array of string | yes |  |

## update_column

Update values in a specific column with simple operations like replace, extract, split, etc.

***destructive***

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `column` | string | yes |  |
| `operation` | string | yes |  |
| `value` | any \| null | no | `null` |
| `pattern` | string \| null | no | `null` |
| `replacement` | string \| null | no | `null` |

## change_column_type

Change the data type of a column.

***destructive**, idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `column` | string | yes |  |
| `dtype` | string | yes |  |
| `errors` | string | no | `"coerce"` |

## fill_missing_values

Fill or remove missing values.

***destructive**, idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `strategy` | string | no | `"drop"` |
| `value` | any | no | `null` |
| `columns` | array of string \| null | no | `null` |

## remove_duplicates

Remove duplicate rows.

***destructive**, idempotent*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `subset` | array of string \| null | no | `null` |
| `keep` | string | no | `"first"` |
