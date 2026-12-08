"""Validation for user/LLM-supplied column formulas evaluated with ``DataFrame.eval``.

``DataFrame.eval`` understands more than arithmetic: attribute access, method calls,
subscripts, ``@local`` variable references and assignments. Formulas arrive from an
LLM that may be steered by untrusted data, so only a small arithmetic/comparison
subset is accepted: column names, literals, operators and a fixed set of math functions.
"""

import ast
import re

ALLOWED_FUNCTIONS = frozenset(
    {
        "abs", "sqrt", "exp", "expm1", "log", "log1p", "log10", "floor", "ceil",
        "sin", "cos", "tan", "arcsin", "arccos", "arctan", "arctan2",
        "sinh", "cosh", "tanh", "arcsinh", "arccosh", "arctanh",
    }
)  # fmt: skip

_ALLOWED_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.Name,
    ast.Constant, ast.Load, ast.Call,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow,
    ast.USub, ast.UAdd, ast.Not, ast.Invert,
    ast.BitAnd, ast.BitOr, ast.And, ast.Or,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
)  # fmt: skip

_BACKTICK = re.compile(r"`[^`]*`")
MAX_FORMULA_LENGTH = 1000


class FormulaError(ValueError):
    """Raised when a formula uses syntax outside the allowed subset."""


def validate_formula(formula: str, columns: list[str]) -> None:
    """Raise :class:`FormulaError` unless ``formula`` is a safe arithmetic expression."""
    if not isinstance(formula, str) or not formula.strip():
        raise FormulaError("Formula must be a non-empty string")
    if len(formula) > MAX_FORMULA_LENGTH:
        raise FormulaError(f"Formula too long (max {MAX_FORMULA_LENGTH} characters)")

    # pandas allows `quoted column names`; swap them for plain identifiers to parse.
    quoted: dict[str, str] = {}

    def _swap(match: re.Match) -> str:
        placeholder = f"__col{len(quoted)}__"
        quoted[placeholder] = match.group(0)[1:-1]
        return placeholder

    try:
        tree = ast.parse(_BACKTICK.sub(_swap, formula).strip(), mode="eval")
    except SyntaxError as e:
        raise FormulaError(f"Invalid formula syntax: {e.msg}") from e

    known = set(map(str, columns)) | set(quoted.values())
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise FormulaError(f"Unsupported syntax in formula: {type(node).__name__}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in ALLOWED_FUNCTIONS:
                raise FormulaError(
                    f"Only these functions are allowed: {', '.join(sorted(ALLOWED_FUNCTIONS))}"
                )
            if node.keywords:
                raise FormulaError("Keyword arguments are not allowed in formulas")
        elif isinstance(node, ast.Name):
            name = quoted.get(node.id, node.id)
            if (
                name not in known
                and name not in ALLOWED_FUNCTIONS
                and name not in ("True", "False")
            ):
                raise FormulaError(f"Unknown column in formula: {name!r}")
        elif isinstance(node, ast.Constant) and not isinstance(
            node.value, int | float | str | bool
        ):
            raise FormulaError("Unsupported literal in formula")
