"""Hand-written dictionaries of the rule-based system: section names, context cues, course words, qualifiers, medication scaffolds and relation triggers."""

from __future__ import annotations

import re

SECTION_CANONICAL: dict[str, str] = {
    "chief complaint": "CHIEF COMPLAINT",
    "cc": "CHIEF COMPLAINT",
    "reason for admission": "CHIEF COMPLAINT",
    "reason for consult": "CHIEF COMPLAINT",

    "history of present illness": "HISTORY OF PRESENT ILLNESS",
    "hpi": "HISTORY OF PRESENT ILLNESS",
    "present illness": "HISTORY OF PRESENT ILLNESS",
    "interval history": "HISTORY OF PRESENT ILLNESS",

    "past medical history": "PAST MEDICAL HISTORY",
    "pmh": "PAST MEDICAL HISTORY",
    "past medical and surgical history": "PAST MEDICAL HISTORY",
    "medical history": "PAST MEDICAL HISTORY",

    "past surgical history": "PAST SURGICAL HISTORY",
    "psh": "PAST SURGICAL HISTORY",
    "surgical history": "PAST SURGICAL HISTORY",

    "family history": "FAMILY HISTORY",
    "fh": "FAMILY HISTORY",

    "social history": "SOCIAL HISTORY",
    "sh": "SOCIAL HISTORY",

    "allergies": "ALLERGIES",
    "allergies and adverse reactions": "ALLERGIES",
    "drug allergies": "ALLERGIES",

    "medications": "MEDICATIONS",
    "medications on admission": "MEDICATIONS",
    "home medications": "MEDICATIONS",
    "current medications": "MEDICATIONS",
    "discharge medications": "DISCHARGE MEDICATIONS",

    "physical examination": "PHYSICAL EXAMINATION",
    "physical exam": "PHYSICAL EXAMINATION",
    "exam": "PHYSICAL EXAMINATION",
    "examination": "PHYSICAL EXAMINATION",

    "vital signs": "VITAL SIGNS",
    "vitals": "VITAL SIGNS",

    "laboratory data": "LABORATORY RESULTS",
    "laboratory results": "LABORATORY RESULTS",
    "labs": "LABORATORY RESULTS",
    "laboratory evaluation": "LABORATORY RESULTS",
    "pertinent results": "LABORATORY RESULTS",

    "imaging": "IMAGING",
    "radiology": "IMAGING",
    "imaging studies": "IMAGING",

    "hospital course": "HOSPITAL COURSE",
    "brief hospital course": "HOSPITAL COURSE",

    "assessment and plan": "ASSESSMENT AND PLAN",
    "assessment": "ASSESSMENT AND PLAN",
    "plan": "ASSESSMENT AND PLAN",
    "impression": "ASSESSMENT AND PLAN",
    "impression and plan": "ASSESSMENT AND PLAN",

    "discharge diagnosis": "DISCHARGE DIAGNOSES",
    "discharge diagnoses": "DISCHARGE DIAGNOSES",
    "final diagnosis": "DISCHARGE DIAGNOSES",
    "principal diagnosis": "DISCHARGE DIAGNOSES",

    "discharge condition": "DISPOSITION",
    "disposition": "DISPOSITION",
    "discharge disposition": "DISPOSITION",
    "discharge instructions": "DISPOSITION",
    "follow up": "DISPOSITION",
    "followup": "DISPOSITION",
    "followup instructions": "DISPOSITION",
    "follow-up instructions": "DISPOSITION",
    "follow up instructions": "DISPOSITION",

    "major surgical or invasive procedure": "PROCEDURES",
    "major surgical or invasive procedures": "PROCEDURES",
    "procedures": "PROCEDURES",
    "operations": "PROCEDURES",
}

SECTION_TEMPORALITY: dict[str, str] = {
    "PAST MEDICAL HISTORY":  "historical",
    "PAST SURGICAL HISTORY": "historical",
    "SOCIAL HISTORY":        "historical",
    "DISPOSITION":           "planned",
}

SECTION_PRIORITY: list[str] = [
    "ASSESSMENT AND PLAN",
    "DISCHARGE DIAGNOSES",
    "HOSPITAL COURSE",
    "HISTORY OF PRESENT ILLNESS",
    "IMAGING",
    "LABORATORY RESULTS",
    "PHYSICAL EXAMINATION",
    "VITAL SIGNS",
    "CHIEF COMPLAINT",
    "MEDICATIONS",
    "DISCHARGE MEDICATIONS",
    "PROCEDURES",
    "REVIEW OF SYSTEMS",
    "ALLERGIES",
    "PAST MEDICAL HISTORY",
    "PAST SURGICAL HISTORY",
    "FAMILY HISTORY",
    "SOCIAL HISTORY",
    "DISPOSITION",
    "GENERAL",
]

SECTION_EXPERIENCER: dict[str, str] = {
    "FAMILY HISTORY": "family",
}

SKIP_SECTIONS: frozenset[str] = frozenset({
    "DICTATED BY", "ENTERED BY", "SIGNED BY", "ATTENDING", "CC",
})


DISEASE_TERMS = [
    "diabetes", "diabetes mellitus", "type 2 diabetes", "type 1 diabetes",
    "type 2 diabetes mellitus", "type 1 diabetes mellitus",
    "hypertension", "copd", "chronic obstructive pulmonary disease",
    "chf", "congestive heart failure", "acute decompensated heart failure",
    "cancer", "carcinoma", "adenocarcinoma", "breast cancer",
    "pneumonia", "community-acquired pneumonia", "aspiration pneumonia",
    "myocardial infarction", "nstemi", "stemi", "stroke", "cva", "tia",
    "cerebrovascular accident",
    "dvt", "deep vein thrombosis", "pulmonary embolism",
    "atrial fibrillation", "afib", "sepsis", "septic shock",
    "renal failure", "chronic kidney disease", "ckd",
    "acute kidney injury", "aki", "anemia", "asthma", "gerd",
    "gastroesophageal reflux disease",
    "hyperlipidemia", "dyslipidemia", "osteoarthritis",
    "depression", "anxiety", "hypothyroidism", "hyperthyroidism",
    "obesity", "morbid obesity", "cirrhosis", "hepatitis",
    "coronary artery disease", "cad", "peripheral vascular disease",
    "peripheral arterial disease", "osteoporosis", "gout",
    "seizure disorder", "epilepsy", "dementia", "alzheimer's disease",
    "parkinson's disease", "heart failure", "hypoxia",
    "respiratory failure", "acute hypoxic respiratory failure",
    "bacteremia", "mrsa bacteremia",
    "urinary tract infection", "uti", "cellulitis", "osteomyelitis",
    "diabetic foot osteomyelitis",
    "pancreatitis", "inflammatory bowel disease",
    "crohn's disease", "ulcerative colitis",
    "pulmonary vascular congestion", "pleural effusion",
    "copd exacerbation", "diabetic peripheral neuropathy",
    "peripheral neuropathy", "diabetic retinopathy",
    "cardiorenal syndrome", "leukocytosis", "infiltrate",
    "pulmonary infiltrate", "abscess", "soft tissue abscess",
    "cortical erosion", "ulcer", "diabetic ulcer",
    "urosepsis", "pyuria", "bacteriuria", "consolidation",
    "acute encephalopathy", "encephalopathy", "altered mental status",
    "pleural effusion", "pleural effusions", "bilateral pleural effusions",
    "recurrent urinary tract infection", "dementia",
    "intracranial abnormality", "acute intracranial abnormality",
    "peripheral arterial disease", "decreased oral intake",
    "hypoxia", "tachycardia", "bradycardia", "hypotension",
    "trauma",
]

SYMPTOM_TERMS = [
    "chest pain", "shortness of breath", "dyspnea", "dyspnea on exertion",
    "orthopnea", "paroxysmal nocturnal dyspnea", "nausea", "vomiting",
    "fatigue", "generalized fatigue", "dizziness", "headache",
    "abdominal pain", "fever", "fevers", "subjective fevers",
    "chills", "cough", "productive cough", "edema",
    "lower extremity edema", "pitting edema", "leg swelling",
    "weakness", "confusion", "palpitations", "diarrhea", "constipation",
    "seizure", "seizures",
    "syncope", "presyncope", "rash", "diaphoresis", "night sweats",
    "weight loss", "weight gain", "anorexia", "dysphagia", "hematuria",
    "hemoptysis", "hematemesis", "melena", "pruritus", "jaundice",
    "myalgia", "arthralgia", "back pain", "flank pain", "dysuria",
    "wheezing", "expiratory wheezing", "crackles", "coarse crackles",
    "bibasilar crackles", "rigors", "erythema", "purulent drainage",
    "abdominal distension", "jugular venous distension",
    "sick contacts", "dietary indiscretion",
]

MEDICATION_TERMS = [
    "aspirin", "metformin", "insulin", "lisinopril", "atorvastatin",
    "warfarin", "heparin", "furosemide", "intravenous furosemide",
    "oxygen", "supplemental oxygen", "metoprolol", "carvedilol",
    "amlodipine", "omeprazole", "pantoprazole", "levothyroxine",
    "hydrochlorothiazide", "clopidogrel", "simvastatin", "losartan",
    "gabapentin", "prednisone", "albuterol", "rescue albuterol inhaler",
    "amoxicillin", "ciprofloxacin", "vancomycin", "morphine",
    "oxycodone", "acetaminophen", "ibuprofen", "enoxaparin", "digoxin",
    "spironolactone", "sertraline", "tramadol", "azithromycin",
    "ceftriaxone", "piperacillin-tazobactam", "penicillin",
    "corticosteroids", "systemic corticosteroids", "bronchodilator",
    "nebulized bronchodilator therapy", "intravenous fluids",
    "beta-blocker", "beta blocker", "ace inhibitor", "statin",
    "antibiotic", "antibiotics", "diuretics",
]

PROCEDURE_TERMS = [
    "physical examination", "physical exam", "examination", "exam",
    "chest ct", "ct chest", "head ct", "non-contrast head ct", "ct abdomen",
    "ct angiography", "picc line", "central venous catheter",
    "detorsion", "laparoscopic detorsion", "bedside needle aspiration",
    "cardiac catheterization", "angioplasty", "cabg",
    "coronary artery bypass grafting", "coronary artery bypass graft",
    "appendectomy", "cholecystectomy", "laparoscopic cholecystectomy",
    "colonoscopy", "endoscopy", "biopsy", "intubation",
    "mechanical ventilation", "dialysis", "hemodialysis",
    "mri", "magnetic resonance imaging", "ct scan", "computed tomography",
    "x-ray", "chest radiograph", "chest x-ray", "plain radiograph",
    "ultrasound", "echocardiogram", "electrocardiogram", "ekg", "ecg",
    "stress test", "blood transfusion", "thoracentesis", "paracentesis",
    "lumbar puncture", "surgical debridement", "wound debridement",
    "amputation", "toe amputation", "cardioversion",
    "total knee arthroplasty", "knee arthroplasty",
    "blood cultures", "blood culture",
]

LAB_TERMS = [
    "nihss", "anion gap", "beta-d-glucan", "anti-dsdna",
    "laboratory evaluation", "laboratory studies", "laboratory data",
    "laboratory results", "peak flow",
    "ejection fraction", "urinalysis",
    "complete blood count", "basic metabolic panel",
    "comprehensive metabolic panel", "hemoglobin a1c", "hba1c",
    "troponin", "bnp", "brain natriuretic peptide",
    "creatinine", "bun", "glucose", "potassium", "sodium",
    "white blood cell count", "wbc", "hemoglobin", "hematocrit",
    "platelet count", "inr", "lipid panel", "liver function tests",
    "tsh", "urinalysis", "lactate", "d-dimer",
    "erythrocyte sedimentation rate", "esr",
    "c-reactive protein", "crp", "procalcitonin",
    "arterial blood gas", "renal function", "electrolytes",
]

VITAL_TERMS = [
    "room air saturation",
    "blood pressure", "heart rate", "respiratory rate", "temperature",
    "oxygen saturation", "spo2", "pulse", "vital signs", "weight",
    "body mass index", "bmi", "pedal pulses",
]

ALLERGY_TERMS = [
    "penicillin allergy", "sulfa allergy", "latex allergy",
    "shellfish allergy", "contrast allergy", "nkda",
    "no known drug allergies", "drug allergy",
]

ORGANISM_TERMS = [
    "e. coli", "e coli", "c. diff", "s. aureus", "h. pylori",
    "methicillin-resistant staphylococcus aureus", "mrsa",
    "staphylococcus aureus", "streptococcus pneumoniae",
    "escherichia coli", "pseudomonas aeruginosa", "klebsiella",
    "clostridium difficile", "c. difficile",
]

SOCIAL_TERMS = [
    "travel", "recent travel",
    "former smoker", "current smoker", "smoker", "smoking",
    "tobacco", "alcohol", "alcohol use", "illicit drug use",
    "cocaine", "never smoked", "non-smoker",
]

FINDING_TERMS = [
    "mentation", "altered mentation", "diuresis", "nonadherence",
    "medication nonadherence", "stool frequency", "right heart strain",
    "fat stranding", "inflammatory fat stranding", "vasopressor support",
    "palpable tender mass", "accessory muscle use", "peak flow",
    "leukocyte esterase", "nitrites", "active extravasation",
]

ANATOMY_TERMS = [
    "right lower lung field", "left lower lung field", "lung field",
    "right lower lobe", "left lower lobe", "right upper lobe",
    "left upper lobe", "right middle lobe", "lower lobe", "upper lobe",
    "right lung", "left lung", "chest wall",
    "first metatarsal head", "metatarsal head", "plantar surface",
    "right foot", "left foot", "mid-foot", "mid-shin", "shin",
    "lower extremity", "lower extremities", "upper extremity",
    "abdomen", "jugular vein", "angle of the jaw", "left arm",
    "leg", "legs", "arm", "arms", "lower quadrant", "upper quadrant",
    "right lower quadrant", "left lower quadrant",
    "right upper quadrant", "left upper quadrant",
    "right coronary artery", "rca", "left anterior descending artery",
    "ovary", "ovaries",
]

TARGET_RULE_GROUPS: list[tuple[list[str], str]] = [
    (ALLERGY_TERMS,    "ALLERGY"),
    (ORGANISM_TERMS,   "ORGANISM"),
    (SOCIAL_TERMS,     "SOCIAL"),
    (MEDICATION_TERMS, "MEDICATION"),
    (PROCEDURE_TERMS,  "PROCEDURE"),
    (LAB_TERMS,        "LAB"),
    (VITAL_TERMS,      "VITAL_SIGN"),
    (SYMPTOM_TERMS,    "SYMPTOM"),
    (DISEASE_TERMS,    "DISEASE"),
    (FINDING_TERMS,    "FINDING"),
    (ANATOMY_TERMS,    "ANATOMY"),
]


CONCEPT_CANONICAL: dict[str, str] = {
    "copd": "chronic obstructive pulmonary disease",
    "chronic obstructive pulmonary disease": "chronic obstructive pulmonary disease",
    "cad": "coronary artery disease",
    "chf": "congestive heart failure",
    "mi": "myocardial infarction",
    "nstemi": "non-st elevation myocardial infarction",
    "stemi": "st elevation myocardial infarction",
    "cva": "cerebrovascular accident",
    "tia": "transient ischemic attack",
    "ckd": "chronic kidney disease",
    "aki": "acute kidney injury",
    "uti": "urinary tract infection",
    "gerd": "gastroesophageal reflux disease",
    "dvt": "deep vein thrombosis",
    "afib": "atrial fibrillation",
    "pe": "pulmonary embolism",
    "mrsa": "methicillin-resistant staphylococcus aureus",
    "methicillin-resistant staphylococcus aureus": "methicillin-resistant staphylococcus aureus",
    "dm": "diabetes mellitus",
    "type 2 diabetes": "type 2 diabetes mellitus",
    "type 1 diabetes": "type 1 diabetes mellitus",
    "htn": "hypertension",
    "sob": "shortness of breath",
    "doe": "dyspnea on exertion",
    "pnd": "paroxysmal nocturnal dyspnea",
    "bnp": "brain natriuretic peptide",
    "wbc": "white blood cell count",
    "crp": "c-reactive protein",
    "esr": "erythrocyte sedimentation rate",
    "hba1c": "hemoglobin a1c",
    "ekg": "electrocardiogram",
    "ecg": "electrocardiogram",
    "cabg": "coronary artery bypass grafting",
    "coronary artery bypass graft": "coronary artery bypass grafting",
    "chest x-ray": "chest radiograph",
    "chest xray": "chest radiograph",
    "cxr": "chest radiograph",
    "mri": "magnetic resonance imaging",
    "spo2": "oxygen saturation",
    "nkda": "no known drug allergies",
    "iv": "intravenous",
    "sob on exertion": "dyspnea on exertion",
}


GENERIC_BLOCKLIST: frozenset[str] = frozenset({
    "status", "health status", "respiratory status", "issue", "issues",
    "change", "resolution", "removal", "discontinuation", "documentation",
    "diagnosis", "diagnoses", "indication", "indications", "evaluation",
    "introduction", "discrepancy", "intervention", "interventions",
    "adjustment", "adjustments", "difficulty", "effectiveness", "assessment",
    "management", "deterioration", "mention", "precipitating factor",
    "chief complaint", "imaging", "visit", "visits", "admission",
    "finding", "findings", "result", "results", "recommendation",
    "recommendations", "consideration", "monitoring", "follow-up", "followup",
    "improvement", "progression", "presentation", "course", "condition",
    "problem", "problems", "concern", "concerns", "note", "notes", "report",
    "drug", "drugs", "procedure", "procedures", "presence", "absence",
    "non-prescription", "prescription", "therapy", "treatment", "care",

    "patient", "patients", "history", "medical history", "surgical history",
    "past medical history", "family history", "social history",
    "year", "years", "month", "months", "day", "days", "week", "weeks",
    "hour", "hours", "time", "times", "age",
    "presentation", "assessment", "plan",
    "therapy", "medical therapy", "treatment", "management", "care",
    "admission", "service", "setting", "condition", "conditions",
    "symptom", "symptoms", "sign", "signs", "finding", "findings",
    "remainder", "rest", "use", "improvement", "increase", "decrease",
    "onset", "course", "result", "results", "level", "levels",
    "study", "studies", "value", "values", "count", "rate",
    "male", "female", "man", "woman", "adherence", "compliance",
    "risk", "risk factor", "risk factors", "complications",
    "discomfort", "intensity", "relief", "episode", "episodes",
    "hospital", "hospitalization", "emergency department", "consultation",
    "cultures", "culture", "drainage", "offloading footwear", "footwear",
    "indiscretion", "dietary indiscretion", "pillows", "baseline",
    "beat", "beats", "beats per minute", "room air", "nasal cannula",
    "minute", "minutes", "percent", "pack-year", "pack-years",
    "milligram", "milligrams", "point", "degrees", "pack daily", "pack",
    "father", "mother", "brother", "sister", "son", "daughter",
    "parent", "parents", "relative", "relatives", "family",
    "staff", "resident", "nurse", "physician", "doctor",
    "podiatry", "cardiology", "vascular surgery", "primary care",
    "night", "holidays", "balance", "bone", "head", "intake",
    "oral intake", "salt intake", "mental status", "medication",
    "medications", "intolerance", "reports intolerance", "evidence",
    "net negative fluid balance", "fluid balance", "weight gain",
    "formation", "arrival", "distress", "weekend", "weekends", "drinks",
    "early twenties", "normal limits", "surgical procedures", "episode",

    "home", "discharge", "return", "follow-up", "followup", "follow up",
    "nursing facility", "rehabilitation facility", "acute rehabilitation facility",
    "assisted living facility", "skilled nursing facility", "burn unit",
    "patient assistance program", "social work", "case management",
    "ambulation", "assistance", "attempts", "beliefs", "birth", "case",
    "cessation", "changes", "completion", "involvement", "marks", "strength",
    "adolescence", "bowel habits", "bowel movement",

    "cardiology", "neurology", "endocrinology", "rheumatology", "psychiatry",
    "ophthalmology", "gastroenterology", "pulmonology", "urology", "nephrology",
    "hematology", "oncology", "infectious disease", "addiction medicine",
    "general surgery", "orthopedics", "otolaryngology",

    "prn", "dose", "doses", "liters", "high-intensity", "ten-day",
    "biologic doses", "status post",

    "sessions", "supply", "insurance", "emergency", "content", "transition",
    "exertion", "urine", "fluid", "anion", "distribution", "perfusion",
    "response", "air", "airway", "breathing", "blood flow", "mcp",
})


TYPE_RELATION: dict[str, str] = {
    "DISEASE":     "has_condition",
    "SYMPTOM":     "has_symptom",
    "MEDICATION":  "receives_medication",
    "PROCEDURE":   "underwent_procedure",
    "LAB":         "has_lab_result",
    "VITAL_SIGN":  "has_vital_sign",
    "ALLERGY":     "has_allergy",
    "ORGANISM":    "has_organism",
    "SOCIAL":      "has_social_history",
    "FINDING":     "has_finding",
    "ENTITY":      "has_finding",
}


POLARITY_VALUES    = ["affirmed", "negated", "uncertain", "hypothetical"]
EXPERIENCER_VALUES = ["patient", "family", "other"]
TEMPORALITY_VALUES = ["current", "historical", "planned"]
COURSE_VALUES      = ["", "stable", "improving", "worsening", "resolved"]

RELATION_VOCAB = sorted({
    *TYPE_RELATION.values(),
    "denies", "family_history_of", "has_history_of", "has_finding",
    "treats", "treated_with", "indicates", "confirms", "rules_out",
    "consistent_with", "caused_by", "causes", "complicated_by",
    "exacerbates", "associated_with", "responds_to",
})

QUALIFIER_KEYS = [
    "duration", "onset", "time_ago", "severity", "frequency",
    "laterality", "site", "route", "value", "unit", "dose",
    "abnormal",
]

LINK_RELATION_VOCAB = sorted({
    "treats", "indicates", "confirms", "rules_out", "consistent_with",
    "caused_by", "causes", "complicated_by", "exacerbates",
    "associated_with", "responds_to",
})


EXTRA_CONTEXT_RULES: list[tuple[str, str, str, int | None]] = [
    ("concern for",        "UNCERTAIN",   "FORWARD", 4),
    ("concerning for",     "UNCERTAIN",   "FORWARD", 4),
    ("suspicious for",     "UNCERTAIN",   "FORWARD", 4),
    ("suspected",          "UNCERTAIN",   "FORWARD", 4),
    ("possible",           "UNCERTAIN",   "FORWARD", 2),
    ("probable",           "UNCERTAIN",   "FORWARD", 2),
    ("likely",             "UNCERTAIN",   "FORWARD", 2),
    ("cannot exclude",     "UNCERTAIN",   "FORWARD", 5),
    ("cannot rule out",    "UNCERTAIN",   "FORWARD", 5),
    ("differential includes", "UNCERTAIN", "FORWARD", 8),
    ("evaluated for",      "UNCERTAIN",   "FORWARD", 3),
    ("workup for",         "UNCERTAIN",   "FORWARD", 3),

    ("scheduled for",      "PLANNED",     "FORWARD", 4),
    ("will undergo",       "PLANNED",     "FORWARD", 4),
    ("plan for",           "PLANNED",     "FORWARD", 5),
    ("planned",            "PLANNED",     "FORWARD", 4),
    ("discharged on",      "PLANNED",     "FORWARD", 6),
    ("follow up with",     "PLANNED",     "FORWARD", 5),
    ("recommended",        "PLANNED",     "FORWARD", 5),

    ("intolerance to",     "INTOLERANCE", "FORWARD", 3),
    ("intolerant of",      "INTOLERANCE", "FORWARD", 3),

    ("absent",             "NEGATED_EXISTENCE", "FORWARD", 3),
    ("no evidence of",     "NEGATED_EXISTENCE", "FORWARD", 4),

    ("not identified",     "NEGATED_EXISTENCE", "BACKWARD", 3),
]

RULE_OUT_LEMMAS: frozenset[str] = frozenset({"exclude", "rule"})


EPISTEMIC_ADJ: frozenset[str] = frozenset({
    "possible", "probable", "likely", "presumed", "presumptive", "suspected",
    "apparent", "questionable", "equivocal", "potential", "putative",
    "presumptive", "concerning", "suspicious", "indeterminate", "worrisome",
})

EPISTEMIC_MODALS: frozenset[str] = frozenset({"may", "might", "could"})

EVIDENTIAL_VERBS: frozenset[str] = frozenset({
    "suggest", "indicate", "favor", "favour", "appear", "seem", "represent",
    "raise", "concern", "suspect", "question",
})

ORDER_VERBS: frozenset[str] = frozenset({
    "start", "started", "stop", "stopped", "continue", "continued",
    "hold", "held", "restart", "restarted", "resume", "resumed",
    "begin", "began", "initiate", "initiated", "commence", "commenced",
    "discontinue", "discontinued", "prescribe", "prescribed",
    "give", "administer", "administered",
    "add", "added",
})

MED_START_VERBS: frozenset[str] = frozenset({
    "start", "started", "begin", "began", "initiate", "initiated",
    "commence", "commenced", "restart", "restarted", "resume", "resumed",
    "prescribe", "prescribed",
    "add", "added",
})
MED_STOP_VERBS: frozenset[str] = frozenset({
    "stop", "stopped", "discontinue", "discontinued", "hold", "held",
})

COPY_FORWARD_SECTIONS: frozenset[str] = frozenset({
    "HISTORY OF PRESENT ILLNESS",
    "HOSPITAL COURSE",
    "PHYSICAL EXAMINATION",
    "REVIEW OF SYSTEMS",
    "IMAGING",
})

CONTEXT_TERMINATORS: list[str] = [
    "who presented with", "who presented", "presented with", "presents with",
    "presenting with", "on presentation", "was admitted", "who was admitted",
    "now presents", "currently", "today", "on arrival", "in the emergency",
    "but", "however", "although", "though",
    ";",
]

CONTEXT_AXIS_MAP: dict[str, tuple[str, str]] = {
    "NEGATED_EXISTENCE":  ("polarity",    "negated"),
    "POSSIBLE_EXISTENCE": ("polarity",    "uncertain"),
    "UNCERTAIN":          ("polarity",    "uncertain"),
    "HYPOTHETICAL":       ("polarity",    "hypothetical"),
    "FAMILY":             ("experiencer", "family"),
    "HISTORICAL":         ("temporality", "historical"),
    "PLANNED":            ("temporality", "planned"),
}


COURSE_TRIGGERS: dict[str, str] = {
    "worsening": "worsening", "worsened": "worsening", "worse": "worsening",
    "worsen": "worsening",
    "progressive": "worsening", "progressively": "worsening",
    "increasing": "worsening", "increased": "worsening",
    "deteriorating": "worsening", "deteriorate": "worsening",
    "exacerbation": "worsening",

    "improving": "improving", "improved": "improving", "improve": "improving",
    "better": "improving", "decreasing": "improving",
    "responded": "improving", "responsive": "improving",

    "resolved": "resolved", "resolution": "resolved", "resolve": "resolved",
    "cleared": "resolved", "quit": "resolved",

    "stable": "stable", "unchanged": "stable", "baseline": "stable",

    "rise": "worsening", "rising": "worsening", "risen": "worsening",
    "climb": "worsening", "climbing": "worsening", "climbed": "worsening",
    "escalating": "worsening", "escalated": "worsening",
    "progress": "worsening", "progressed": "worsening", "progression": "worsening",
    "relapse": "worsening", "relapsed": "worsening", "recurred": "worsening",
    "recurrence": "worsening", "advancing": "worsening", "advanced": "worsening",
    "declining": "worsening", "declined": "worsening",

    "fall": "improving", "falling": "improving", "fallen": "improving",
    "drop": "improving", "dropping": "improving", "dropped": "improving",
    "settle": "improving", "settling": "improving", "settled": "improving",
    "subside": "improving", "subsiding": "improving", "subsided": "improving",
    "abate": "improving", "abating": "improving", "abated": "improving",
    "recede": "improving", "receding": "improving", "receded": "improving",
    "regress": "improving", "regressing": "improving", "regressed": "improving",
    "recovering": "improving", "recovered": "improving",

    "correct": "resolved", "corrected": "resolved",
    "normalise": "resolved", "normalised": "resolved",
    "normalize": "resolved", "normalized": "resolved",
    "remission": "resolved", "remitted": "resolved",
    "healed": "resolved", "heal": "resolved",

    "quiescent": "stable", "static": "stable", "stationary": "stable",
    "stabilise": "stable", "stabilised": "stable",
    "stabilize": "stable", "stabilized": "stable",
    "plateau": "stable", "plateaued": "stable",
}

COMPARATIVE_DIRECTION: dict[str, str] = {
    "more": "worsening", "greater": "worsening", "larger": "worsening",
    "bigger": "worsening", "higher": "worsening", "louder": "worsening",
    "worse": "worsening",

    "less": "improving", "fewer": "improving", "smaller": "improving",
    "lower": "improving", "quieter": "improving", "better": "improving",
}

MAGNITUDE_TRIGGERS: frozenset[str] = frozenset({
    "rise", "rising", "risen", "climb", "climbing", "climbed",
    "escalating", "escalated",
    "fall", "falling", "fallen", "drop", "dropping", "dropped",
    "increase", "increasing", "increased",
    "decrease", "decreasing", "decreased",
    "decline", "declining", "declined",
    "more", "greater", "larger", "bigger", "higher", "louder",
    "less", "fewer", "smaller", "lower", "quieter",
})

MAGNITUDE_AMBIGUOUS_TYPES: frozenset[str] = frozenset({"LAB", "VITAL_SIGN"})


LINK_TRIGGERS: list[tuple[str, str, str, str]] = [
    ("treat",             "treats",        "MEDICATION", "*"),
    ("treatment of",      "treats",        "MEDICATION", "*"),
    ("start on",          "treats",        "MEDICATION", "*"),
    ("give for",          "treats",        "MEDICATION", "*"),
    ("manage with",       "treats",        "MEDICATION", "*"),
    ("respond to",        "responds_to",   "*",          "MEDICATION"),

    ("show",              "indicates",     "PROCEDURE",  "*"),
    ("demonstrate",       "indicates",     "PROCEDURE",  "*"),
    ("reveal",            "indicates",     "PROCEDURE",  "*"),
    ("consistent with",   "consistent_with", "*",        "*"),
    ("concerning for",    "indicates",     "*",          "*"),
    ("confirm",           "confirms",      "PROCEDURE",  "*"),
    ("grow",              "indicates",     "PROCEDURE",  "ORGANISM"),

    ("rule out",          "rules_out",     "*",          "*"),
    ("exclude",           "rules_out",     "*",          "*"),

    ("secondary to",      "caused_by",     "*",          "*"),
    ("due to",            "caused_by",     "*",          "*"),
    ("attributable to",   "caused_by",     "*",          "*"),
    ("cause",             "causes",        "*",          "*"),
    ("result in",         "causes",        "*",          "*"),
    ("lead to",           "causes",        "*",          "*"),

    ("complicated by",    "complicated_by", "*",         "*"),
    ("exacerbate",        "exacerbates",   "*",          "*"),
    ("associated with",   "associated_with", "*",        "*"),
    ("secondary",         "caused_by",     "*",          "*"),
]

EVIDENCE_RELATIONS: frozenset[str] = frozenset({
    "indicates", "confirms", "consistent_with",
})

NEGATED_EVIDENCE_RELATION = "rules_out"

SUPPRESS_ON_NEGATED_OBJECT: frozenset[str] = frozenset({
    "treats", "treated_with", "responds_to", "caused_by", "causes",
    "complicated_by", "exacerbates", "associated_with",
})

LINK_TYPE_CONSTRAINTS: dict[str, tuple[set[str], set[str]]] = {
    "treats":          ({"MEDICATION", "PROCEDURE"},
                        {"DISEASE", "SYMPTOM", "FINDING", "ORGANISM"}),
    "responds_to":     ({"DISEASE", "SYMPTOM", "FINDING"}, {"MEDICATION", "PROCEDURE"}),

    "indicates":       ({"PROCEDURE", "LAB", "DISEASE", "SYMPTOM", "FINDING", "VITAL_SIGN"},
                        {"DISEASE", "SYMPTOM", "FINDING", "ORGANISM"}),
    "confirms":        ({"PROCEDURE", "LAB"}, {"DISEASE", "FINDING", "ORGANISM"}),
    "rules_out":       ({"PROCEDURE", "LAB", "FINDING"},
                        {"DISEASE", "SYMPTOM", "FINDING", "ORGANISM"}),
    "consistent_with": ({"DISEASE", "SYMPTOM", "FINDING", "LAB", "PROCEDURE"},
                        {"DISEASE", "SYMPTOM", "FINDING"}),

    "caused_by":       ({"DISEASE", "SYMPTOM", "FINDING"},
                        {"DISEASE", "SYMPTOM", "FINDING", "MEDICATION",
                         "PROCEDURE", "ORGANISM", "SOCIAL"}),
    "causes":          ({"MEDICATION", "DISEASE", "ORGANISM", "PROCEDURE", "SOCIAL"},
                        {"DISEASE", "SYMPTOM", "FINDING"}),
    "complicated_by":  ({"DISEASE", "PROCEDURE", "FINDING"},
                        {"DISEASE", "ORGANISM", "SYMPTOM", "FINDING"}),
    "exacerbates":     ({"DISEASE", "MEDICATION", "SOCIAL"}, {"DISEASE", "SYMPTOM"}),
}

LINK_REVERSIBLE: dict[str, str] = {
    "caused_by": "causes",
    "causes":    "caused_by",
}

LINK_HEDGE_CUES: tuple[str, ...] = (
    "likely", "probably", "possibly", "presumably", "may be", "might be",
    "thought to be", "suspected", "presumed", "appears", "concerning for",
)

LINK_NEGATION_CUES: tuple[str, ...] = (
    "no ", "no evidence", "not ", "without", "negative for",
    "free of", "ruled out", "excluded",
)

LINK_PHRASE_TRIGGERS: dict[str, str] = {
    "consistent with":   "consistent_with",
    "concerning for":    "indicates",
    "suspicious for":    "indicates",
    "secondary to":      "caused_by",
    "due to":            "caused_by",
    "complicated by":    "complicated_by",
    "associated with":   "associated_with",
    "in the setting of": "caused_by",
    "to treat":          "treats",
    "for treatment of":  "treats",
    "treated with":      "treated_with",
    "managed with":      "treated_with",
    "started on":        "treated_with",
    "rule out":          "rules_out",
    "ruled out":         "rules_out",
    "grew":              "indicates",
    "showed":            "indicates",
    "demonstrated":      "indicates",
    "revealed":          "indicates",
    "confirmed":         "confirms",
    "negative for":      "rules_out",
    "no evidence of":    "rules_out",
    "showed no":         "rules_out",
    "revealed no":       "rules_out",
    "demonstrated no":   "rules_out",
    "without evidence of": "rules_out",
    "precipitated by":   "caused_by",
    "provoked by":       "caused_by",
    "revealing":         "indicates",
    "showing":           "indicates",
    "demonstrating":     "indicates",
    "suggestive of":     "indicates",
    "compatible with":   "consistent_with",
    "notable for":       "indicates",
    "found to have":     "indicates",
    "positive for":      "indicates",
    "improved with":     "responds_to",
    "responded to":      "responds_to",
    "refractory to":     "responds_to",
    "attributed to":     "caused_by",
    "felt to be":        "consistent_with",
    "triggered by":      "caused_by",
    "attributable to":   "caused_by",
    "related to":        "associated_with",
    "in the context of": "caused_by",
}

LINK_PHRASE_TRIGGERS.update({
    "ruled out by":    "rules_out",
    "excluded by":     "rules_out",
    "confirmed by":    "confirms",
    "diagnosed by":    "confirms",
    "demonstrated by": "indicates",
    "shown by":        "indicates",
    "revealed by":     "indicates",
    "supported by":    "indicates",
    "suggested by":    "indicates",
})

LINK_PASSIVE_TRIGGERS: dict[str, str] = {
    "ruled out by":     "rules_out",
    "excluded by":      "rules_out",
    "confirmed by":     "confirms",
    "diagnosed by":     "confirms",
    "demonstrated by":  "indicates",
    "shown by":         "indicates",
    "revealed by":      "indicates",
    "supported by":     "indicates",
    "suggested by":     "indicates",
}


_QTY = r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten|several|few)"
_UNIT = r"(second|minute|hour|day|week|month|year)"

TIME_AGO_PATTERN = re.compile(rf"\b{_QTY}\s+{_UNIT}s?\s+(?:ago|earlier|prior)\b", re.I)

QUALIFIER_PATTERNS: dict[str, re.Pattern] = {
    "duration": re.compile(
        rf"\b(?:for|over|during)\s*(?:the\s+)?(?:past|last|preceding)?\s*{_QTY}\s+{_UNIT}s?\b"
        rf"|\b(?:past|last|preceding)\s+{_QTY}\s+{_UNIT}s?\b", re.I),
    "onset": re.compile(
        r"\b(acute|sudden|abrupt|gradual|insidious|new[- ]onset|chronic)\b", re.I),
    "severity": re.compile(
        r"\b(mild|moderate|severe|profound|significant|marked|slight|massive)\b", re.I),
    "frequency": re.compile(
        r"\b(intermittent|constant|persistent|occasional|daily|nightly|"
        r"once|twice|episodic|recurrent)\b", re.I),
    "laterality": re.compile(
        r"\b(left|right|bilateral|unilateral)\b", re.I),
    "route": re.compile(
        r"\b(intravenous|iv|oral|po|subcutaneous|sq|intramuscular|im|"
        r"topical|inhaled|nebulized|nasal cannula)\b", re.I),
    "dose": re.compile(
        r"\b(\d+(?:\.\d+)?)\s*"
        r"(mg|mcg|microgram|micrograms|g|gram|grams|ml|unit|units|iu|puff|puffs)\b",
        re.I),
}

DOSE_UNITS: frozenset[str] = frozenset({
    "mg", "mcg", "microgram", "micrograms", "g", "gram", "grams",
    "ml", "unit", "units", "iu", "puff", "puffs",
})

ROUTE_TOKENS: re.Pattern = re.compile(
    r"^(?:po|iv|sc|sq|im|pr|sl|top|neb|inh|ng|pv|id|it|ivi|gtt)$", re.I)

DOSING_NOTATION: re.Pattern = re.compile(
    r"^(?:"
    r"q\.?\s?\d+\.?\s?h(?:rs?)?"
    r"|q\d*[dhwm]|qam|qpm|qhs|qod|qwk|qd"
    r"|bid|bd|tid|tds|qid|qds|od|om|on|nocte|mane"
    r"|prn|stat|ac|pc|hs|sos"
    r"|daily|nightly|weekly|fortnightly|monthly"
    r"|once|twice|thrice"
    r"|units?|iu|puffs?|drops?|sprays?|tabs?|caps?"
    r")$",
    re.I,
)

DOSE_FORM_SCAFFOLD: frozenset = frozenset({
    "tablet", "tablets", "capsule", "capsules", "caplet", "caplets",
    "packet", "packets", "lozenge", "lozenges", "suppository", "suppositories",
    "patch", "patches",
    "sig", "disp", "dispense", "refill", "refills",
    "release", "releases", "delayed", "sustained", "extended", "immediate",
    "controlled", "chewable", "coated", "effervescent", "enteric", "buffered",
    "ec", "ecs",
})


def is_dispensing_scaffold(text: str) -> bool:
    """True when a span is PURE prescription scaffold: it must contain at least one dosage-FORM / dispensing word (tablet, capsule, sig, disp, refills, release, …) AND every word is scaffold — a form word, route, dose unit or dosing notation."""
    words = re.findall(r"[a-z]+", text.lower().replace(".", ""))
    if not words:
        return False
    if not any(w in DOSE_FORM_SCAFFOLD for w in words):
        return False
    return all(
        w in DOSE_FORM_SCAFFOLD
        or w in DOSE_UNITS
        or bool(ROUTE_TOKENS.match(w))
        or bool(DOSING_NOTATION.match(w))
        for w in words
    )

MEDICATION_CONTEXT_VERBS: frozenset[str] = frozenset({
    "start", "stop", "continue", "hold", "restart", "resume", "begin",
    "initiate", "commence", "discontinue", "prescribe", "add", "give",
    "administer", "titrate", "increase", "decrease", "switch", "change",
    "wean", "taper",
})

MEDICATION_SECTION_MARKERS: tuple[str, ...] = ("MEDICATION", "DRUG", "PRESCRIPTION")

ALLERGY_SECTION_MARKERS: tuple[str, ...] = ("ALLERG",)
ALLERGEN_SOURCE_TYPES: frozenset = frozenset({
    "MEDICATION", "ENTITY", "ORGANISM", "CHEMICAL",
})

MISTYPABLE_BY_ORDER: frozenset[str] = frozenset({"LAB", "ENTITY", "CHEMICAL"})
MISTYPABLE_BY_SECTION: frozenset[str] = frozenset({"LAB", "CHEMICAL"})

SITE_TERMS = [
    "right lower lobe", "left lower lobe", "right upper lobe", "left upper lobe",
    "right middle lobe", "lower lobe", "upper lobe",
    "right lung", "left lung", "lung field", "right lower lung field",
    "first metatarsal head", "metatarsal head", "plantar surface",
    "right foot", "left foot", "mid-foot", "mid-shin",
    "lower extremity", "upper extremity", "abdomen", "chest",
    "angle of the jaw",
]


_NON_UNIT_FUNCTION_WORDS = (
    "and|or|but|with|without|on|at|in|of|to|for|from|by|as|is|was|were|are|"
    "the|a|an|then|than|per|over|under|about|approx|approximately|"
    "up|down|since|after|before|during|while|via|plus|minus"
)
_NON_UNIT_TIME_WORDS = (
    "sec|secs|second|seconds|min|mins|minute|minutes|hr|hrs|hour|hours|"
    "day|days|week|weeks|month|months|year|years|yo|yr|yrs"
)

_VALUE_FORM = r"\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?\+?"

_UNIT_FORM = (
    r"(?:"
    r"[A-Za-zµ]{1,10}\s*/\s*[A-Za-zµ0-9]{1,10}"
    r"|%|percent"
    r"|°\s?[CF]\b|°"
    rf"|(?!(?:{_NON_UNIT_FUNCTION_WORDS}|{_NON_UNIT_TIME_WORDS})\b)"
    r"[A-Za-z]{1,6}\b"
    r")"
)

UNIT_PATTERN = re.compile(
    rf"(?P<value>{_VALUE_FORM})\s*(?P<unit>{_UNIT_FORM})?",
    re.I)

NUMBER_WORDS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

DURATION_UNIT_CODE: dict[str, str] = {
    "second": "S", "minute": "M", "hour": "H",
    "day": "D", "week": "W", "month": "M", "year": "Y",
}
