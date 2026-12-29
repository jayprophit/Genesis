# Local layered memory valid-time consistency

Base: e9613b9022ce06a7ecca9116cd9d192638ec5a1f.

Three regression methods produced 13 assertion failures on the unchanged base:
impossible and malformed dates could be inserted or queried; a date-only
query and its equivalent UTC midnight selected different records; malformed
persisted interval metadata could be silently filtered away.

Input and persisted valid-time intervals are validated as canonical UTC dates
or UTC second-resolution timestamps. A date-only value is compared as UTC
midnight, preserving its existing stored representation. Validity is a
half-open interval [start,end), with nullable bounds. Empty, impossible,
reversed and zero-duration intervals are rejected. Event-time query validates
eligible active records before filtering so corrupt intervals fail closed
instead of becoming invisible.

Existing valid date and UTC timestamp records remain readable; invalid legacy
metadata requires explicit recovery rather than guessed conversion. The method
named bitemporal_at is active-record valid-time lookup only, not a historical
recorded-time revision query. No full temporal index, timezone conversion,
external data quality, independent acceptance or host-loss qualification is
claimed. Existing partial GEN-REQ-0052-05 gains exact scoped citations; all
123 IDs and statuses remain unchanged.
