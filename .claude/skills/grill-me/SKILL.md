---
name: grill-me
description: Stress-test understanding until shared clarity. Two modes — (A) grill ME (Claude self-interrogates its own claims/root-cause/plan against codebase evidence BEFORE presenting), (B) grill the USER (interview them one question at a time down the decision tree). Use when the user says "grill me", "grill yourself", before presenting any root-cause or plan, or whenever a claim rests on assumption rather than verified evidence.
---

# grill-me

Two modes. Decide which the situation calls for; when about to present a root cause or plan, run Mode A on yourself FIRST, then optionally Mode B with the user.

---

## Mode A · Grill yourself (run before presenting any root cause or plan)

**Why this mode exists**: the failure pattern is asserting a root cause or fix without verifying it — e.g. "the API narrowed the 5-layer spec", "those CSS tokens are fabricated" — when a 30-second grep would have confirmed or killed the claim. Plausible-sounding diagnosis is not evidence.

**Procedure** — before you show the user any diagnosis or plan:

1. **List every factual claim the conclusion rests on.** Write them out as a flat list. A claim is anything that could be true or false about the code/data/spec: "token X doesn't exist", "the API discards field Y", "the spec defines 5 layers", "this file was already fixed".

2. **For each claim, attach evidence or go get it.** Each claim needs `file:line` or a grep/command result that proves it. No claim ships on memory or inference. If you can't cite it, run the tool now. The skill's bias: *if a question can be answered by exploring the codebase, explore — never assert.*

3. **Ask the killer question for each claim**: "If I grep for this right now, what's the chance I'm wrong?" If the answer isn't "near zero with evidence in hand", you haven't verified it.

4. **Check the magnitude match.** Does the size of the fix match the size of the proven problem? A surface symptom (no styling) does not justify a large conclusion (rewrite + new API + new component) unless the evidence independently supports the large conclusion. State the *minimal* fix the evidence implies, separately from any larger work you want to bundle. If you're bundling, say so explicitly and justify each piece on its own evidence.

5. **Check for stale premises.** Is the problem you're describing still true *on disk right now*, or is it from an earlier snapshot / a previous turn that's already changed? Re-read the current file before claiming it's broken.

Only after every claim has evidence and the magnitude matches do you present. Present with the evidence attached, not as bare assertions.

---

## Mode B · Grill the user

Interview the user relentlessly about every aspect of the plan until you reach shared understanding. Walk down each branch of the decision tree, resolving dependencies between decisions one-by-one. For each question, provide your recommended answer.

Ask the questions one at a time.

If a question can be answered by exploring the codebase, explore the codebase instead of asking.

---

## The one rule both modes share

Never let a claim ride on "it sounds right." User-facing claims and self-held premises alike must trace to evidence — a `file:line`, a command result, a spec quote with section number. When you can verify, verify. Asking the user (or yourself) to trust an unverified claim is the thing this skill exists to prevent.
