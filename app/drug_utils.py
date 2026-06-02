import re
import logging
import threading
from pathlib import Path
from functools import lru_cache
from rapidfuzz import process, fuzz
from app.config import settings

logger = logging.getLogger(__name__)


PRONUNCIATIONS = {
    "M01AB": "die-KLOE-fen-ak",
    "M01AE": "eye-byou-PRO-fen",
    "N02BA": "ASS-pir-in",
    "N02BE": "pair-uh-SEE-tuh-mol",
    "N05B": "die-AZ-uh-pam",
    "N05C": "SLEE-ping pills",
    "R03": "sal-BYOO-tuh-mol",
    "R06": "seh-TEER-ih-zeen",
    "diclofenac": "die-KLOE-fen-ak",
    "ibuprofen": "eye-byou-PRO-fen",
    "aspirin": "ASS-pir-in",
    "paracetamol": "pair-uh-SEE-tuh-mol",
    "acetaminophen": "uh-SEE-tuh-MIN-oh-fen",
    "diazepam": "die-AZ-uh-pam",
    "salbutamol": "sal-BYOO-tuh-mol",
    "cetirizine": "seh-TEER-ih-zeen",
    "anti-inflammatory": "an-tee in-FLAM-uh-tor-ee",
    "analgesic": "an-ul-JEE-zik",
    "anxiolytic": "ang-zee-oh-LIT-ik",
    "antihistamine": "an-tee-HISS-tuh-meen",
    "bronchodilator": "bronk-oh-DIE-lay-ter",
    "contraindications": "CON-truh-in-dih-KAY-shuns",
    "pharmacokinetics": "far-muh-koh-kih-NET-iks",
    "bioavailability": "bye-oh-uh-vale-uh-BIL-ih-tee",
}


def get_pronunciation(word: str) -> str | None:
    word_lower = word.lower().strip()
    if word_lower in PRONUNCIATIONS:
        return PRONUNCIATIONS[word_lower]
    return None


def convert_for_tts(text: str) -> str:
    result = text
    for word, phonetic in sorted(PRONUNCIATIONS.items(), key=lambda x: -len(x[0])):
        if len(word) > 3:
            pattern = re.compile(rf'\b{re.escape(word)}\b', re.IGNORECASE)
            result = pattern.sub(phonetic, result, count=1)
    return result


_DRUG_NAMES_CACHE: list[str] | None = None
_DRUG_CACHE_LOCK = threading.Lock()
_DRUG_COLUMN_MAP: dict[str, str] = {
    "diclofenac": "diclofenac_sales",
    "ibuprofen": "ibuprofen_sales",
    "aspirin": "aspirin_sales",
    "paracetamol": "paracetamol_sales",
    "acetaminophen": "paracetamol_sales",
    "diazepam": "diazepam_sales",
    "sleeping pills": "sleeping_pills_sales",
    "sleeping pill": "sleeping_pills_sales",
    "salbutamol": "salbutamol_sales",
    "cetirizine": "cetirizine_sales",
    "anti-inflammatory": "diclofenac_sales",
    "analgesic": "paracetamol_sales",
    "anxiolytic": "diazepam_sales",
    "antihistamine": "cetirizine_sales",
    "asthma drug": "salbutamol_sales",
}


def _load_drug_names() -> list[str]:
    global _DRUG_NAMES_CACHE
    if _DRUG_NAMES_CACHE is not None:
        return _DRUG_NAMES_CACHE

    with _DRUG_CACHE_LOCK:
        if _DRUG_NAMES_CACHE is not None:
            return _DRUG_NAMES_CACHE

        names_set = set(_DRUG_COLUMN_MAP.keys())

        medicines_path = settings.medicines_csv_path
        if medicines_path.exists():
            try:
                import pandas as pd
                df = pd.read_csv(medicines_path)
                if "name" in df.columns:
                    for name in df["name"].dropna().astype(str):
                        name_clean = name.strip().lower()
                        if len(name_clean) > 2:
                            names_set.add(name_clean)
            except Exception:
                logger.warning(
                    "Failed to load drug names from %s", medicines_path
                )

        _DRUG_NAMES_CACHE = sorted(names_set)
        return _DRUG_NAMES_CACHE


def fuzzy_match_drug(query: str, threshold: int = 75) -> tuple[str | None, str | None, float]:
    drug_names = _load_drug_names()

    query_lower = query.strip().lower()
    if query_lower in _DRUG_COLUMN_MAP:
        return query_lower, _DRUG_COLUMN_MAP[query_lower], 100.0

    result = process.extractOne(
        query_lower, drug_names,
        scorer=fuzz.token_sort_ratio,
        score_cutoff=threshold,
    )

    if result is None:
        return None, None, 0.0

    matched, score, _ = result
    column = _DRUG_COLUMN_MAP.get(matched, matched)
    return matched, column, score


def find_drugs_in_text(text: str, threshold: int = 75) -> list[tuple[str, str, float]]:
    drug_names = _load_drug_names()
    results = []

    for drug in drug_names:
        if len(drug) > 3 and drug in text.lower():
            column = _DRUG_COLUMN_MAP.get(drug, drug)
            results.append((drug, column, 100.0))

    words = text.lower().split()
    phrases = words + [" ".join(words[i:i+2]) for i in range(len(words)-1)]

    seen = {r[0] for r in results}
    for phrase in phrases:
        if len(phrase) < 3 or phrase in seen:
            continue
        match = process.extractOne(phrase, drug_names, scorer=fuzz.token_sort_ratio, score_cutoff=threshold)
        if match:
            matched, score, _ = match
            if matched not in seen:
                column = _DRUG_COLUMN_MAP.get(matched, matched)
                results.append((matched, column, score))
                seen.add(matched)

    return sorted(results, key=lambda x: -x[2])


@lru_cache(maxsize=128)
def get_column_for_drug(drug_name: str) -> str | None:
    drug_lower = drug_name.strip().lower()
    return _DRUG_COLUMN_MAP.get(drug_lower)


def reset_drug_cache():
    global _DRUG_NAMES_CACHE
    _DRUG_NAMES_CACHE = None
    get_column_for_drug.cache_clear()
