# Cross-Cultural Humour Adaptation

CMPT 419 project testing how an LLM (Gemini 3.8 Flash) translates jokes into Mexican Spanish, Mandarin and Punjabi under three prompts: literal (P1), explanation + close translation (P2), and explanation + cultural adaptation (P3).

## Setup

```bash
pip install google-genai python-dotenv pandas numpy scipy statsmodels matplotlib seaborn
```

Create a `.env` file with your API key:

```
GEMINI_API_KEY=your_key_here
```

## Run

```bash
python translate.py   # 80 jokes x 3 prompts x 3 languages -> output/
python analysis.py    # reads rated_sheets/ -> merged_joke_ratings.csv and plots
```

## Contents

| Path | What it is |
|---|---|
| `Dataset/` | ColBERT dataset the jokes were sampled from |
| `jokes_by_category/` | All labelled jokes, including spares |
| `jokes_by_category_pared/` | Final 80 jokes (20 per category) used for translation |
| `prompts/` | Explanation prompt and the three translation prompts |
| `output/` | Generated explanations, translations and blank rating sheets |
| `rated_sheets/` | Completed native-speaker ratings |
| `anchor_ratings/` | Calibration ratings and anchor jokes |
