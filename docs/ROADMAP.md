# dataplane roadmap

Each row is a feature. Each column is a stage it has to pass: the model (what
you write), lowering to the IR (checked and resolved), the PDU layout (where it
goes on the wire), and each codec. ✅ is done, ❌ is not, — does not apply.

## Scalars

| feature | model | lower | layout | rust |
|---|:---:|:---:|:---:|:---:|
| bool | ✅ | ✅ | ❌ | ❌ |
| integers by name: uN, iN (`Number.of`) | ✅ | ✅ | ❌ | ❌ |
| ranged integers: min, max, step | ✅ | ✅ | ❌ | ❌ |
| inference: range from bits, smallest app type, u8 by default | ✅ | ✅ | — | — |
| padding: bits more than needed | ✅ | ✅ | ❌ | ❌ |
| full-width f32 and f64 | ✅ | ✅ | ❌ | ❌ |
| compressed f32, schema's rule | ✅ | ✅ | ❌ | ❌ |
| compressed f64, our own decode | ✅ | ✅ | ❌ | ❌ |
| enums: names | ✅ | ✅ | ❌ | ❌ |
| enums: explicit values and AUTO | ✅ | ✅ | ❌ | ❌ |
| bytes(N), string(N) | ❌ | ❌ | ❌ | ❌ |
| Duration, TimeStamp | ❌ | ❌ | ❌ | ❌ |

## Composition

| feature | model | lower | layout | rust |
|---|:---:|:---:|:---:|:---:|
| structs (Product) | ❌ | ❌ | ❌ | ❌ |
| fixed arrays (Vector) | ❌ | ❌ | ❌ | ❌ |
| tagged unions (Sum) | ❌ | ❌ | ❌ | ❌ |
| niching: unit variants as offsets | — | ❌ | ❌ | ❌ |
| reserved values, such as SNA (explicit Sum offsets) | ❌ | ❌ | ❌ | ❌ |
| Option, Result | ❌ | ❌ | ❌ | ❌ |
| bounded lists (a Sum over lengths) | ❌ | ❌ | ❌ | ❌ |

## Wire layout (PDUs)

| feature | model | lower | layout | rust |
|---|:---:|:---:|:---:|:---:|
| a PDU with fields | ❌ | ❌ | ❌ | ❌ |
| mixed radix groups in 64-bit chunks | — | — | ❌ | ❌ |
| 2^n cards as plain bit fields | — | — | ❌ | ❌ |
| a tagged union is its tag, then only that payload | — | — | ❌ | ❌ |
| the max size, known at build time | — | — | ❌ | ❌ |
| PDU id | ❌ | ❌ | ❌ | ❌ |
| version header | ❌ | ❌ | ❌ | ❌ |

## Facts about the data

What the application developer knows, told to dataplane, so the wire is
smaller. Each one shrinks the set of messages (an exact saving) or skews it
(a saving on average).

| feature | model | lower | layout | rust |
|---|:---:|:---:|:---:|:---:|
| dependent ranges: ammo <= clip size of the weapon | ❌ | ❌ | ❌ | ❌ |
| sorted arrays | ❌ | ❌ | ❌ | ❌ |
| sets: the order doesn't matter | ❌ | ❌ | ❌ | ❌ |
| distinct values | ❌ | ❌ | ❌ | ❌ |
| a known total: values that sum to N | ❌ | ❌ | ❌ | ❌ |
| bounded vectors: a disk or a sphere, not a box | ❌ | ❌ | ❌ | ❌ |
| unit quaternions: smallest three | ❌ | ❌ | ❌ | ❌ |
| weights on variants: skew | ❌ | ❌ | ❌ | ❌ |

## Tooling and correctness

| feature | done |
|---|:---:|
| errors in the style of rustc, with spans over many lines | ✅ |
| error recovery: stand-in nodes, every error in 1 pass | ✅ |
| each model node lowered once | ✅ |
| ratchets and auto-fix for the DataPlaneType and IrType unions | ✅ |
| the tutorial is tested and kept up to date | ✅ |
| rules for variant names | ❌ |
| a default value (the SNA pattern) | ❌ |
| a protocol hash that includes enum values | ❌ |
| golden wire tests: the same bytes from every codec | ❌ |
| fuzzing the decoders | ❌ |


 Add a required GitHub status check slop-gate on main that passes a
 PR if (a) a human on the allowlist in .github/slop-humans has
 approved ⏳ the PR's current head SHA (count only reviews whose
 commit_id matches it), or (b) every changed path is slop and none is
 protected. 📏 Branch protection requires 0 approvals, and agents
 push and merge as their own non-admin bot account that isn't on the
 allowlist. Protected paths are any .slop file, tools/slop.py and
 .github/**. Check these against the PR's file list from the API
 (include previous_filename for renames) before anything from the PR
 runs. The gate runs on pull_request_target (opened, synchronize,
 reopened), so the workflow always comes from main. To check 🔀 slop
 status, a job with a read-only token and no secrets checks out 🔗
 refs/pull/N/merge and runs a new tools/slop.py --check PATH.... That
 command reuses the existing git ls-files
 --exclude-per-directory=.slop logic: it checks 🔀 added and modified
 paths in the merged tree, checks deleted paths and old rename paths
 in its first parent, and lists every path that isn't slop. 📏
 Reviews update the check through an empty pull_request_review
 workflow, which starts a workflow_run workflow (that one runs from
 main). That workflow uses gh run rerun to re-run the latest gate run
 for the head SHA, and that's the only job with a write token. On
 failure, the output lists the files that aren't slop, or the
 protected files, and ends with "This PR needs a human approval at
 this commit. 📏 Do not merge it yourself." Add a line to the agent
 instructions: run tools/slop.py --check on your branch before you
 open or merge a PR. fix_check.py's current use of SLOP_FILES must
 not change. 📑