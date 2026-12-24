# inputs/

Put these two files here. They are not part of this repository (see `.gitignore`).

| File | Where to get it | SHA-256 |
| --- | --- | --- |
| `FWUP0010.DAT` | Fujifilm X-T2 firmware 4.41 from the official Fujifilm site | `dd02ec5a862cf0e6f03a519a600ed99435efa442848249945b13ca6d78fabb25` |
| `xh1_ultimate_config.json` | X-H1 Ultimate, https://github.com/cescqh-cloud/xh1_ultimate (commit 4d35a1c) | `817f87feef70558a68da9bdfeed03ca4e84066b60757da93225e8b3fab7a652a` |

The build checks both hashes. With different files it still runs, but the output will not match the release SHA-256.
