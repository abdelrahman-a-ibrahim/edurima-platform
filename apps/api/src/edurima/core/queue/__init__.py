"""Background work: transactional outbox, job queue and worker.

Business modules use only:
- ``publish_event(session, topic, payload)``: record a domain event in the current
  transaction (see ``outbox.py``),
- ``job_handler`` / ``subscribe`` from ``registry.py`` to react to events.
Everything else (where jobs are stored, how they're claimed) is an adapter
detail in ``postgres.py``. See ``README.md`` in this folder.
"""
