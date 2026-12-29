"""The reflection step: the model reads evidence about the current prompt and writes a new prompt.

The evidence holds the claims of the summaries that the notes do not support, the core facts of the notes that the
summaries leave out, and the length and form of the summaries. No score is shown as a number. Five modes exist:
revise (the loop of this study), gradient, edit and paraphrase (ProTeGi), and gepa (GEPA). A proposed prompt is
refused when it is cut off, too short, too long, equal to an earlier prompt, or shares an 8-gram with a note.
"""
import re

import settings
from claims import windows
from postprocess import strip_thinking

REVISE_SYSTEM = ("You improve the instructions given to a clinical summarisation assistant. "
                 "You will see the current instructions and evidence from the assistant's "
                 "summaries of hospital discharge notes: claims the notes do not support and "
                 "facts from the notes the summaries left out. Write better instructions.")
GRADIENT_SYSTEM = ("You review the instructions given to a clinical summarisation assistant. You will see the "
                   "current instructions and evidence from the assistant's summaries of hospital discharge notes: "
                   "claims the notes do not support and facts from the notes the summaries left out. "
                   "Explain what is wrong with the instructions.")
GEPA_SYSTEM = ("You improve the instructions given to a clinical summarisation assistant. You will see the current "
               "instructions and, for several hospital discharge notes, the assistant's summary and the feedback it "
               "received. Write better instructions.")

PROMPT_OPEN, PROMPT_CLOSE = "<<<PROMPT>>>", "<<<END>>>"
REASONS_OPEN = "<<<REASONS>>>"
OPEN_RX = re.compile(r"<{2,4}\s*PROMPT\s*>{2,4}", re.I)
CLOSE_RX = re.compile(r"<{2,4}\s*END\s*>{2,4}", re.I)
REASONS_RX = re.compile(r"<{2,4}\s*REASONS\s*>{2,4}", re.I)
RESIDUE_RX = re.compile(r"<{2,4}\s*/?\s*(PROMPT|END)?\s*>{0,4}\s*$|^\s*<{2,4}\s*/?\s*(PROMPT|END)?\s*>{0,4}", re.I)
TOKEN_CAP = 3800


def trunc(text, n_words):
    words = (text or "").split()
    return " ".join(words[:n_words]) + (" ..." if len(words) > n_words else "")


def evidence_pack(prompt_text, scores, summaries, notes, evidence=None, core_sections=settings.CORE_SECTIONS):
    """The user turn of the revise mode. notes: {subject_id: note text}."""
    evidence = evidence or settings.EVIDENCE
    weak, seen = [], set()
    for score in scores:
        windows_of_claims = score.get("per_claim_window", [-1] * len(score["claims"]))
        for claim, support, window in zip(score["claims"], score["per_claim"], windows_of_claims):
            if support < settings.WEAK_CLAIM and claim.lower() not in seen:
                seen.add(claim.lower())
                weak.append((support, claim, score["subject_id"], window))
    weak.sort(key=lambda item: item[0])
    lines = ["CURRENT INSTRUCTIONS:", prompt_text, "",
             f"EVIDENCE FROM {len(scores)} SUMMARIES.", "",
             "A. Claims in the summaries that the notes do not support (with the closest passage of the note):"]
    for support, claim, subject_id, window in weak[:evidence["n_weak_claims"]]:
        note_windows = windows(notes[subject_id], settings.NLI_WINDOW, settings.NLI_STRIDE)
        if 0 <= window < len(note_windows):
            passage = trunc(note_windows[window], evidence["passage_words"])
        else:
            passage = "(no passage)"
        lines.append(f"- CLAIM: {trunc(claim, 30)}\n  NOTE SAYS: {passage}")
    if not weak:
        lines.append("- (none below the support threshold)")
    lines += ["", "B. Facts stated in the notes that the summaries left out:"]
    missed = []
    for score in scores:
        core = sorted((f for f in score["per_fact"] if f["section"] in core_sections), key=lambda f: f["score"])
        missed.append([f["fact"] for f in core])
    picked = []
    while len(picked) < evidence["n_missed_facts"] and any(missed):
        for facts in missed:
            if facts and len(picked) < evidence["n_missed_facts"]:
                picked.append(facts.pop(0))
    for fact in picked:
        lines.append(f"- {trunc(fact, 25)}")
    words = [row["words"] for row in summaries]
    n_cut = sum(1 for row in summaries if row["enforced"])
    n_at_cap = sum(1 for row in summaries if row["output_at_cap"])
    n_repeat = sum(1 for score in scores if score["duplicate_lines"] > settings.DUPLICATE_LINES_MAX)
    n_copy = sum(1 for score in scores if score["verbatim_overlap"] > settings.VERBATIM_OVERLAP_MAX)
    lines += ["", "C. Length and form:",
              f"- word counts {min(words)} to {max(words)} against a ceiling of {settings.WORD_CEILING}; "
              f"{n_cut} summaries were cut back to the ceiling; {n_at_cap} hit the generation limit",
              f"- {n_copy} summaries copied long passages of the note verbatim; {n_repeat} repeated their own lines", "",
              "TASK: write a complete replacement for the instructions that will make the "
              "summaries state only what the note supports and cover more of the note's facts "
              f"within the {settings.WORD_CEILING}-word ceiling. The instructions must be general, "
              "for any patient: do not mention any patient's details. HARD LIMIT: at most "
              f"{settings.PROMPT_WORD_CAP} words; aim for about {evidence['target_words']} words. Output only "
              f"the new instructions between {PROMPT_OPEN} and {PROMPT_CLOSE}."]
    return "\n".join(lines)


def parse_prompt(text):
    """The proposed prompt, and whether the model closed it with the end marker."""
    text, _ = strip_thinking(text)
    match = OPEN_RX.search(text)
    if match:
        text = text[match.end():]
    match = CLOSE_RX.search(text)
    closed = match is not None
    if closed:
        text = text[:match.start()]
    return RESIDUE_RX.sub("", text.strip()).strip(), closed


def word_ngrams(text, n):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def normalize_prompt(text):
    return " ".join((text or "").split()).strip().lower()


def refusal(text, protected_texts, closed=True, earlier=()):
    """Why a proposed prompt is refused, or an empty string when it is accepted."""
    if not closed:
        return "the instructions were cut off before the closing marker"
    if not text or len(text.split()) < 5:
        return "empty or too short"
    if normalize_prompt(text) in {normalize_prompt(e) for e in earlier}:
        return "identical to an earlier prompt of this loop"
    if OPEN_RX.search(text) or CLOSE_RX.search(text) or "<<" in text or ">>" in text:
        return "marker text left inside the instructions"
    if len(text.split()) > settings.PROMPT_WORD_CAP:
        return f"it had {len(text.split())} words and the hard limit is {settings.PROMPT_WORD_CAP} words"
    grams = word_ngrams(text, settings.LEAK_NGRAM)
    for subject_id, note in protected_texts.items():
        if grams & word_ngrams(note, settings.LEAK_NGRAM):
            return f"shares an {settings.LEAK_NGRAM}-gram with note {subject_id}"
    return ""


def tried_block(tried):
    """Earlier revisions of the same prompt that did not improve the results, so that they are not proposed again."""
    if not tried:
        return ""
    lines = ["", "D. Revisions of the current instructions that were already tried and did not improve "
             "the results (do not repeat them; write a different revision):"]
    for number, text in enumerate(tried, 1):
        lines.append(f"- TRIED REVISION {number}: {text}")
    return "\n".join(lines) + "\n"


def smaller_evidence(evidence, shrink):
    return dict(evidence, n_weak_claims=max(2, evidence["n_weak_claims"] // shrink),
                n_missed_facts=max(3, evidence["n_missed_facts"] // shrink),
                passage_words=max(15, evidence["passage_words"] // shrink))


def unit_feedback(subject_id, scores, summaries, notes, shrink=1, core_sections=settings.CORE_SECTIONS):
    """The summary of one note and its evidence, as GEPA shows them."""
    unit_scores = [s for s in scores if s["subject_id"] == subject_id]
    unit_summaries = [r for r in summaries if r["subject_id"] == subject_id]
    if not unit_scores or not unit_summaries:
        return "", ""
    evidence = dict(settings.EVIDENCE, n_weak_claims=max(2, 5 // shrink), n_missed_facts=max(3, 8 // shrink),
                    passage_words=max(15, 40 // shrink))
    pack = evidence_pack("", unit_scores, unit_summaries, notes, evidence, core_sections)
    body = pack.split("EVIDENCE FROM", 1)[1].split("\n", 1)[1] if "EVIDENCE FROM" in pack else pack
    body = body.split("\nTASK:", 1)[0].strip()
    return trunc(unit_summaries[0]["summary"], max(60, 150 // shrink)), body


def reflection_request(mode, current_text, scores, summaries, notes, extra=None, shrink=1,
                       core_sections=settings.CORE_SECTIONS):
    """The user turn of one reflection mode."""
    extra = extra or {}
    evidence = settings.EVIDENCE if shrink == 1 else smaller_evidence(settings.EVIDENCE, shrink)
    cap = settings.PROMPT_WORD_CAP
    target = settings.EVIDENCE["target_words"]
    if mode == "revise":
        return evidence_pack(current_text, scores, summaries, notes, evidence, core_sections)
    if mode == "gradient":
        pack = evidence_pack(current_text, scores, summaries, notes, evidence, core_sections).split("\nTASK:", 1)[0]
        n = int(extra.get("n", 2))
        focus = (" " + extra["focus"].strip()) if extra.get("focus") else ""
        return (pack + f"\n\nTASK: give {n} reasons why the current instructions could have produced these summaries, "
                f"one reason per line, numbered 1 to {n}, each a single sentence about the instructions and not about "
                f"any patient.{focus} Output only the reasons between {REASONS_OPEN} and {PROMPT_CLOSE}.")
    if mode == "edit":
        return (f"CURRENT INSTRUCTIONS:\n{current_text}\n\nBased on the assistant's summaries, the problem with these "
                f"instructions is that {extra['reason']}\n\nTASK: write one improved version of the instructions that fixes "
                f"this problem. The instructions must be general, for any patient. HARD LIMIT: at most {cap} "
                f"words; aim for about {target} words. Output only the new instructions between {PROMPT_OPEN} and "
                f"{PROMPT_CLOSE}.")
    if mode == "paraphrase":
        return (f"INSTRUCTIONS:\n{current_text}\n\nTASK: reword these instructions so that they keep exactly the same meaning "
                f"and the same requirements, changing only the wording and sentence structure. HARD LIMIT: at most "
                f"{cap} words. Output only the reworded instructions between {PROMPT_OPEN} and {PROMPT_CLOSE}.")
    if mode == "gepa":
        lines = [f"CURRENT INSTRUCTIONS:\n{current_text}", ""]
        for number, subject_id in enumerate(sorted({s["subject_id"] for s in scores}), 1):
            summary, feedback = unit_feedback(subject_id, scores, summaries, notes, shrink, core_sections)
            lines += [f"NOTE {number}", f"ASSISTANT RESPONSE:\n{summary}", f"FEEDBACK:\n{feedback}", ""]
        lines.append("TASK: read all the assistant responses and the corresponding feedback. Identify all niche and domain "
                     "specific factual information about the task and include it in the instructions, and identify any "
                     "generalisable strategy for writing a faithful, complete summary within the "
                     f"{settings.WORD_CEILING}-word ceiling. Write a new, complete set of instructions for the assistant "
                     "that is general, for any patient, and mentions no patient's details. HARD LIMIT: at most "
                     f"{cap} words; aim for about {target} words. Output only the new "
                     f"instructions between {PROMPT_OPEN} and {PROMPT_CLOSE}.")
        return "\n".join(lines)
    raise ValueError(f"unknown reflection mode {mode}")


def parse_reasons(text):
    text, _ = strip_thinking(text)
    match = REASONS_RX.search(text)
    if match:
        text = text[match.end():]
    match = CLOSE_RX.search(text)
    if match:
        text = text[:match.start()]
    reasons = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(\d+[.)]|[-*])\s*", "", line).strip()
        if len(line.split()) >= 4:
            reasons.append(line)
    return reasons


def system_of(mode):
    return {"gradient": GRADIENT_SYSTEM, "gepa": GEPA_SYSTEM}.get(mode, REVISE_SYSTEM)


def fitted_request(model, mode, current_text, scores, summaries, notes, extra, core_sections):
    """The request at the first size that fits the token cap (evidence halved at each step, at most eight times)."""
    shrink = 1
    while True:
        user = reflection_request(mode, current_text, scores, summaries, notes, extra, shrink, core_sections)
        if model.count_tokens(system_of(mode), user) <= TOKEN_CAP or shrink >= 8:
            return user
        shrink *= 2


def reflect(model, mode, current_text, scores, summaries, notes, protected_texts, tried=(), earlier=(), extra=None,
            core_sections=settings.CORE_SECTIONS):
    """One reflection: {"reasons": [...]} in the gradient mode, else {"prompt": text or None, "attempts": [...]}.

    model must offer generate(system, user, max_new) with greedy decoding and count_tokens(system, user).
    """
    extra = extra or {}
    system = system_of(mode)
    request = fitted_request(model, mode, current_text, scores, summaries, notes, extra, core_sections)
    if mode == "gradient":
        reasons = parse_reasons(model.generate(system, request, settings.REFLECT_MAX_NEW))
        return {"reasons": reasons[:int(extra.get("n", 2))]}
    if tried:
        request = request.replace("\nTASK: ", tried_block(tried) + "\nTASK: ")
    attempts = []
    for attempt in range(settings.REFLECT_ATTEMPTS):
        if attempt == 0:
            user = request
        elif attempts[-1]["reason"].startswith("it had") and attempts[-1]["candidate"]:
            candidate = attempts[-1]["candidate"]
            user = (f"INSTRUCTIONS:\n{candidate}\n\nThese instructions had {len(candidate.split())} "
                    f"words and the hard limit is {settings.PROMPT_WORD_CAP} words. Shorten them to at most "
                    f"{settings.EVIDENCE['target_words']} words, keeping every requirement and removing repetition and "
                    f"examples. Output only the shortened instructions between {PROMPT_OPEN} and {PROMPT_CLOSE}.")
        else:
            user = request + ("\n\nYour previous answer was refused: "
                              f"{attempts[-1]['reason']}. Write a shorter, general set of "
                              f"instructions of about {settings.EVIDENCE['target_words']} words, "
                              "and follow the format exactly.")
        candidate, closed = parse_prompt(model.generate(system, user, settings.REFLECT_MAX_NEW))
        reason = refusal(candidate, protected_texts, closed, earlier)
        attempts.append({"candidate": candidate, "reason": reason})
        if not reason:
            return {"prompt": candidate, "attempts": attempts}
    return {"prompt": None, "attempts": attempts}
