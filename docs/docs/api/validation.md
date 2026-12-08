---
sidebar_position: 5
title: Validation
---

_Generated from the server's tool definitions by `scripts/gen_api_docs.py`. Do not edit by hand._

# Validation

## validate_schema

Validate data against a schema definition.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `schema` | object | yes |  |

## check_data_quality

Check data quality based on predefined or custom rules.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `rules` | array of object \| null | no | `null` |

## find_anomalies

Find anomalies in the data using multiple detection methods.

*read-only*

| Parameter | Type | Required | Default |
|---|---|---|---|
| `session_id` | string | yes |  |
| `columns` | array of string \| null | no | `null` |
| `sensitivity` | number | no | `0.95` |
| `methods` | array of string \| null | no | `null` |
