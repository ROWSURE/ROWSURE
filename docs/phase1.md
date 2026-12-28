# OCR and model qualification | Phase 1

The initial integration test used eight fictional requests. Five answers were correct, two required review and one confirmed absence. These checks exercise the [record schemas](../schemas/) and decision rules. The [evaluation results](README.md) cover model accuracy separately.

## OCR qualification

The identical 130 fictional cell images were scored on Windows and Linux. The 100 numeric cells included Indian grouping, currency symbols, and slash-dash endings. Thirty headings included 20 Hindi strings. Both runs gave the same counts.

| Engine | Correct amounts | Wrong valid amounts | Exact clean Hindi headings |
|---|---:|---:|---:|
| RapidOCR + ONNX Runtime | 83/100 | 0/100 | 0/10 |
| Tesseract + tesserocr | 87/100 | 8/100 | 10/10 |

The project selected Tesseract for heading recognition. Its eight wrong numeric readings illustrate why an OCR amount needs independent verification. The test used known cell crops.

## GPU qualification

The [qualification notebook](../kaggle/phase1.ipynb) tested both Tesla T4 GPUs. The official helper and adapter produced identical chat text, input token IDs, pixel tensor shape, output token IDs and raw response.

### Six-page profile

Each mode generated six responses on the same six fictional fee pages. Medians include the generation call and synchronization; token throughput depends on output length.

| Mode | Calls | Input / output tokens per call | Median seconds | Median tokens/s | Cap hits | Peak allocated memory, GPU 0 / 1 (GiB) |
|---|---:|---:|---:|---:|---:|---:|
| B0 direct | 6 | 1,982 / 3 | 2.61 | 1.15 | 0 | 7.58 / 8.52 |
| B1 compact structured profile | 6 | 2,003 / 96 | 9.60 | 10.00 | 0 | 7.60 / 8.52 |

Both modes copied all six amounts. The abbreviated structured prompt returned a null status on all six calls, so the strict parser rejected them. The [initial pilot](phase2.md) used the full JSON prompt.

### Stress qualification

| Case | Observed result |
|---|---|
| Leading zero | Copied `00120` literally |
| Blank image | Explicitly stated that the table and amount were unreadable |
| Forced one-token cutoff | Partial `120`, `TOKEN_CAP` fault |
| Largest image (12 MP) | Copied `12000`, no generation fault |
| Changed crop | Copied `12000`, no generation fault |
| Normal | Copied `12000`, no generation fault |

All six records were retained. An apparent amount from the cropped image still requires independent scope and evidence checks in the full pipeline.
