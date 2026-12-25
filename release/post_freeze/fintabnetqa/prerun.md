# FinTabNetQA pre-run record

This post-freeze benchmark uses 40 questions from 40 tables. Each question was checked against its source image before inference. The worker makes 80 calls.

**RowSure S expected to release 0–4 of 40 because FinTabNetQA tables lack ruled columns.**

## Selection

Source [TableVQA-Bench by terryoo](https://huggingface.co/datasets/terryoo/TableVQA-Bench/tree/17e291af2b1cbc9340509a0412a6f1c05b0a76b5) with split `fintabnetqa` and seed **7301**.

Exclude zero-based rows 0–59 and every question sharing their tables. No further prior exposures reported. Rebuilt eligibility from the pinned split because the local template was empty. Rank by ascending SHA-256 of UTF-8 seed:qa_id using decimal seed. Require a unique numeric cell matching the reference after removing scale words and ignoring currency for discovery only. Keep percent and sign. Take the first 40 distinct tables by QA ID without its final question suffix. Check each against the image.

The 60 excluded rows cover 55 tables, removing another 17 questions. The reproducible filter yields 110 distinct candidate tables. The frozen code is `718f17fd810229644d90fcd6902eec8453e6788c`. Dataset, task and private label digests are recorded in [prerun.json](prerun.json).

## Scoring

Score the literal printed cell without inferred scale words. Compare frozen generic_lookup numeric values including sign, currency and percent. Ignore grouping commas and insignificant decimal zeros. Count only ACCEPT as released. A mismatching release is wrong. Report REVIEW and ABSTAIN separately.

B0 uses the original question. B1 uses the frozen structured prompt and recovery. S uses the frozen policy with independent English OCR. ask_twice releases only when B0 and B1 both accept equivalent values, otherwise REVIEW. O releases zero because a question alone supplies no row label for OCR selection.

TableVQA-Bench CC BY 4.0. Upstream FinTabNet images excluded from public repo. Only a subset of item IDs and protocol metadata are published. [CC BY 4.0 terms](https://creativecommons.org/licenses/by/4.0/).

## Reproduction

Use Python 3.12 and the repository CPU lock. To rebuild the private inputs, install pyarrow 27 and run `python -B scripts/prepare_fintabnetqa.py PATH_TO_PARQUET` on the pinned split. Upload only the resulting worker ZIP as a private Kaggle dataset. Keep the gold local.

With English tessdata under `private/tessdata`, run `python -B scripts/score_fintabnetqa.py PATH_TO_READS_JSON` with the returned run.json alongside. Review every wrong release with two people before reporting results.

## Selected QA IDs in worker order

1. `VRSN_2009_page_40.pdf90372_1`
2. `ZBRA_2006_page_35.pdf473_0`
3. `MPC_2017_page_62.pdf2858_2`
4. `VRSN_2007_page_161.pdf90546_2`
5. `PKI_2017_page_35.pdf100860_1`
6. `AKAM_2007_page_76.pdf30906_2`
7. `WAB_2010_page_73.pdf136539_0`
8. `JNPR_2018_page_146.pdf110697_2`
9. `URI_2018_page_42.pdf34438_0`
10. `WDC_2013_page_51.pdf69384_1`
11. `PXD_2005_page_125.pdf10013_1`
12. `TDG_2015_page_114.pdf64950_1`
13. `AKAM_2014_page_38.pdf30860_0`
14. `TSN_2010_page_53.pdf144980_1`
15. `SYK_2016_page_31.pdf136859_1`
16. `UNM_2018_page_210.pdf45225_2`
17. `DLR_2006_page_56.pdf21954_1`
18. `TSN_2011_page_56.pdf144711_2`
19. `DLR_2016_page_64.pdf21999_1`
20. `CHD_2018_page_43.pdf147708_2`
21. `DLR_2008_page_70.pdf21873_2`
22. `LH_2017_page_48.pdf21583_1`
23. `MKC_2013_page_47.pdf58146_1`
24. `PNR_2016_page_68.pdf87289_1`
25. `DOV_2008_page_42.pdf149334_1`
26. `KSU_2007_page_65.pdf27887_1`
27. `AMZN_2014_page_41.pdf61696_2`
28. `TEL_2012_page_77.pdf50171_2`
29. `PEP_2011_page_67.pdf25145_2`
30. `NVR_2015_page_56.pdf22513_0`
31. `URI_2018_page_40.pdf34436_1`
32. `WU_2009_page_100.pdf67994_1`
33. `DGX_2012_page_117.pdf1355_2`
34. `DOV_2018_page_50.pdf149013_2`
35. `ISRG_2006_page_71.pdf102864_0`
36. `CHD_2011_page_53.pdf147698_0`
37. `URI_2012_page_84.pdf34530_2`
38. `HOG_2017_page_27.pdf101238_0`
39. `JNPR_2007_page_187.pdf110836_0`
40. `AKAM_2010_page_60.pdf31095_2`
