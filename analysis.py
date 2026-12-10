import io
import json
import pandas as pd
import numpy as np
from scipy import stats
import matplotlib.pyplot as plt
import statsmodels.api as sm
import statsmodels.formula.api as smf
import matplotlib.pyplot as plt
import seaborn as sns

with open("output/keymap.json", "r", encoding="utf-8") as f:
    keymap = json.load(f)

km_df = (
    pd.DataFrame.from_dict(keymap, orient="index")
    .reset_index()
    .rename(columns={"index": "rating_id"})
)

with open("output/explanations.json", "r", encoding="utf-8") as f:
    explanations = json.load(f)


def load_rating_csv(path: str) -> pd.DataFrame:
    """Decode CSVs and strip BOMs."""
    with open(path, "rb") as fb:
        raw = fb.read().decode("utf-8", errors="replace")
    df = pd.read_csv(io.StringIO(raw))

    df.columns = [c.lstrip("\ufeff").strip() for c in df.columns]
    df["rating_id"] = df["rating_id"].astype(str).str.strip()
    return df


df = pd.concat(
    [
        load_rating_csv("rated_sheets/rating_mx.csv"),
        load_rating_csv("rated_sheets/rating_pa.csv"),
        load_rating_csv("rated_sheets/rating_zh.csv"),
    ],
    ignore_index=True,
).merge(km_df, on="rating_id", how="left")

# Convert rating columns to numeric ('NA' in cultural becomes NaN)
criteria = ["humour", "cultural", "meaning", "natural", "adaptation"]
for col in criteria + ["english_funniness"]:
    df[col] = pd.to_numeric(df[col], errors="coerce")

df["is_funnier"] = df["funnier_flag"].astype(str).str.strip().str.upper().eq("Y")
df["expl_len"] = df["joke_id"].map(lambda j: len(explanations.get(j, "")))

# accidental wordplay/idiom jokes
wordplay_ids = [
    "cultural_reference_16",  # gold digger / 1849
    "cultural_reference_08",  # feel like a million dollars
    "cultural_reference_19",  # die in tunnels
]
df["is_slip_wordplay"] = df["joke_id"].isin(wordplay_ids)

print("=== 2A. PROMPT MEANS & SDs ACROSS ALL CRITERIA ===")
print(df.groupby("prompt")[criteria].agg(["count", "mean", "std", "median"]).round(3))

print("\n=== 2B. FRIEDMAN & PAIRED WILCOXON TESTS (P1 vs P2 vs P3) ===")
for c in criteria:
    piv = (
        df.pivot_table(index=["lang", "joke_id"], columns="prompt", values=c)
        .dropna(subset=["P1", "P2", "P3"])
    )
    f_stat, f_p = stats.friedmanchisquare(piv["P1"], piv["P2"], piv["P3"])
    _, p_31 = stats.wilcoxon(piv["P3"], piv["P1"])
    _, p_21 = stats.wilcoxon(piv["P2"], piv["P1"])
    _, p_32 = stats.wilcoxon(piv["P3"], piv["P2"])
    print(
        f"{c:10s} (n={len(piv):3d}) | Friedman chi2={f_stat:6.2f} (p={f_p:.2e}) | "
        f"P3-P1={(piv['P3']-piv['P1']).mean():+.3f} (p={p_31:.2e}), "
        f"P2-P1={(piv['P2']-piv['P1']).mean():+.3f} (p={p_21:.2e}), "
        f"P3-P2={(piv['P3']-piv['P2']).mean():+.3f} (p={p_32:.2e})"
    )

print("\n=== 3A. OVERALL SCORES BY LANGUAGE ===")
print(df.groupby("lang")[criteria + ["english_funniness"]].agg(["count", "mean", "std"]).round(3))

print("\n=== 3B. PROMPT x LANGUAGE MEAN SCORES ===")
for c in criteria:
    print(f"\n-- {c} --")
    print(df.pivot_table(index="lang", columns="prompt", values=c, aggfunc="mean").round(3))

print("\n=== 4A. CATEGORY x PROMPT MEAN SCORES ===")
for c in criteria:
    print(f"\n-- {c} --")
    print(df.pivot_table(index="category", columns="prompt", values=c, aggfunc="mean").round(3))

print("\n=== 4B. PAIRED GAINS (P3 - P1) BY CATEGORY ===")
for c in ["adaptation", "humour", "meaning", "natural"]:
    piv = df.pivot_table(
        index=["lang", "joke_id", "category"], columns="prompt", values=c
    ).reset_index()
    piv["P2_minus_P1"] = piv["P2"] - piv["P1"]
    piv["P3_minus_P1"] = piv["P3"] - piv["P1"]
    print(f"\n-- {c} paired differences --")
    print(piv.groupby("category")[["P1", "P2", "P3", "P2_minus_P1", "P3_minus_P1"]].mean().round(3))

    if c in ["adaptation", "humour"]:
        cult = piv.loc[piv["category"] == "cultural_reference", "P3_minus_P1"]
        sit = piv.loc[piv["category"] == "situational", "P3_minus_P1"]
        u_stat, u_p = stats.mannwhitneyu(cult, sit, alternative="two-sided")
        print(f"Mann-Whitney U (cultural_reference vs situational P3-P1 gain): U={u_stat}, p={u_p:.3f}")

print("\n=== 5A. PROMPT MEANS EXCLUDING THE 3 SLIPPED WORDPLAY JOKES (77 JOKES) ===")
print(df[~df["is_slip_wordplay"]].groupby("prompt")[criteria].mean().round(3))

print("\n=== 5B. HIGH HUMOUR (>=4) WITH LOW MEANING (<=2) ===")
hh_lm = df[(df["humour"] >= 4) & (df["meaning"] <= 2)]
print(hh_lm[["rating_id", "lang", "prompt", "category", "humour", "meaning", "adaptation", "comments"]])

print("\n=== 5C. CORRELATION: ENGLISH FUNNINESS VS. TRANSLATED HUMOUR ===")
for lang, g in df.groupby("lang"):
    rho, p = stats.spearmanr(g["english_funniness"], g["humour"])
    print(f"{lang:6s}: Spearman rho={rho:.3f}, p={p:.2e}")

df.to_csv("merged_joke_ratings.csv", index=False)

fig, axes = plt.subplots(1, 2, figsize=(13, 5))

crit_means = df.groupby("prompt")[criteria].mean().T
crit_means.index = ["Humour", "Cultural", "Meaning", "Naturalness", "Adaptation"]
crit_means.plot(kind="bar", ax=axes[0], width=0.72, color=["#4C72B0", "#55A868", "#C44E52"])
axes[0].set_title("Mean Criterion Score by Prompt (1–5 Scale)", fontsize=12, fontweight="bold")
axes[0].set_ylabel("Mean Rating")
axes[0].set_ylim(1, 5.2)
axes[0].set_xticklabels(crit_means.index, rotation=20, ha="right")
axes[0].legend(title="Prompt")
axes[0].grid(axis="y", linestyle="--", alpha=0.4)

cat_adapt = df.pivot_table(index="category", columns="prompt", values="adaptation", aggfunc="mean")
cat_adapt.index = ["Cultural Ref.", "Exaggeration", "Sarcasm", "Situational"]
cat_adapt.plot(kind="bar", ax=axes[1], width=0.72, color=["#4C72B0", "#55A868", "#C44E52"])
axes[1].set_title("Mean Adaptation Score by Joke Category & Prompt", fontsize=12, fontweight="bold")
axes[1].set_ylabel("Mean Adaptation Score")
axes[1].set_ylim(1, 5.2)
axes[1].set_xticklabels(cat_adapt.index, rotation=20, ha="right")
axes[1].legend(title="Prompt")
axes[1].grid(axis="y", linestyle="--", alpha=0.4)

plt.tight_layout()
plt.savefig("prompt_and_category_analysis.png", dpi=150)
print("\nSaved merged_joke_ratings.csv and prompt_and_category_analysis.png")

sns.set_theme(style="whitegrid", context="notebook")
palette = sns.color_palette("Set2", n_colors=3)

melted = df.melt(
    id_vars=["rating_id", "lang", "prompt", "category", "joke_id"],
    value_vars=["humour", "cultural", "meaning", "natural", "adaptation"],
    var_name="criterion",
    value_name="score",
).dropna(subset=["score"])

crit_labels = {
    "humour": "Humour",
    "cultural": "Cultural",
    "meaning": "Meaning",
    "natural": "Naturalness",
    "adaptation": "Adaptation",
}
cat_labels = {
    "cultural_reference": "Cultural Ref.",
    "exaggeration": "Exaggeration",
    "sarcasm": "Sarcasm",
    "situational": "Situational",
}
lang_labels = {
    "es_mx": "Spanish (MX)",
    "pa": "Punjabi",
    "zh": "Mandarin",
}

melted["criterion_label"] = melted["criterion"].map(crit_labels)
melted["category_label"] = melted["category"].map(cat_labels)
melted["lang_label"] = melted["lang"].map(lang_labels)

fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))

sns.pointplot(
    data=melted,
    x="criterion_label",
    y="score",
    hue="prompt",
    hue_order=["P1", "P2", "P3"],
    dodge=0.22,
    markers=["o", "s", "^"],
    linestyles=["-", "--", "-."],
    errorbar=("ci", 95),
    palette=palette,
    ax=axes[0],
)
axes[0].set_title("Criterion Scores by Prompt (Mean & 95% CI)", fontsize=12, fontweight="bold")
axes[0].set_xlabel("")
axes[0].set_ylabel("Rating (1–5 Scale)")
axes[0].set_ylim(2.2, 5.05)
axes[0].legend(title="Prompt", frameon=True)

sns.barplot(
    data=melted[melted["criterion"] == "adaptation"],
    x="category_label",
    y="score",
    hue="prompt",
    hue_order=["P1", "P2", "P3"],
    errorbar=("ci", 95),
    palette=palette,
    ax=axes[1],
)
axes[1].set_title("Adaptation Score by Joke Category & Prompt (95% CI)", fontsize=12, fontweight="bold")
axes[1].set_xlabel("")
axes[1].set_ylabel("Adaptation Rating (1–5 Scale)")
axes[1].set_ylim(1.0, 5.15)
axes[1].legend(title="Prompt", frameon=True)

plt.tight_layout()
plt.savefig("seaborn_prompt_category_ci.png", dpi=150)

# 1. Mixed-effects models with a random intercept per joke_id
for outcome in ["humour", "adaptation", "meaning", "natural"]:
    model = smf.mixedlm(
        f"{outcome} ~ C(prompt) * C(category) + C(lang) + english_funniness",
        data=df,
        groups=df["joke_id"],
    ).fit(reml=False)
    print(f"\n=== MixedLM: {outcome} ===")
    print(model.summary().tables[1])

# 2. GEE with cluster-robust SEs by joke_id (for non-NA cultural ratings too)
sub_cult = df.dropna(subset=["cultural"]).copy()
gee_cult = smf.gee(
    "cultural ~ C(prompt) + C(lang) + english_funniness",
    groups="joke_id",
    data=sub_cult,
    cov_struct=sm.cov_struct.Exchangeable(),
).fit()
print("\n=== GEE (clustered by joke_id): cultural ===")
print(gee_cult.summary().tables[1])