# Data eligibility and custody

**Protocol date — 24 December 2026.** Apply these rules before opening benchmark predictions. Keep a separate manifest per dataset revision. The custodian owns unseen pages, lineage IDs, reader assignments, disagreement notes and label seals.

## Selecting benchmark items

Include one question with one printed numeric answer and an unambiguous row and column visible at page resolution. Record the original question unchanged. Do not include target labels, aliases inferred from the answer, reference cells or ground truth in reader prompts. Preserve original units, signs, currency, scale and decimal precision. Keep account of the original denominator.

1. Record dataset ID, revision, licence, split, image hash, source page, original question ID, language and parent.
2. Check for broken joins, repeated images, conflicting annotations and duplicate question IDs. Quarantine conflicts. Retain the full duplicate cluster in a single split.
3. Exclude calculations, multi-answer lists, questions requiring hidden context or outside knowledge, nonnumeric answers and unclear physical sources. Record one primary reason and any additional flags per exclusion. Make this decision before inference.
4. Retain a deterministic sample at the parent level with seed 7301. Report the available, excluded and sampled counts per source. Keep all excluded IDs in a private audit trail.
5. A fluent reader must assess Hindi items. Keep original Hindi, approved translations and any stress derivatives separate. Do not combine adapted benchmark slices with official benchmark scores.
6. If no original questions qualify, disclose the empty selection. Treat any newly written extraction questions as a separate experiment with fresh labels.

## Partition checks

Run `python scripts/check_splits.py PRIVATE_MANIFEST.json` on a redacted JSON list of source rows. Each needs institution, template, near_duplicate, parent, sha256, page, split, may_process, cloud, publish, may_use_on_cloud and may_redistribute. Use actual booleans for the permissions and operation flags. Keep source URLs, rights evidence, dates, exclusions and language eligibility in the custodian register. Do not infer redistribution or upload rights from public availability.

The script checks exact equality of assigned group identifiers and file hashes across splits. A human must assign common IDs to near-duplicates and related templates. Reserve whole institutions for calibration or blind evaluation, with no cross-split reuse of a template or parent. Any previously inspected source stays in development. Share aggregate counts with developers, keeping blind identities and original pages sealed.

## Evidence and study boundaries

Two independent readers submit page-level truth before inference. An adjudicator resolves differences. Reviewers record required source cells even on tricky questions and confirm whether the full scope is visible. The custodian records the identity checks separately from the anonymised archive. Two copies of a generator key are not independent labels.

Do not count screen demonstrations, internal tests or developer measurements as volunteer sessions. Use the [consent text](../study/consent.md), exclude labellers and adjudicators, allocate anonymous session IDs and keep contact details outside the repository. Record opt-outs, task ordering, active verification time and corrections separately from initial decisions. No sessions have been claimed.
