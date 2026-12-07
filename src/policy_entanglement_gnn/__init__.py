"""Generalized Notation Notation (GNN) — the fifth track of the framework.

This package is the project-owned implementation of the GNN bridge scoped in
``docs/manuscript/S08_gnn_generalized_notation_extension.md``.  It parses authentic
GNN v1.1 source files (``gnn/*.gnn.md``), reconstructs the policy-entanglement
mutual-information curve from the GNN-declared coupling (the round-trip),
verifies the production pymdp harness against its GNN specification, and emits
a Lean typed-structure contract from a GNN model.

Public API:
    * :func:`~policy_entanglement_gnn.parser.parse_gnn`, :func:`~policy_entanglement_gnn.parser.parse_gnn_file`,
      :class:`~policy_entanglement_gnn.parser.GNNParseError`
    * :class:`~policy_entanglement_gnn.model.GnnModel`, :class:`~policy_entanglement_gnn.model.GnnVariable`,
      :class:`~policy_entanglement_gnn.model.GnnConnection`
    * :func:`~policy_entanglement_gnn.bridge.reconstruct_mi_curve`, :func:`~policy_entanglement_gnn.bridge.entangled_joint`,
      :func:`~policy_entanglement_gnn.bridge.build_joint_coupling`, :func:`~policy_entanglement_gnn.bridge.per_stream_priors`
    * :func:`~policy_entanglement_gnn.lean_emit.emit_lean_structure`

Conformance tooling (imported by module path):
    * :mod:`policy_entanglement_gnn.harness` — production-ensemble binding + elementwise
      conformance report for ``gnn/production_ensemble.gnn.md``
    * :mod:`policy_entanglement_gnn.upstream` — the release the ``gnn`` arm selected and
      parser-digest conformance support (the pin itself is read and validated
      by the GNN–FEP shared reader, ``python -m gnn.importers``)
"""

from __future__ import annotations

from policy_entanglement_gnn.bridge import (  # noqa: F401
    build_joint_coupling,
    entangled_joint,
    per_stream_priors,
    reconstruct_mi_curve,
)
from policy_entanglement_gnn.lean_emit import emit_lean_structure  # noqa: F401
from policy_entanglement_gnn.model import GnnConnection, GnnModel, GnnVariable  # noqa: F401
from policy_entanglement_gnn.parser import GNNParseError, parse_gnn, parse_gnn_file  # noqa: F401

__all__ = [
    "GNNParseError",
    "GnnConnection",
    "GnnModel",
    "GnnVariable",
    "build_joint_coupling",
    "emit_lean_structure",
    "entangled_joint",
    "parse_gnn",
    "parse_gnn_file",
    "per_stream_priors",
    "reconstruct_mi_curve",
]
