# Nx dependency for native execution data

The Nx project graph discovers nine workspace projects. The graph had no
edge from `quant-execution` to `quant-data`, although the execution package
declares `bybit-quant-data` in its Python manifest and imports the package
for command identity, native projections and paper settlement.

Record the existing import dependency in the Nx project manifest. This
gives `^typecheck`, `^test` and dependency-sensitive task inputs the same
boundary as the locked uv workspace. Keep the current single native
execution package and reuse its existing tasks.

Verify the declared Python dependencies against the complete Nx project
graph and check that the execution package's task graph includes its data
prerequisite. [Repository engineering scope](DEFINE_BYBIT_AI_QUANT.md)
