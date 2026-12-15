# Worked case for audit finite policy coupling

Two normalized 2×2 tables can have identical one-stream marginals. The uniform joint factorizes. The positively associated joint gives both matching pairs mass 0.45.

An analysis that compares marginal probabilities alone misses the change. The maximum cell difference from the product is one fifth in the positively associated joint.

```pycon
>>> from fractions import Fraction as Q
>>> def residual(table):
...     rows = [sum(row) for row in table]
...     cols = [sum(col) for col in zip(*table, strict=True)]
...     return (
...         rows,
...         cols,
...         max(abs(table[i][j] - p * q) for i, p in enumerate(rows) for j, q in enumerate(cols)),
...     )
>>> independent = ((Q(1, 4), Q(1, 4)),) * 2
>>> associated = ((Q(9, 20), Q(1, 20)), (Q(1, 20), Q(9, 20)))
>>> a, b = residual(independent), residual(associated)
>>> (a[:2] == b[:2], a[2], b[2])
(True, Fraction(0, 1), Fraction(1, 5))

```

This is an original, synthetic exercise. The [pinned public entry point](https://github.com/ActiveInferenceInstitute/policy_entanglement/blob/8a1147edb9c6481dc4e02cbc54bb0a46ada9b1ee/docs/CONCEPTS.md) supplies project context for the method. Execute a native path separately if a claim depends on that path.
