# ARIN5203 Course Project — Evidence-Aware Long-Term Memory

Hu Zhanhao and Wang Yaosheng

The paper evaluates the effect of an explicit evidence-sufficiency check after retrieval from LoCoMo conversations. The accompanying PDF contains the six-page paper. This archive provides the model responses and calculations behind its tables and figure.

| To inspect | Open |
|---|---|
| Frozen questions, contexts, conditions and run plan | `data/processed/` |
| Four formal experiment runs | `results/final-main/`, `final-controls/`, `final-retrieval/`, `final-noise/` under `results/` |
| Per-question outputs and automatic scores | `results/final-main/predictions.jsonl` and `per_question.csv` |
| Comparisons, usage and input hashes | `results/final-analysis/` |
| Confirmed review and method-level counts | `reviews/confirmed/` |
| Annotated source workbook | `reviews/ai-review/human_packets/aligned/reviewer_A_confirmed.xlsx` |
| Methods, prompts and scoring code | `memorylab/` |
| Manuscript source and style | `docs/final/` |
| Data license and source attribution | `docs/LOCOMO_LICENSE.txt` and `NOTICE.md` |

From the extracted project directory, install the locked Python environment and run the following commands. They use the archived results without a model API key.

    uv sync --locked
    uv run python scripts/analyze_experiments.py
    uv run --with openpyxl python scripts/summarize_confirmed.py
    uv run python -m unittest discover -s tests

The first script regenerates the main results, ablations and plots from the frozen predictions. The second reads the workbook, checks its opaque identifiers against the recorded outputs, and exports the 72 judgments and their counts. Each author confirmed 18 question–condition groups based on an AI-drafted review. The groups do not overlap.

To build the paper, run Tectonic on the .tex file from docs/final/ in the extracted tree. It loads the figure from results/final-analysis/. The model alias, dataset revision and embedding revision are recorded in the archived metadata.
