"""History importers: parse external archives into a normalized ImportDocument.

Each parser only *reads* a file; persisting is done by
app/services/import_service.py, so every format shares the same rules
(original dates, idempotency, author/channel creation).
"""
