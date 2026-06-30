"""rigpa.domains.apex — APEX privileged domain (Phase 1 stub).

APEX is the kernel-privileged domain that owns the unified ``Intention`` model
and the six ``Resource`` balances (time, money, attention, compute, knowledge,
energy). Group F (this phase) wires the domain logic, query service, and
change-approval protocol; Group C only lays the ORM foundation so the kernel
migration can create the ``intentions`` and ``resources`` tables.

See spec §6 (Group F) and ADRs 014/015/043 for the full domain contract.
"""
