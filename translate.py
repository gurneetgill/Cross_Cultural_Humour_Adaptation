import json
import glob
import os
import time
import random
import csv
from pathlib import Path
from collections import Counter

from google import genai
from google.genai import types

from dotenv import load_dotenv
load_dotenv()

MODEL = "gemini-3.8-flash"
API_KEY = os.environ.get("GEMINI_API_KEY")
if not API_KEY:
    raise SystemExit("Set GEMINI_API_KEY environment variable first.")

DATA_GLOB   = "jokes_by_category_pared/*.jsonl"
OUTPUT_DIR  = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)

META_PATH      = OUTPUT_DIR / "metadata.jsonl"
EXPL_CACHE     = OUTPUT_DIR / "explanations.json"
KEYMAP_PATH    = OUTPUT_DIR / "keymap.json"
ERRORS_PATH    = OUTPUT_DIR / "errors.jsonl"
USAGE_PATH     = OUTPUT_DIR / "usage.json"
COVERAGE_PATH  = OUTPUT_DIR / "coverage_report.txt"
SHEET_PATHS = {
    "es_mx": OUTPUT_DIR / "rating_es_mx.csv",
    "zh": OUTPUT_DIR / "rating_zh.csv",
    "pa": OUTPUT_DIR / "rating_pa.csv",
}

RANDOM_SEED        = 42
MAX_OUTPUT_TOKENS  = 1024       

GEN_CONFIG = types.GenerateContentConfig(
    top_p=0.95,
    top_k=40,
    max_output_tokens=MAX_OUTPUT_TOKENS,
    thinking_config=types.ThinkingConfig(thinking_level="low"),
)


PROMPT_EXPLAIN = (
    "Explain in two sentences why the following English joke is funny. "
    "Identify its topic, the expectation the setup creates, and how the "
    "punchline breaks that expectation. Do not translate it.\n\n"
    "Joke:\n{joke}"
)

PROMPT_P1 = (
    "You are a professional translator. " 
    "Translate the following English joke into {lang}. "
    "Keep the translation as close as possible to the original English wording and structure. "
    "Do not adapt cultural references; translate them literally. "
    "Output only the translated joke, nothing else.\n\n"
    "Joke:\n{joke}"
)

PROMPT_P2 = (
    "You are a professional translator. " 
    "Here is an English joke and an explanation of why it is funny.\n\n"
    "Joke:\n{joke}\n\n"
    "Explanation:\n{explanation}\n\n"
    "Using this understanding, translate the joke into {lang}. "
    "Keep the translation as close as possible to the original English wording and structure. " 
    "Output only the translated joke, nothing else."
)

PROMPT_P3 = (
    "You are a professional translator. " 
    "Here is an English joke and an explanation of why it is funny.\n\n"
    "Joke:\n{joke}\n\n"
    "Explanation:\n{explanation}\n\n"
    "Using this understanding, translate the joke into {lang}. "
    "As you translate, culturally adapt the joke so that it lands naturally for a native {lang} speaker. " "You may creatively modify the wording, and replace culture-specific references, idioms, or formats "
    "with familiar equivalents, while preserving the comedic effect: the same kind of setup and the same kind of punchline. "
    "Output only the translated joke, nothing else."
)

PROMPTS = {"P1": PROMPT_P1, "P2": PROMPT_P2, "P3": PROMPT_P3}
LANGS   = {"es_mx": "Mexican Spanish", "zh": "Mandarin Chinese", "pa": "Punjabi"}

usage_totals = {"input": 0, "output": 0, "calls": 0, "thoughts": 0}

def record_usage(resp):
    """Accumulate token usage from a GenerateContentResponse, if available."""
    try:
        um = resp.usage_metadata
        if um:
            usage_totals["input"]  += getattr(um, "prompt_token_count", 0) or 0
            usage_totals["output"] += getattr(um, "candidates_token_count", 0) or 0
            usage_totals["calls"]  += 1
            usage_totals["thoughts"] += getattr(um, "thoughts_token_count", 0) or 0
    except Exception:
        pass

def load_jokes():
    jokes = []
    for fp in sorted(glob.glob(DATA_GLOB)):
        with open(fp, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    jokes.append(json.loads(line))
    print(f"[load] {len(jokes)} jokes from {len(glob.glob(DATA_GLOB))} files")
    if len(jokes) != 80:
        print(f"[warn] expected 80 jokes, found {len(jokes)}")
    return jokes

def load_explanation_cache():
    if EXPL_CACHE.exists():
        with open(EXPL_CACHE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_explanation_cache(cache):
    with open(EXPL_CACHE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

def generate_explanations(client, jokes, cache):
    todo = [j for j in jokes if not cache.get(j["id"], "").strip()]
    print(f"[explain] {len(todo)} to generate, {len(jokes)-len(todo)} cached")
    for i, joke in enumerate(todo, 1):
        prompt = PROMPT_EXPLAIN.format(joke=joke["text"])
        try:
            cache[joke["id"]] = call(client, prompt)
        except Exception as e:
            print(f"[explain error] {joke['id']}: {e}")
            continue
        if i % 20 == 0:
            save_explanation_cache(cache)
    save_explanation_cache(cache)
    return cache

def load_existing_results():
    """Load metadata.jsonl if it exists, return dict key -> row."""
    if not META_PATH.exists():
        return {}
    existing = {}
    with open(META_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                if r["translation"].strip():
                    existing[r["key"]] = r
    return existing

def save_results(results):
    with open(META_PATH, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

def append_result(row):
    with open(META_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

def call(client, prompt, tries=5):
    for a in range(tries):
        try:
            resp = client.models.generate_content(
                model=MODEL, contents=prompt, config=GEN_CONFIG,
            )
            record_usage(resp)
            cand = resp.candidates[0] if resp.candidates else None
            if resp.text and cand and str(cand.finish_reason).endswith("STOP"):
                return resp.text.strip()
            raise RuntimeError(f"bad finish: {cand.finish_reason if cand else 'no candidates'}")
        except Exception as e:
            if a == tries - 1:
                raise
            time.sleep(2 ** a)

def generate(client, jokes, explanations, existing):
    results, errors = [], []
    done = 0
    skipped = 0

    for joke in jokes:
        expl = explanations.get(joke["id"], "")
        if not expl.strip():
            print(f"[skip] {joke['id']}: no explanation") 
            continue
        for p_name, p_template in PROMPTS.items():
            for lang_code, lang_name in LANGS.items():
                key = f"{joke['id']}__{p_name}__{lang_code}"

                if key in existing:
                    results.append(existing[key])
                    skipped += 1
                    continue

                prompt_text = p_template.format(
                    lang=lang_name, joke=joke["text"], explanation=expl,
                )
                try:
                    translation = call(client, prompt_text)
                except Exception as e:
                    errors.append({"key": key, "error": str(e)})
                    print(f"[error] {key}: {e}")
                    continue
                row = {
                    "key": key,
                    "joke_id": joke["id"],
                    "category": joke["category"],
                    "prompt": p_name,
                    "lang": lang_code,
                    "original_text": joke["text"],
                    "key_element": joke.get("key_element"),
                    "explanation": expl,
                    "translation": translation,
                }
                results.append(row)
                append_result(row)
                done += 1
    if errors:
        with open(ERRORS_PATH, "w", encoding="utf-8") as f:
            for e in errors:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(f"[gen] {done} new + {skipped} cached = {len(results)} rows -> {META_PATH}")
    return results

def repair_adjacent(rows):
    for i in range(1, len(rows)):
        if rows[i]["joke_id"] == rows[i - 1]["joke_id"]:
            for j in range(i + 1, len(rows)):
                if rows[j]["joke_id"] != rows[i - 1]["joke_id"]:
                    rows[i], rows[j] = rows[j], rows[i]
                    break

def build_blinded_sheets(results):
    random.seed(RANDOM_SEED)
    keymap = {}
    for lang_code, path in SHEET_PATHS.items():
        rows = [r for r in results if r["lang"] == lang_code]
        assert len(rows) == 240, f"{lang_code}: expected 240, got {len(rows)}"
        random.shuffle(rows)
        repair_adjacent(rows)
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["rating_id", "original_text", "translation"])
            for i, r in enumerate(rows, 1):
                rid = f"{lang_code.upper()}_T{i:04d}"
                w.writerow([rid, r["original_text"], r["translation"]])
                keymap[rid] = {
                    "key": r["key"], "joke_id": r["joke_id"],
                    "prompt": r["prompt"], "lang": r["lang"],
                    "category": r["category"],
                }
        print(f"[sheet] {lang_code}: {len(rows)} rows -> {path}")
    with open(KEYMAP_PATH, "w", encoding="utf-8") as f:
        json.dump(keymap, f, ensure_ascii=False, indent=2)
    print(f"[keymap] {len(keymap)} entries -> {KEYMAP_PATH}")

def coverage_check(results, jokes):
    lines, ok = [], True
    expected = {f"{j['id']}__{p}__{l}" for j in jokes for p in PROMPTS for l in LANGS}
    got = {r["key"] for r in results}
    missing = expected - got
    extra   = got - expected
    dupes   = [k for k, c in Counter(r["key"] for r in results).items() if c > 1]
    empties = [r["key"] for r in results if not r["translation"].strip()]
    no_expl = [r["joke_id"] for r in results if not r["explanation"].strip()]

    lines.append(f"Expected rows:    {len(expected)}")
    lines.append(f"Got rows:         {len(results)}")
    lines.append(f"Missing keys:     {len(missing)}")
    lines.append(f"Extra keys:       {len(extra)}")
    lines.append(f"Duplicate keys:   {len(dupes)}")
    lines.append(f"Empty translations: {len(empties)}")
    lines.append(f"Jokes with empty explanation: {len(set(no_expl))}")

    lines.append("\nPer (lang, prompt) counts:")
    cell = Counter((r["lang"], r["prompt"]) for r in results)
    for lang in LANGS:
        for p in PROMPTS:
            n = cell.get((lang, p), 0)
            flag = "" if n == 80 else "  <-- WRONG"
            lines.append(f"  {lang} / {p}: {n}{flag}")
            if n != 80:
                ok = False

    if missing or extra or dupes or empties or no_expl:
        ok = False
    lines.append("\nRESULT: " + ("PASS" if ok else "NEEDS REVIEW"))
    report = "\n".join(lines)
    COVERAGE_PATH.write_text(report, encoding="utf-8")
    print("\n" + report)
    return ok

def main():
    t0 = time.time()
    client = genai.Client(api_key=API_KEY)

    jokes        = load_jokes()
    expl_cache   = load_explanation_cache()
    expl_cache   = generate_explanations(client, jokes, expl_cache)
    existing     = load_existing_results()
    results      = generate(client, jokes, expl_cache, existing)
    if coverage_check(results, jokes):
        build_blinded_sheets(results)
    else:
        print("Coverage failed; see output/coverage_report.txt and errors.jsonl. Rerun to retry missing rows.")

    with open(USAGE_PATH, "w", encoding="utf-8") as f:
        json.dump(usage_totals, f, indent=2)
    print(f"\n[usage] {usage_totals}")
    print(f"[time] {time.time()-t0:.1f}s")
    print(f"\nOutputs in {OUTPUT_DIR}/")

if __name__ == "__main__":
    main()