# RowSure+N, post-freeze candidate

The check can only veto an existing acceptance. It looks for every requested academic-year range and distinctive title word in the OCR text. Whole-page matching still permits a page mentioning both groups or years.

The [saved-decision check](results.json) lost zero of 35 pilot, eight calibration and 95 synthetic acceptances. This is a regression check. The two synthetic examples use an injected structured reader and real local OCR. Frozen S accepted 12,000 in both. The candidate returned REVIEW with NOTICE_NOT_CONFIRMED in both. The images show a [different hostel](caption.png) and [different academic year](year.png).
