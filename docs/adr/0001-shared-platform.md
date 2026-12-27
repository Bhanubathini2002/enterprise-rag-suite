# ADR-0001: One shared platform, ten technique modules
Status: accepted. Ten separate repos would duplicate auth/ACL/eval/observability
and drift. One platform (`core.py`+`api.py`) with ten modules that each own only
their distinctive mechanism keeps enterprise controls uniform and testable.
