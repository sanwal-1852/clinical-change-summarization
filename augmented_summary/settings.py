"""The settings of the augmented summary of the final experiment (version 2)."""

SETTINGS = {
    "rules": {
        "concept_absent": False,
        "number_absent": True,
        "polarity_conflict": True,
        "discharge_med": False
    },
    "max_removed_fraction": 0.5,
    "refine": False,
    "cut_enabled": True,
    "cut": {
        "list_item": False,
        "follow_up": True,
        "cause": False,
        "status": False,
        "detail": False,
        "number": True,
        "expansion": False
    },
    "fragment_filter": True,
    "diagnosis_changes": "v2_lists",
    "both_drop_named_in_summary": False,
    "med_identity": {
        "entry_fallback": True,
        "ingredient_overlap_abstain": True
    }
}


def config():
    return SETTINGS
