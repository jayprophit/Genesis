# Local Ghost observation integrity and optional external head pin

Base: 9191294624e8acc8ccae442a5d14d8b006e98d65.

Three regression methods against the unchanged baseline gave 11 assertion
failures and one error. Ghost observation accepted ambiguous JSON encodings
(non-string mapping keys and tuples), excessive depth and over-limit payloads.
Runtime also replaced falsey non-object extras with an empty object, appending
traces for invalid observations. Existing structural restore could not verify
an independently known trace head.

Ghost now shares identity's typed finite JSON canonicalization with a 64-level
nesting bound and 4 MiB encoded limit per canonical object. Valid JSON uses
unchanged canonical bytes, preserving previous valid trace chains. Invalid
observations fail before append. Runtime treats only None as unspecified extra.
Callers with an independent trusted ghost head may pass expected_head to
Ghost.restore; mismatches, malformed pins and truncated trace chains are
rejected. Unpinned local restore remains supported, including empty history;
it cannot detect consistent rollback. The runtime's automatic reopen does not
yet obtain or enforce an external pin.

These are local synthetic fixture checks, not authentication, consciousness,
observational truth, tamper-proof custody, externally authenticated pins,
host-loss recovery or production qualification. Registry ID and status
inventory remains unchanged; only existing scoped partial evidence for
GEN-REQ-0062-01 is supplemented by exact positive tests.
