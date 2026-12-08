---
sidebar_position: 4
title: Examples
---

# Examples

Runnable scripts live in the repository's [`examples/`](https://github.com/santoshray02/csv-editor/tree/main/examples) folder. They call the tool functions directly, so you can try them without an MCP client:

```bash
git clone https://github.com/santoshray02/csv-editor.git
cd csv-editor
uv sync
uv run python examples/basic_usage.py
```

| Script | Shows |
|---|---|
| [`basic_usage.py`](https://github.com/santoshray02/csv-editor/blob/main/examples/basic_usage.py) | Loading, statistics, filtering, sorting and exporting |
| [`demo.py`](https://github.com/santoshray02/csv-editor/blob/main/examples/demo.py) | Data quality checks, profiling and correlations |
| [`history_demo.py`](https://github.com/santoshray02/csv-editor/blob/main/examples/history_demo.py) | Operation history with undo and redo |
| [`auto_save_demo.py`](https://github.com/santoshray02/csv-editor/blob/main/examples/auto_save_demo.py) | Auto-save strategies (backup, versioned, custom) |
| [`auto_save_overwrite.py`](https://github.com/santoshray02/csv-editor/blob/main/examples/auto_save_overwrite.py) | Opting in to overwriting the source file |
| [`update_consignee_example.py`](https://github.com/santoshray02/csv-editor/blob/main/examples/update_consignee_example.py) | Cleaning a text column with `update_column` |

## Typical conversations

Once the server is connected to your assistant, ask in plain language:

- *"Load `sales.csv`, remove duplicate rows, and show me revenue by region."*
- *"Profile `customers.xlsx` (sheet `2024`) and flag columns with more than 10% missing values."*
- *"Find outliers in the `amount` column, then export the cleaned data to Parquet."*
- *"Undo that last filter."*

See the [API reference](./api/overview) for every tool and its parameters.
