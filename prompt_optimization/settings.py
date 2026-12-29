"""The fixed settings of the prompt optimization study."""

WORD_CEILING = 350
PROMPT_WORD_CAP = 350
SCORER = "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli"
NLI_WINDOW = 3
NLI_STRIDE = 1
NLI_BATCH = 16
NLI_MAX_LENGTH = 512
COVERED_THRESHOLD = 0.5
WEAK_CLAIM = 0.5
VERBATIM_OVERLAP_MAX = 0.30
DUPLICATE_LINES_MAX = 0.30
LEAK_NGRAM = 8
N_ITERATIONS = 4
EVAL_BUDGET = 15
REFLECT_MAX_NEW = 900
REFLECT_ATTEMPTS = 3
OPTIMISE_SEED = 20260919
EVIDENCE = {"n_weak_claims": 10, "n_missed_facts": 15, "passage_words": 40, "target_words": 250}

CORE_SECTIONS = ["chief_complaint", "hpi", "procedures", "hospital_course", "discharge_diagnosis",
                 "discharge_medications"]
CORE_SECTIONS_WITHOUT_COURSE = [section for section in CORE_SECTIONS if section != "hospital_course"]
SEED_PROMPT = ("You are a clinical assistant. Summarize the patient note provided by the user. "
               "Keep the summary concise.")
