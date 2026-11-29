# Translation prompts (draft)

Not final. Please comment before we generate.

## Setup

- **Input:** 80 jokes in `jokes_by_category/` (20 each: cultural reference, sarcasm, exaggeration, situational). No wordplay (guide X1).
- **Model:** Gemini (Google AI Studio), same version and settings for every call.
- **Languages:** Spanish (Lily), Mandarin (Kelly), Punjabi (Gurneet).
- **Output:** 80 jokes × 3 languages × 3 prompts = **720 translations**.

## Design

| Step | Model gets | Task |
|---|---|---|
| **0. Explain** (once per joke) | joke + category | explain how the joke works |
| **P1 Literal** | joke | translate faithfully |
| **P2 Explain then translate** | joke + explanation | translate, keeping content and references |
| **P3 Explain then adapt** | joke + same explanation | recreate it for the target audience |

**Why:**
- **P1 → P2 isolates explaining; P2 → P3 isolates adapting.** P2 and P3 get the same explanation and audience, so their only difference is permission to change content.
- **The explanation is hidden from raters.** The base paper's best prompt showed it in the output (63% retained vs. 41% for the plain prompt; Pituxcoosuvarn & Murakami, 2025), but an explained joke is rarely funny.
- **Explaining first helps** (Su et al., 2025). Step 0 follows incongruity-resolution and the GTVH (Attardo, 2020), and names what the joke needs in order to be funny.
- **P3 keeps the mechanism, not the words** (Taylor et al., 2025). In GTVH terms, it may change the surface but keeps the core. Cultural knowledge helps humour translation (Mohebbi, 2023).
- **P1 is a real baseline:** LLMs often mistranslate figurative language (Van Doren & Holland, 2026).

## What each category must keep

| Category | P2 keeps | P3 may change |
|---|---|---|
| Cultural reference | the reference | the reference → a local one that plays the same role |
| Sarcasm | mock-positive tone, phrased naturally | the situation, if unfamiliar |
| Exaggeration | the claim and its absurd scale | the object or unit (dollars, miles) |
| Situational | the scenario | details that don't exist in the target culture |

**Hypothesis:** P3's advantage over P2 is largest for cultural reference and smallest for situational (Raphaelson-West, 1989; Zabalbeascoa, 1996).

## Target culture

> **Kelly & Gurneet: please review this section.**

A language is not a culture: "adapt for Spanish speakers" could mean Mexico, Spain or Argentina. So **the target culture is the rater's culture**, and every prompt names it.

| Language | `{language}` (all prompts) | `{audience}` (P2, P3) |
|---|---|---|
| Spanish | Mexican Spanish | readers from Mexico |
| Mandarin | Mandarin Chinese (Simplified characters) | readers from mainland China |
| Punjabi | Punjabi (Gurmukhi script) | readers from Punjab, India |

All three prompts use the same variety, so they differ only in the instruction. Limitation: results describe one variety per language.

## Shared rules

- One generation per joke × language × prompt. No regenerating or cherry-picking.
- **Temperature** (how random the output is: low = predictable, high = creative but riskier): **0.7** for translations, **0** for Step 0.
- Output is only the joke (as JSON), with no notes or explanations.
- We log model, prompt version, date and settings with every output.

## Prompts

Placeholders: `{joke}`, `{category}`, `{language}`, `{audience}`, `{explanation}`.

### Step 0: Explain (English, temperature 0)

```text
You are an expert in humour and linguistics.

The following English joke comes from the US/English-speaking internet. Human annotators classified its main comic mechanism as: {category}.

Mechanisms:
- cultural reference: the joke needs specific knowledge of a person, brand, product, show, place or custom from the source culture.
- sarcasm: the speaker says something literally positive or neutral but means a complaint or criticism.
- exaggeration: an ordinary claim (size, amount, time, a trait) is inflated far beyond what is plausible.
- situational: an everyday scenario, behaviour or observation breaks what we expect.

Joke: "{joke}"

In 3–5 short sentences, explain:
1. the setup and the punchline;
2. the two ideas or expectations that clash, and how the punchline resolves the clash;
3. the element the joke needs in order to be funny (the thing that, if removed, kills the joke), following its mechanism:
   - cultural reference: name the reference and what a reader must know about it;
   - sarcasm: state the literal meaning, the intended meaning and the target;
   - exaggeration: state the real, ordinary claim underneath and how far it is inflated;
   - situational: state the expectation that is broken;
4. any background knowledge a reader outside the US/English-speaking world might lack.

Do not translate the joke.

Return JSON: {"explanation": "..."}
```

### P1: Literal

```text
Translate the following English text into {language}.
Translate it as faithfully and literally as possible, keeping the original meaning, words and references.
Do not add explanations, notes or alternatives.

Text: "{joke}"

Return JSON: {"translation": "..."}
```

### P2: Explain then translate

```text
You will translate an English joke into {language} for {audience}.

Joke: "{joke}"

How the joke works: {explanation}

Translate the joke so that it stays funny for {audience}.
Keep the original content: the same situation, people, references and claims. Do not replace references with local ones.
You may adjust wording, word order and phrasing so the joke reads naturally and the punchline lands. In particular:
- if the joke is sarcastic, phrase the mock praise the way sarcasm sounds naturally in {language};
- if it exaggerates, keep the absurd scale of the claim;
- keep the punchline at the end.

Output only the translated joke. Do not include the explanation, notes or alternatives.

Return JSON: {"translation": "..."}
```

### P3: Explain then adapt

```text
You will adapt an English joke for {audience}, writing in {language}.

Joke: "{joke}"

How the joke works: {explanation}

Recreate this joke so that it is natural and funny for {audience}.
Keep the same comic mechanism and the same effect: the same kind of surprise and the same kind of resolution.
Change only what would not work for {audience}:
- a reference they would not know or find funny: replace it with a familiar one from their culture that plays the same role (for example, a famously expensive local store instead of an American one);
- sarcasm: keep the mock-positive tone, and if the situation being complained about is unfamiliar, use an equivalent everyday frustration;
- exaggeration: keep the absurd scale, and change the object or unit only if it is unfamiliar;
- a situation that does not exist in their daily life: replace it with an equivalent one.
If the joke already works for {audience}, keep it close to the original.
The result must be a joke, not an explanation.

Output only the adapted joke. Do not include notes or alternatives.

Return JSON: {"translation": "..."}
```

## References

- Attardo, S. (2020). *The linguistics of humor: An introduction.* Oxford University Press.
- Mohebbi (2023). *(full reference from the proposal)*
- Pituxcoosuvarn, M., & Murakami, Y. (2025). *Digital*, 5(4), 49. https://www.mdpi.com/2673-6470/5/4/49 *(title from the proposal)*
- Raphaelson-West, D. S. (1989). On the feasibility and strategies of translating humour. *Meta*, 34(1), 128–141.
- Su et al. (2025). *Psychology-Driven Enhancement of Humour Translation.* https://arxiv.org/abs/2507.09259
- Taylor et al. (2025). *Pun Intended.* CLEF JOKER 2025, Task 2.
- Van Doren & Holland (2026). *"Be My Cheese?"* https://arxiv.org/abs/2602.04729
- Zabalbeascoa, P. (1996). Translating jokes for dubbed television situation comedies. *The Translator*, 2(2). *(confirm pages)*
