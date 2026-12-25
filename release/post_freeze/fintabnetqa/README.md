# FinTabNetQA | Post-freeze benchmark

See the [pre-run selection, scoring and attribution](prerun.md). The TableVQA-Bench annotations are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This subset adds predictions and literal-value scores. Upstream images and reference HTML stay private.

Run `python -B scripts/reproduce.py --benchmark` to check the saved outcomes against the preregistered IDs and metrics. The private scorer requires the original worker and labels. The single S error on DGX_2012_page_117.pdf1355_2 omitted the dollar sign from 720,894. The frozen scorer distinguishes currency. A second human review is pending.
