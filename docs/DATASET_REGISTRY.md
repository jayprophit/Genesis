# Dataset registry

Every dataset used for training must have a record here. The listed hashes are
for the exact checked-in bytes; token counts vary by tokenizer and are recorded
in each run manifest. These first-party fixtures support pipeline and protocol
experiments, not general language capability.

| ID | Source | SHA-256 | Data/licence status | Allowed use |
|---|---|---|---|---|
| `genesis-seed-v1` | `data/corpus/genesis_seed.txt` (1,568 bytes) | `9eb2d2b9fd52d394e6918d275f7450ea7b0ded60fad1f7e9159e1f20268d8279` | First-party project text; no separate data licence declared | Local owner-directed training; external model release requires review |
| `genesis-tool-use-v1` | `data/sft/tool_use.jsonl` (143,543 bytes; 174 records) | `fbd5497471564b28eee2d59994578ec7717ffe6f5aa7dfd5d1db4351794e4330` | First-party synthetic tool traces; no separate data licence declared | Local owner-directed training; external model release requires review |

`data/sft/tool_use.jsonl.seed5.bak` is a backup, not a training source. It is
excluded unless separately registered. The project does not treat arbitrary
repository documents, chat transcripts, or other repositories as training data.

## Rules

1. Record the exact URI, retrieval date and SHA-256 of the bytes used.
2. Record the licence and whether derivative models may be released.
3. Do not mix a dataset with an unclear licence into a release candidate.
4. Private camera, microphone, screen or workspace data requires a separate,
   explicit training consent. It is never assumed from product use.
5. Keep a held-out split that the training job cannot read.
6. Re-check upstream terms before every public release.

For first-party files, use the repository-relative path as the source URI and
mark retrieval as not applicable. A local training run is not a public release
or an independent licence determination.
