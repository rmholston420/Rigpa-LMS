"""Magi domain event schemas (versioned sub-packages).

ADR-042 places cross-domain events under
``rigpa.protocols.events.<domain>.v<major>``. Slice 5.2 lands the ``v1``
data contracts for the four Magi council topics
(``magi.council.started``, ``magi.member.replied``,
``magi.council.resolved``, ``magi.message.sent``). Registration and the
emit sites are DEFERRED to Slice 5.5 — this slice freezes the payload
shapes only.
"""
