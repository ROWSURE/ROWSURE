# Visible cell labelling guide

Work independently from the rendered page and request. Record page hash, request ID, visible table title, row, full stacked heading path, printed raw amount, bounding box in pixels, unit, period, notes, and whether the requested cell is readable and uniquely identifiable. Include all applicable cells for a common request. Use `null` for an unreadable or missing value. Distinguish printed zero, Nil, blank and unclear. Do not compute amounts or infer eligibility.

Example 1. A fictional table prints 12,000 under Plan A and 12,000 under Plan B for seat rent per semester. The common request is answerable as 12,000. Both physical cell addresses and the shared semester basis belong in the label.

Example 2. A fictional table prints 50,500 in one category and 75,500 in another for the admission total. With no category specified, label the request ambiguous and record both rival cells. Specific Plan B is answerable as 75,500 with its heading and note.

Two independent readers label each natural page. A third person resolves disagreements against the rendered page without seeing model predictions. Log both original labels, the final adjudication and why it changed. A fluent Hindi reader checks every Hindi item. Keep gold in the researcher's own storage and separate from prediction inputs. For generator pilot pages, verify the visible render against the generator key before inference. Treat damaged or missing rows as independent pixel evidence, not a remembered value.
