"""The shared data types of the rule-based system and the normalization of concept names."""

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Literal, Optional, List
import re


RelationCategory = Literal[
    "SYMPTOM",
    "CHRONIC_CONDITION",
    "ACUTE_FINDING",
    "NEGATED",
    "TREATMENT",
    "LAB_VALUE",
    "VITAL_SIGN",
    "PROCEDURE",
    "ALLERGY",
    "SOCIAL_HISTORY",
    "DISPOSITION",
]

ClinicalModality = Literal[
    "AFFIRMED",
    "NEGATED",
    "RESOLVED",
    "WORSENING",
    "IMPROVING",
    "UNCERTAIN",
    "CHRONIC",
    "NEW_ONSET",
    "HISTORICAL",
    "CONDITIONAL",
]


@dataclass
class ClinicalTriple:
    """Atomic unit of clinical knowledge extracted from a MIMIC HPI/PMH note."""
    subject    : str
    object     : str
    relation   : str
    category   : RelationCategory  = "ACUTE_FINDING"
    sentence   : str               = ""
    confidence : float             = 1.0
    subject_id : Optional[str]     = None
    hadm_id    : Optional[str]     = None
    section    : str               = "GENERAL"
    modality   : ClinicalModality  = "AFFIRMED"
    suggestion : Optional[str]     = None

    def to_dict(self) -> dict:
        """Serialization helper for JSON storage and GUI table population."""
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> ClinicalTriple:
        """Deserialization helper — reconstructs from a stored dict."""
        return cls(
            subject    = d.get("subject",    "Patient"),
            object     = d.get("object",     ""),
            relation   = d.get("relation",   ""),
            category   = d.get("category",   "ACUTE_FINDING"),
            sentence   = d.get("sentence",   ""),
            confidence = float(d.get("confidence", 1.0)),
            subject_id = d.get("subject_id", None),
            hadm_id    = d.get("hadm_id",    None),
            section    = d.get("section",    "GENERAL"),
            modality   = d.get("modality",   "AFFIRMED"),
            suggestion = d.get("suggestion", None),
        )

    def is_valid(self) -> bool:
        """Guard: rejects empty, too-short, or noise-only triples."""
        return is_valid_triple(self)

    def __str__(self) -> str:
        conf = f"{self.confidence:.2f}"
        adm  = f" [HADM:{self.hadm_id}]" if self.hadm_id else ""
        return (f"[{self.category:<18}] [{self.modality:<10}] "
                f"{self.subject} —{self.relation}→ "
                f"{self.object} (conf:{conf}){adm}")


_RELATION_RULES: list[tuple[str, RelationCategory, int]] = [

    ("s/p",              "PROCEDURE",         1),
    ("status post",      "PROCEDURE",         1),
    ("post-op",          "PROCEDURE",         1),
    ("underwent",        "PROCEDURE",         1),
    ("procedure",        "PROCEDURE",         1),

    ("denies",           "NEGATED",           2),
    ("denied",           "NEGATED",           2),
    ("neg_",             "NEGATED",           2),
    ("absent",           "NEGATED",           2),
    ("no evidence",      "NEGATED",           2),
    ("without",          "NEGATED",           2),
    ("negative for",     "NEGATED",           2),
    ("no known",         "NEGATED",           2),
    ("never",            "NEGATED",           2),
    ("no history of",    "NEGATED",           2),
    ("free of",          "NEGATED",           2),
    ("non-",             "NEGATED",           2),

    ("allergic",         "ALLERGY",           3),
    ("allergy",          "ALLERGY",           3),
    ("intolerant",       "ALLERGY",           3),
    ("nkda",             "ALLERGY",           3),

    ("h/o",              "CHRONIC_CONDITION", 4),
    ("hx_of",            "CHRONIC_CONDITION", 4),
    ("hx of",            "CHRONIC_CONDITION", 4),
    ("history of",       "CHRONIC_CONDITION", 4),
    ("with a history",   "CHRONIC_CONDITION", 4),
    ("history",          "CHRONIC_CONDITION", 4),
    ("chronic",          "CHRONIC_CONDITION", 4),
    ("baseline",         "CHRONIC_CONDITION", 4),
    ("known",            "CHRONIC_CONDITION", 4),
    ("pmh",              "CHRONIC_CONDITION", 4),
    ("long history",     "CHRONIC_CONDITION", 4),
    ("prior history",    "CHRONIC_CONDITION", 4),
    ("long-standing",    "CHRONIC_CONDITION", 4),
    ("refractory",       "CHRONIC_CONDITION", 4),
    ("significant for",  "CHRONIC_CONDITION", 4),
    ("remarkable for",   "CHRONIC_CONDITION", 4),
    ("notable for",      "CHRONIC_CONDITION", 4),

    ("p/w",              "SYMPTOM",           5),
    ("presents with",    "SYMPTOM",           5),
    ("presenting with",  "SYMPTOM",           5),
    ("presented with",   "SYMPTOM",           5),
    ("presents to",      "SYMPTOM",           5),
    ("symptom",          "SYMPTOM",           5),
    ("reports",          "SYMPTOM",           5),
    ("endorses",         "SYMPTOM",           5),
    ("complains",        "SYMPTOM",           5),
    ("complaint of",     "SYMPTOM",           5),
    ("c/o",              "SYMPTOM",           5),
    ("developed",        "SYMPTOM",           5),
    ("worsening",        "SYMPTOM",           5),
    ("progressive",      "SYMPTOM",           5),
    ("found to have",    "SYMPTOM",           5),
    ("noted to have",    "SYMPTOM",           5),
    ("concerning for",   "SYMPTOM",           5),
    ("consistent with",  "SYMPTOM",           5),
    ("in the setting of","SYMPTOM",           5),
    ("secondary to",     "SYMPTOM",           5),
    ("diagnosed with",   "SYMPTOM",           5),
    ("diagnosis of",     "SYMPTOM",           5),

    ("treatment",        "TREATMENT",         6),
    ("medication",       "TREATMENT",         6),
    ("was given",        "TREATMENT",         6),
    ("were given",       "TREATMENT",         6),
    ("received",         "TREATMENT",         6),
    ("given",            "TREATMENT",         6),
    ("prescribed",       "TREATMENT",         6),
    ("started on",       "TREATMENT",         6),
    ("placed on",        "TREATMENT",         6),
    ("continued on",     "TREATMENT",         6),
    ("restarted on",     "TREATMENT",         6),
    ("started",          "TREATMENT",         6),
    ("ordered",          "TREATMENT",         6),
    ("taking",           "TREATMENT",         6),
    ("therapy with",     "TREATMENT",         6),
    ("treatment with",   "TREATMENT",         6),
    ("failed",           "TREATMENT",         6),
    ("infusion",         "TREATMENT",         6),
    ("bolus",            "TREATMENT",         6),
    ("drip",             "TREATMENT",         6),
    ("transferred",      "TREATMENT",         6),
    ("admitted",         "TREATMENT",         6),

    ("lab",              "LAB_VALUE",         7),
    ("level",            "LAB_VALUE",         7),
    ("result",           "LAB_VALUE",         7),
    ("value",            "LAB_VALUE",         7),
    ("inr",              "LAB_VALUE",         7),
    ("hct",              "LAB_VALUE",         7),
    ("wbc",              "LAB_VALUE",         7),
    ("creatinine",       "LAB_VALUE",         7),
    ("lactate",          "LAB_VALUE",         7),
    ("hgb",              "LAB_VALUE",         7),
    ("hemoglobin",       "LAB_VALUE",         7),
    ("platelet",         "LAB_VALUE",         7),
    ("sodium",           "LAB_VALUE",         7),
    ("potassium",        "LAB_VALUE",         7),
    ("bun",              "LAB_VALUE",         7),
    ("troponin",         "LAB_VALUE",         7),
    ("trop",             "LAB_VALUE",         7),
    ("ast",              "LAB_VALUE",         7),
    ("alt",              "LAB_VALUE",         7),
    ("abg",              "LAB_VALUE",         7),
    ("lvef",             "LAB_VALUE",         7),
    ("ef",               "LAB_VALUE",         7),
    ("cr",               "LAB_VALUE",         7),

    ("vital",            "VITAL_SIGN",        8),
    ("vs:",              "VITAL_SIGN",        8),
    ("vs ",              "VITAL_SIGN",        8),
    ("bp",               "VITAL_SIGN",        8),
    ("sbp",              "VITAL_SIGN",        8),
    ("dbp",              "VITAL_SIGN",        8),
    ("map",              "VITAL_SIGN",        8),
    ("hr",               "VITAL_SIGN",        8),
    ("spo2",             "VITAL_SIGN",        8),
    ("sat",              "VITAL_SIGN",        8),
    ("o2",               "VITAL_SIGN",        8),
    ("temp",             "VITAL_SIGN",        8),
    ("tmax",             "VITAL_SIGN",        8),
    ("rr",               "VITAL_SIGN",        8),
    ("pulse",            "VITAL_SIGN",        8),

    ("etoh",             "SOCIAL_HISTORY",    9),
    ("alcohol",          "SOCIAL_HISTORY",    9),
    ("tobacco",          "SOCIAL_HISTORY",    9),
    ("smoking",          "SOCIAL_HISTORY",    9),
    ("smoker",           "SOCIAL_HISTORY",    9),
    ("cocaine",          "SOCIAL_HISTORY",    9),
    ("drug use",         "SOCIAL_HISTORY",    9),
    ("illicit",          "SOCIAL_HISTORY",    9),
    ("lives alone",      "SOCIAL_HISTORY",    9),
    ("lives with",       "SOCIAL_HISTORY",    9),
    ("homeless",         "SOCIAL_HISTORY",    9),
    ("retired",          "SOCIAL_HISTORY",    9),
    ("employed",         "SOCIAL_HISTORY",    9),
    ("social history",   "SOCIAL_HISTORY",    9),

    ("intubated",        "DISPOSITION",       10),
    ("extubated",        "DISPOSITION",       10),
    ("intubation",       "DISPOSITION",       10),
    ("mechanical ventilation", "DISPOSITION", 10),
    ("hemodialysis",     "DISPOSITION",       10),
    ("dialysis",         "DISPOSITION",       10),
    ("pressors",         "DISPOSITION",       10),
    ("vasopressors",     "DISPOSITION",       10),
    ("cardioverted",     "DISPOSITION",       10),
    ("dnr",              "DISPOSITION",       10),
    ("dni",              "DISPOSITION",       10),
    ("comfort care",     "DISPOSITION",       10),
    ("discharged home",  "DISPOSITION",       10),
    ("rehab facility",   "DISPOSITION",       10),
    ("nursing home",     "DISPOSITION",       10),
]

RELATION_TO_CATEGORY: dict[str, RelationCategory] = {
    key: cat for key, cat, _ in _RELATION_RULES
}

_SORTED_RULES: list[tuple[str, RelationCategory]] = [
    (key, cat)
    for key, cat, _ in sorted(_RELATION_RULES, key=lambda x: x[2])
]


def resolve_category(relation: str) -> RelationCategory:
    """Map a raw ClinicalBERT relation label → canonical RelationCategory."""
    rel_lower = relation.lower()
    for key, cat in _SORTED_RULES:
        if key in rel_lower:
            return cat
    return "ACUTE_FINDING"


ABBREVIATION_MAP: dict[str, str] = {

    "htn"            : "hypertension",
    "afib"           : "atrial fibrillation",
    "af"             : "atrial fibrillation",
    "rvr"            : "rapid ventricular rate",
    "cad"            : "coronary artery disease",
    "chf"            : "heart failure",
    "hfref"          : "heart failure with reduced ejection fraction",
    "hfpef"          : "heart failure with preserved ejection fraction",
    "dm"             : "diabetes mellitus",
    "dm2"            : "type 2 diabetes mellitus",
    "t2dm"           : "type 2 diabetes mellitus",
    "esrd"           : "end-stage renal disease",
    "ckd"            : "chronic kidney disease",
    "cri"            : "chronic renal insufficiency",
    "copd"           : "chronic obstructive pulmonary disease",
    "osa"            : "obstructive sleep apnea",
    "pe"             : "pulmonary embolism",
    "dvt"            : "deep vein thrombosis",
    "mi"             : "myocardial infarction",
    "nstemi"         : "non-ST elevation myocardial infarction",
    "stemi"          : "ST elevation myocardial infarction",
    "cva"            : "cerebrovascular accident",
    "tia"            : "transient ischemic attack",
    "gerd"           : "gastroesophageal reflux disease",
    "hcv"            : "hepatitis C",
    "hbv"            : "hepatitis B",
    "hiv"            : "human immunodeficiency virus",
    "arf"            : "acute renal failure",
    "aki"            : "acute kidney injury",
    "aml"            : "acute myeloid leukemia",
    "bmt"            : "bone marrow transplant",
    "mrsa"           : "methicillin-resistant staphylococcus aureus",
    "uti"            : "urinary tract infection",
    "lrti"           : "lower respiratory tract infection",
    "pna"            : "pneumonia",
    "sob"            : "shortness of breath",
    "doe"            : "dyspnea on exertion",
    "pnd"            : "paroxysmal nocturnal dyspnea",
    "cp"             : "chest pain",
    "ha"             : "headache",
    "n/v"            : "nausea and vomiting",
    "n/v/d"          : "nausea, vomiting, and diarrhea",
    "f/c/ns"         : "fever, chills, and night sweats",
    "brbpr"          : "bright red blood per rectum",
    "gi"             : "gastrointestinal",
    "pvd"            : "peripheral vascular disease",
    "icd"            : "implantable cardioverter-defibrillator",
    "le edema"       : "lower extremity edema",

    "avr"            : "aortic valve replacement",
    "mvr"            : "mitral valve replacement",
    "cabg"           : "coronary artery bypass graft",
    "pci"            : "percutaneous coronary intervention",
    "egd"            : "esophagogastroduodenoscopy",
    "ercp"           : "endoscopic retrograde cholangiopancreatography",
    "tips"           : "transjugular intrahepatic portosystemic shunt",
    "roux-en-y"      : "roux-en-y gastric bypass",
    "cta"            : "computed tomography angiography",
    "tte"            : "transthoracic echocardiogram",
    "tee"            : "transesophageal echocardiogram",

    "cxr"            : "chest x-ray",
    "ct"             : "computed tomography",
    "mri"            : "magnetic resonance imaging",
    "ekg"            : "electrocardiogram",
    "ecg"            : "electrocardiogram",

    "inr"            : "international normalized ratio",
    "hct"            : "hematocrit",
    "hgb"            : "hemoglobin",
    "wbc"            : "white blood cell count",
    "plt"            : "platelet count",
    "bun"            : "blood urea nitrogen",
    "cr"             : "creatinine",
    "na"             : "sodium",
    "k"              : "potassium",
    "abg"            : "arterial blood gas",
    "ast"            : "aspartate aminotransferase",
    "alt"            : "alanine aminotransferase",
    "ffp"            : "fresh frozen plasma",
    "prbc"           : "packed red blood cells",
    "ef"             : "ejection fraction",
    "lvef"           : "left ventricular ejection fraction",
    "trop"           : "troponin",
    "ua"             : "urinalysis",

    "sbp"            : "systolic blood pressure",
    "dbp"            : "diastolic blood pressure",
    "map"            : "mean arterial pressure",
    "tmax"           : "maximum temperature",

    "ed"             : "emergency department",
    "er"             : "emergency room",
    "icu"            : "intensive care unit",
    "micu"           : "medical intensive care unit",
    "ccu"            : "cardiac care unit",
    "osh"            : "outside hospital",
    "nh"             : "nursing home",
    "or"             : "operating room",
    "pcp"            : "primary care physician",

    "h/o"            : "history of",
    "s/p"            : "status post",
    "p/w"            : "presents with",
    "c/o"            : "complains of",
    "w/"             : "with",
    "w/o"            : "without",
    "b/l"            : "bilateral",
    "bilat"          : "bilateral",
    "pta"            : "prior to admission",
    "npo"            : "nil per os",
    "prn"            : "as needed",
    "qid"            : "four times daily",
    "tid"            : "three times daily",
    "bid"            : "twice daily",
    "qd"             : "once daily",
    "ra"             : "room air",
    "ivf"            : "intravenous fluids",
    "ns"             : "normal saline",
    "nrb"            : "non-rebreather mask",
    "bipap"          : "bilevel positive airway pressure",
    "dnr"            : "do not resuscitate",
    "dni"            : "do not intubate",
    "po"             : "by mouth",
    "iv"             : "intravenous",
    "etoh"           : "alcohol",
    "wnl"            : "within normal limits",
    "ems"            : "emergency medical services",
    "ros"            : "review of systems",
    "asa"            : "aspirin",
}


ANATOMY_MAP: dict[str, str] = {
    "ruq"   : "right upper quadrant",
    "luq"   : "left upper quadrant",
    "rlq"   : "right lower quadrant",
    "llq"   : "left lower quadrant",
    "rll"   : "right lower lobe",
    "lll"   : "left lower lobe",
    "rml"   : "right middle lobe",
    "rul"   : "right upper lobe",
    "lul"   : "left upper lobe",
    "le"    : "lower extremity",
    "ue"    : "upper extremity",
    "lad"   : "left anterior descending artery",
    "rca"   : "right coronary artery",
    "svg"   : "saphenous vein graft",
    "lv"    : "left ventricle",
    "rv"    : "right ventricle",
    "la"    : "left atrium",
}


DRUG_NORMALIZER: dict[str, str] = {
    "lasix"          : "furosemide",
    "coumadin"       : "warfarin",
    "plavix"         : "clopidogrel",
    "lovenox"        : "enoxaparin",
    "protonix"       : "pantoprazole",
    "zofran"         : "ondansetron",
    "dilaudid"       : "hydromorphone",
    "ativan"         : "lorazepam",
    "keppra"         : "levetiracetam",
    "dilantin"       : "phenytoin",
    "lipitor"        : "atorvastatin",
    "zocor"          : "simvastatin",
    "glucophage"     : "metformin",
    "norvasc"        : "amlodipine",
    "toprol"         : "metoprolol succinate",
    "lopressor"      : "metoprolol tartrate",
    "zithromax"      : "azithromycin",
    "flagyl"         : "metronidazole",
    "zosyn"          : "piperacillin-tazobactam",
    "pip-tazo"       : "piperacillin-tazobactam",
    "tylenol"        : "acetaminophen",
    "motrin"         : "ibuprofen",
    "advil"          : "ibuprofen",
    "aspirin"        : "aspirin",
    "asa"            : "aspirin",
    "vancomycin"     : "vancomycin",
    "vanco"          : "vancomycin",
    "vanc"           : "vancomycin",
    "levofloxacin"   : "levofloxacin",
    "levo"           : "levofloxacin",
    "ceftriaxone"    : "ceftriaxone",
    "levophed"       : "norepinephrine",
    "solumedrol"     : "methylprednisolone",
    "amiodarone"     : "amiodarone",
    "heparin"        : "heparin",
    "insulin"        : "insulin",
    "prednisone"     : "prednisone",
    "azithromycin"   : "azithromycin",
    "warfarin"       : "warfarin",
    "morphine"       : "morphine",
    "ntg"            : "nitroglycerin",
    "nitro"          : "nitroglycerin",
    "lisinopril"     : "lisinopril",
    "metoprolol"     : "metoprolol",
    "metformin"      : "metformin",
}


CONDITION_SYNONYMS: dict[str, str] = {
    "high blood pressure"               : "hypertension",
    "elevated blood pressure"           : "hypertension",
    "high cholesterol"                  : "hyperlipidemia",
    "high lipids"                       : "hyperlipidemia",
    "hypercholesterolemia"              : "hyperlipidemia",
    "dyslipidemia"                      : "hyperlipidemia",
    "elevated cholesterol"              : "hyperlipidemia",
    "chf"                               : "heart failure",
    "congestive heart failure"          : "heart failure",
    "systolic dysfunction"              : "heart failure",
    "cad"                               : "coronary artery disease",
    "ischemic heart disease"            : "coronary artery disease",
    "coronary disease"                  : "coronary artery disease",
    "afib"                              : "atrial fibrillation",
    "a-fib"                             : "atrial fibrillation",
    "pvd"                               : "peripheral vascular disease",
    "peripheral arterial disease"       : "peripheral vascular disease",
    "pad"                               : "peripheral vascular disease",

    "chronic obstructive pulmonary disease" : "copd",
    "emphysema"                         : "copd",
    "chronic bronchitis"                : "copd",
    "osa"                               : "obstructive sleep apnea",
    "sleep apnea"                       : "obstructive sleep apnea",

    "ckd"                               : "chronic kidney disease",
    "cri"                               : "chronic kidney disease",
    "esrd"                              : "end-stage renal disease",
    "renal failure"                     : "renal failure",
    "kidney failure"                    : "renal failure",

    "diabetes"                          : "diabetes mellitus",
    "type 2 diabetes"                   : "type 2 diabetes mellitus",
    "t2dm"                              : "type 2 diabetes mellitus",
    "dm2"                               : "type 2 diabetes mellitus",
    "dm"                                : "diabetes mellitus",
    "hypothyroid"                       : "hypothyroidism",
    "underactive thyroid"               : "hypothyroidism",
    "gout"                              : "gout",
    "obesity"                           : "obesity",
    "morbid obesity"                    : "morbid obesity",
    "overweight"                        : "obesity",

    "gastroesophageal reflux disease"   : "gerd",
    "acid reflux"                       : "gerd",
    "reflux"                            : "gerd",
    "diverticular disease"              : "diverticulosis",
    "cirrhosis"                         : "cirrhosis",
    "liver cirrhosis"                   : "cirrhosis",
    "hep c"                             : "hepatitis C",
    "hepatitis c"                       : "hepatitis C",
    "hep b"                             : "hepatitis B",
    "pancreatitis"                      : "pancreatitis",

    "oa"                                : "osteoarthritis",
    "rheumatoid arthritis"              : "rheumatoid arthritis",
    "ra"                                : "rheumatoid arthritis",
    "spinal stenosis"                   : "spinal stenosis",

    "major depression"                  : "depression",
    "mdd"                               : "depression",
    "anxiety disorder"                  : "anxiety disorder",
    "alzheimer"                         : "dementia",
    "alzheimer's disease"               : "dementia",
    "bipolar disorder"                  : "bipolar disorder",
    "bipolar"                           : "bipolar disorder",
    "epilepsy"                          : "seizure disorder",
    "multiple sclerosis"                : "multiple sclerosis",
    "ms"                                : "multiple sclerosis",
    "parkinson's disease"               : "parkinson disease",
    "parkinson"                         : "parkinson disease",

    "mrsa"                              : "mrsa infection",
    "aids"                              : "hiv infection",
    "allergic rhinitis"                 : "allergic rhinitis",
}


def normalize_concept(text: str) -> str:
    """Apply abbreviation expansion, drug brand→generic normalization, anatomy map expansion, and PMH condition synonym normalization."""
    t = text.lower().strip()

    for lookup in (CONDITION_SYNONYMS, ABBREVIATION_MAP, DRUG_NORMALIZER, ANATOMY_MAP):
        if t in lookup:
            return lookup[t]

    tokens = t.split()
    expanded = []
    i = 0
    while i < len(tokens):
        if i + 1 < len(tokens):
            two = f"{tokens[i]} {tokens[i+1]}"
            matched = False
            for lookup in (CONDITION_SYNONYMS, ABBREVIATION_MAP, DRUG_NORMALIZER, ANATOMY_MAP):
                if two in lookup:
                    expanded.append(lookup[two])
                    i += 2
                    matched = True
                    break
            if matched:
                continue

        tok = tokens[i]
        for lookup in (ABBREVIATION_MAP, DRUG_NORMALIZER, ANATOMY_MAP, CONDITION_SYNONYMS):
            if tok in lookup:
                tok = lookup[tok]
                break
        expanded.append(tok)
        i += 1

    return " ".join(expanded)


def is_valid_triple(triple: ClinicalTriple) -> bool:
    """Validate a ClinicalTriple before it enters the constraint block."""
    if not triple.object or len(triple.object.strip()) < 3:
        return False
    if not triple.relation:
        return False
    if triple.confidence <= 0.0:
        return False
    if re.fullmatch(r'[\d\s\W]+', triple.object.strip()):
        return False
    return True


def triples_to_dataframe(triples: list[ClinicalTriple]):
    """Convert a list of ClinicalTriples to a pandas DataFrame. Useful for inspection, export to CSV, and batch evaluation."""
    try:
        import pandas as pd
        return pd.DataFrame([t.to_dict() for t in triples])
    except ImportError:
        raise ImportError("pandas is required for triples_to_dataframe(). "
                          "Install with: pip install pandas")
