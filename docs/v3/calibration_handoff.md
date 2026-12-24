# Calibration handoff checks

The private candidate batch contains 90 requests on 30 page images. The family allocation reserves all 14 source groups for calibration. The previously unidentified international notice is from IIT Gandhinagar. Its source URL is recorded in `configs/licences.csv`.

## Input corrections before inference

- All nine IIT Jodhpur requests on `cal-10`, `cal-11` and `cal-12` use `campus_fee`, programme `All non-Executive`, basis `semester`, and currency `INR`, as requested by the project owner. Preserve the requested context in inference and allow the scope verifier to assess its support on the page.
- `cal-09-1` names `With the Institute Fellowship (INR)`, the first amount column. Its Student Medical Fund cell prints `1,040`. The SAARC subheading belongs to the adjacent Without Fellowship group. Matching amounts in both columns do not merge their physical sources.
- `cal-29-2` and `cal-30-2` ask for the printed Electricity Charges under a generic lookup task with no period supplied. Both cells print `6800.00`. The visible pages explicitly mark Seat Rent as P.A. and Mess Advance as Per Semester. The Electricity Charges heading does not explicitly state either period. Preserve that distinction when reporting the result.

## OCR and labeling status

The saved OCR witnesses for `cal-29` and `cal-30` have `status=unreadable`, with `LAYOUT` and `ValueError` details. Keep both pages, their labels, and the original failed witnesses in the calibration replay. These are layout extraction failures even though the pages are visually readable. They contribute to review load.

The supplied adjudicated JSON marks every row `ai_visually_verified_pending_human_signoff`. Reader A and B have identical records after alignment by ID. Their files establish 90 matching records, but do not establish independent human review. The owner needs to confirm the independent reviews and adjudication before treating the supplied labels as double-labeled gold.

The supplied license table leaves cloud permission pending. The project owner's handoff explicitly clears these sources for private Kaggle use. The merged ledger records that authorization and retains the restriction on redistribution.

## Completion dependencies

The final private GPU dataset contains the corrected tasks and original page images. It carries no answer records or OCR outputs. Run its private calibration notebook with the approved secret and dual T4 GPUs for 180 reads.

After retrieval, `collect_calibration.py` in the private handoff checks hashes, provenance, both read arms and runtime settings. With the original adjudicated 48-page pilot labels and confirmed independent calibration reviews, it assembles `private/pilot-and-calibration.json` and executes E1. Preserve the original pilot gold corresponding to the original inference lock. The local generator key requires independent visible review and cannot establish that lock.

The custodian must compute the blind gold seal from the actual blinded adjudicated dataset. The operator can validate and commit the supplied SHA-256 when that artifact exists. The calibration labels' hash is a separate artifact. Freeze follows the winning arm, common mode decision, actual blind seal, and recorded status of the outstanding BF16 comparison.
