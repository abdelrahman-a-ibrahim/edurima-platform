"""Business modules.

Each subpackage owns its tables and exposes a public ``service`` (and later
``events``) interface; other modules must not import its internals (enforced by
import-linter, #141). Each has its own README.md.
"""
