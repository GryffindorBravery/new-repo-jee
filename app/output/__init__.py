"""Output assembly layer: sorters + Section A/B assemblers.

Kept separate from the route handlers to:
  - Make the route handler readable
  - Allow unit testing of sort/assemble logic in isolation
  - Enable reuse from CLI runner or other callers
"""
