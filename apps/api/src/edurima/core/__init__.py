"""Cross-cutting infrastructure shared by every module.

Contents: configuration, database layer, tenancy, errors, logging, middleware,
observability, health, ids and pagination. Business modules depend on ``core``;
``core`` never depends on a business module. See ``core/README.md``.
"""
