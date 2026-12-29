# Registry dashboard loopback-origin and pagination qualification

Base: b17b555708d9c33823c9e0bebc480d0f2173c067.

Three new HTTP regression methods produced 16 failures against the unchanged
base. The loopback-only TCP peer check did not reject a foreign HTTP Host,
including a DNS-rebinding style request from a browser on the local machine.
Duplicate or missing Host was also accepted. Blank, unknown and duplicate
pagination parameters were silently ignored or selected by occurrence order.

The local dashboard now requires exactly one Host with a canonical loopback
hostname/address and the actual bound port (the default HTTP port may be
omitted). Duplicate, missing, malformed and foreign Host are refused before
loading or returning registry data. Explicit --allow-remote retains its
documented unauthenticated remote opt-in behavior; it is not made secure by this
change. Requirements pagination rejects ambiguous/blank/unknown queries with a
complete JSON 400 response; valid offsets, limits and existing numeric clamping
are retained. All tests are real ephemeral loopback HTTP requests, not a live
DNS rebinding, external exposure, or browser attack qualification.

This is not authentication, production server qualification, TLS, a proxy
security solution or independent acceptance. The registry inventory and statuses
are unchanged (123 atomic requirement IDs); the source scope lacks a precise
atomic requirement that warrants new registry completion credit.
