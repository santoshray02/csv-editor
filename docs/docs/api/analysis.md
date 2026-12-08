---
sidebar_position: 4
title: Analysis
---

_Generated from the server's tool definitions by `scripts/gen_api_docs.py`. Do not edit by hand._

# Analysis

## get_statistics

Get statistical summary of numerical columns.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `columns` | array of string \| null | no | `null` |
| `include_percentiles` | boolean | no | `true` |

## get_column_statistics

Get detailed statistics for a specific column.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `column` | string | yes |  |

## get_correlation_matrix

Calculate correlation matrix for numeric columns.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `method` | string | no | `"pearson"` |
| `columns` | array of string \| null | no | `null` |
| `min_correlation` | number \| null | no | `null` |

## group_by_aggregate

Group data and apply aggregation functions.

***destructive***

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `group_by` | array of string | yes |  |
| `aggregations` | object | yes |  |

## get_value_counts

Get value counts for a column.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `column` | string | yes |  |
| `normalize` | boolean | no | `false` |
| `sort` | boolean | no | `true` |
| `ascending` | boolean | no | `false` |
| `top_n` | integer \| null | no | `null` |

## detect_outliers

Detect outliers in numeric columns.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `columns` | array of string \| null | no | `null` |
| `method` | string | no | `"iqr"` |
| `threshold` | number | no | `1.5` |

## profile_data

Generate comprehensive data profile.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `include_correlations` | boolean | no | `true` |
| `include_outliers` | boolean | no | `true` |
