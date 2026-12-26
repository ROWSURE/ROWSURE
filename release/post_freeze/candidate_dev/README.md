# Candidate development replay

Local CPU replay with zero new model calls. The two development splits determine selection. The previously opened financial benchmark is a follow-up only.

Development choice after regression checks **B**. Frozen S remains the shipped reference. A and B have identical model cost. Ties favour A.

Address matching uses full-page words, grid borders and independent text gaps. A permits a sharper read of an existing leaf. B also accepts a reconstructed stacked path after checking parent and child spans and rereading locally. No automatic absence is inferred. The OCR2 comparator uses B’s layout without the model veto.

Gains and losses count correct answers relative to S on the same IDs. A wrong value or a wrong labelled address counts as wrong. For amount-only controls and the financial benchmark, exact source accuracy is unavailable. A dash means unavailable or undefined. The benchmark requires numeric and printed unit agreement.

The original frozen decisions use the saved witnesses for development and local English OCR on the benchmark. A missing ruled grid prevents candidate release even when the reader proposes a correct value. A hold on the known dollar error does not establish recovery of the currency.

Times in the per-item files cover the combined local comparison, including shared layout work on the first request for each page. They exclude original inference and benchmark OCR extraction. No fresh end-to-end latency or GPU cost per answer was measured.

## Pilot

|System|N|A|W|R|Z|A/N|Right/A|W/A|W/N|R/N|Z/N|Source correct / labelled|Gained|Lost|False absences|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|B0|48|33|4|15|0|68.75%|87.88%|12.12%|8.33%|31.25%|0.00%|—|4|10|0|
|B1|48|43|5|5|0|89.58%|88.37%|11.63%|10.42%|10.42%|0.00%|—|3|0|0|
|ask_twice|48|30|2|18|0|62.50%|93.33%|6.67%|4.17%|37.50%|0.00%|—|3|10|0|
|O|48|20|0|28|0|41.67%|100.00%|0.00%|0.00%|58.33%|0.00%|20/20|0|15|0|
|OCR2|48|35|0|13|0|72.92%|100.00%|0.00%|0.00%|27.08%|0.00%|35/35|0|0|0|
|S|48|35|0|13|0|72.92%|100.00%|0.00%|0.00%|27.08%|0.00%|35/35|0|0|0|
|A|48|35|0|13|0|72.92%|100.00%|0.00%|0.00%|27.08%|0.00%|35/35|0|0|0|
|B|48|35|0|13|0|72.92%|100.00%|0.00%|0.00%|27.08%|0.00%|35/35|0|0|0|

**B0 wrong releases** `8d79f07ddf92d8675a36`, `8d8365d553ca0d69ded3`, `d9b76e7674d73db4f45a`, `faec93bf78e34bdaa417`

**B1 wrong releases** `614bbe1ac3cc8fcc7a91`, `8d79f07ddf92d8675a36`, `8d8365d553ca0d69ded3`, `d9b76e7674d73db4f45a`, `faec93bf78e34bdaa417`

**ask_twice wrong releases** `d9b76e7674d73db4f45a`, `faec93bf78e34bdaa417`

## Calibration

|System|N|A|W|R|Z|A/N|Right/A|W/A|W/N|R/N|Z/N|Source correct / labelled|Gained|Lost|False absences|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|B0|87|68|2|19|0|78.16%|97.06%|2.94%|2.30%|21.84%|0.00%|—|59|1|0|
|B1|87|48|0|34|5|55.17%|100.00%|0.00%|0.00%|39.08%|5.75%|—|40|0|0|
|ask_twice|87|46|0|41|0|52.87%|100.00%|0.00%|0.00%|47.13%|0.00%|—|39|1|0|
|O|87|4|0|83|0|4.60%|100.00%|0.00%|0.00%|95.40%|0.00%|4/4|0|4|0|
|OCR2|87|10|0|77|0|11.49%|100.00%|0.00%|0.00%|88.51%|0.00%|10/10|3|1|0|
|S|87|8|0|79|0|9.20%|100.00%|0.00%|0.00%|90.80%|0.00%|8/8|0|0|0|
|A|87|9|0|78|0|10.34%|100.00%|0.00%|0.00%|89.66%|0.00%|9/9|2|1|0|
|B|87|10|0|77|0|11.49%|100.00%|0.00%|0.00%|88.51%|0.00%|10/10|3|1|0|

**B0 wrong releases** `cal-07-3`, `cal-08-3`

**OCR2 recovered** `cal-04-2`, `cal-10-2`, `cal-12-2`

**OCR2 lost** `cal-27-2`

**A recovered** `cal-10-2`, `cal-12-2`

**A lost** `cal-27-2`

**B recovered** `cal-04-2`, `cal-10-2`, `cal-12-2`

**B lost** `cal-27-2`

## Follow-Up

|System|N|A|W|R|Z|A/N|Right/A|W/A|W/N|R/N|Z/N|Source correct / labelled|Gained|Lost|False absences|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|B0|40|4|0|36|0|10.00%|100.00%|0.00%|0.00%|90.00%|0.00%|—|3|1|0|
|B1|40|34|7|6|0|85.00%|79.41%|20.59%|17.50%|15.00%|0.00%|—|25|0|0|
|ask_twice|40|3|0|37|0|7.50%|100.00%|0.00%|0.00%|92.50%|0.00%|—|2|1|0|
|O|40|0|0|40|0|0.00%|—|—|0.00%|100.00%|0.00%|—|0|2|0|
|OCR2|40|0|0|40|0|0.00%|—|—|0.00%|100.00%|0.00%|—|0|2|0|
|S|40|3|1|37|0|7.50%|66.67%|33.33%|2.50%|92.50%|0.00%|—|0|0|0|
|A|40|0|0|40|0|0.00%|—|—|0.00%|100.00%|0.00%|—|0|2|0|
|B|40|0|0|40|0|0.00%|—|—|0.00%|100.00%|0.00%|—|0|2|0|

**B1 wrong releases** `fintabnetqa-UNM_2018_page_210.pdf45225_2`, `fintabnetqa-LH_2017_page_48.pdf21583_1`, `fintabnetqa-MKC_2013_page_47.pdf58146_1`, `fintabnetqa-DOV_2008_page_42.pdf149334_1`, `fintabnetqa-AMZN_2014_page_41.pdf61696_2`, `fintabnetqa-DGX_2012_page_117.pdf1355_2`, `fintabnetqa-JNPR_2007_page_187.pdf110836_0`

**OCR2 lost** `fintabnetqa-TSN_2011_page_56.pdf144711_2`, `fintabnetqa-KSU_2007_page_65.pdf27887_1`

**S wrong releases** `fintabnetqa-DGX_2012_page_117.pdf1355_2`

**A lost** `fintabnetqa-TSN_2011_page_56.pdf144711_2`, `fintabnetqa-KSU_2007_page_65.pdf27887_1`

**B lost** `fintabnetqa-TSN_2011_page_56.pdf144711_2`, `fintabnetqa-KSU_2007_page_65.pdf27887_1`

## Limits

The paired 95% percentile interval for B minus S correct yield is -2.78 to +8.70 percentage points over 13 institution domains. It uses 10,000 draws with seed 7301. Templates are shared. Leave-one-domain-out changes and illustrative zero-error upper bounds are in metrics.json.

The three wrong-notice checks use injected reads and real OCR. They are code checks only. The matching positive control guards against rejecting every notice.

Run from the repository root with the private Round 2 inputs, original worker pages, benchmark ZIP, labels, saved reads and English tessdata available.

~~~sh
python -B -m post_freeze.candidate.replay
python -B -m post_freeze.candidate.notice_tests
python -B -m post_freeze.candidate.report
python -B -m post_freeze.multilingual.eval_multilingual
python -B -m pytest -q post_freeze/candidate post_freeze/multilingual
~~~
