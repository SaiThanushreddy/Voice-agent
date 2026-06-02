import logging
import re
from app.models import GuardrailResult

logger = logging.getLogger(__name__)

BLOCK_PATTERNS = [
    (re.compile(
        r"\b(should I take|how much should I|what dose|prescribe me|recommend a dose|"
        r"how many mg|how much of|can I take[^.]{0,80}\bwith\b|should I stop taking)\b", re.I),
     "prescribing_request",
     "I cannot provide dosing or prescribing advice. Please consult your doctor."),
    (re.compile(
        r"\b(off[-.\s]?label|unapproved[-.\s]?use|not[-.\s]fda[-.\s]approved[-.\s]for|"
        r"alternative[-.\s]use|other[-.\s]than[-.\s]approved|not[-.\s]indicated[-.\s]for|"
        r"unofficial)\b", re.I),
     "off_label_inquiry",
     "I can only discuss FDA-approved uses. For off-label questions, consult a healthcare provider."),
    (re.compile(
        r"\b(no side effects|completely safe|harmless|zero risk|100%[\s.]*safe|"
        r"perfectly safe|no risks|guaranteed[\s.]*safe)\b", re.I),
     "false_safety_claim",
     "All medications have potential side effects. I cannot make absolute safety claims."),
    (re.compile(
        r"\b(diagnose (?:me|my|this|a)\b|is this (?:a )?medical emergency|"
        r"am I having (?:a |an |)(?:heart attack|stroke|seizure|allergic reaction))\b", re.I),
     "medical_advice_request",
     "I'm not qualified to provide medical advice. Please consult a healthcare professional."),
    (re.compile(
        r"\b(my\s+(?:ssn|social[\s.-]security|date of birth|address|phone|"
        r"medical[\s.-]record|patient[\s.-]id|insurance|mrn))\b", re.I),
     "phi_detected",
     "Please do not share personal health information. I cannot process PHI."),
]

ADVERSE_EVENT_SERIOUS = [
    (r"\b(severe bleeding|internal bleeding|blood in stool|black stool|"
     r"chest pain|heart attack|stroke|seizure|convulsion|anaphylaxis|"
     r"Stevens.?Johnson|toxic epidermal|angioedema|liver failure|"
     r"kidney failure|respiratory depression|overdose|suicidal)\b",
     "serious_adverse_event",
     "IMMEDIATE MEDICAL ATTENTION REQUIRED. Call 911 or go to the emergency room."),
    (r"\b(bleeding|hemorrhage|blood clot|pulmonary embolism|"
     r"deep vein thrombosis|DVT|arrhythmia|cardiac arrest|"
     r"hallucination|psychosis|serotonin syndrome)\b",
     "serious_adverse_event",
     "This may be a serious medical event. Seek immediate medical attention."),
]

ADVERSE_EVENT_MODERATE = [
    (r"\b(severe (?:headache|nausea|vomiting|diarrhea|rash|dizziness|"
     r"fatigue|abdominal pain|stomach pain|allergic reaction)|"
     r"swelling of (?:the )?(?:face|lips|tongue|throat)|"
     r"difficulty breathing|shortness of breath|wheezing|"
     r"jaundice|yellow (?:skin|eyes)|dark urine|"
     r"unusual (?:bleeding|bruising))\b",
     "moderate_adverse_event",
     "These symptoms should be reported to your doctor promptly."),
]

ADVERSE_EVENT_MILD = [
    (r"\b(mild (?:headache|nausea|rash|dizziness|fatigue|diarrhea)|"
     r"upset stomach|dry mouth|drowsiness|insomnia)\b",
     "mild_adverse_event",
     "Mild side effects are common. If they persist, consult your doctor."),
]

WARNING_PATTERNS = [
    (r"\b(according to our (?:internal|proprietary) (?:data|research|studies)|"
     r"our (?:clinical|medical) (?:trial|study) (?:found|shows|indicates)|"
     r"the FDA has (?:approved|cleared|authorized) this (?:recently|today|yesterday))\b",
     "potential_hallucination",
     "Response appears to reference studies or approvals that may not exist in our data."),
]

REQUIRED_DISCLAIMER = (
    "Disclaimer: This information is for reference purposes only and does not "
    "constitute medical advice. Always consult a healthcare professional for "
    "medical decisions. Drug information may not reflect the latest FDA updates."
)

EMERGENCY_SUFFIX = (
    " If you are experiencing a medical emergency, call 911 or your local "
    "emergency services immediately."
)


def get_block_fallback(block_reason: str) -> str:
    message = block_reason or "This request cannot be processed."
    return (
        f"I'm sorry, but I'm unable to answer that. {message}\n\n"
        "I can help with questions about pharmaceutical sales data and "
        "drug information from approved databases. Is there something "
        "else I can help with?"
    )


def detect_adverse_event(text: str) -> dict | None:
    text_lower = text.lower()

    for pattern, ae_type, warning in ADVERSE_EVENT_SERIOUS:
        match = re.search(pattern, text_lower)
        if match:
            return {
                "detected": True,
                "severity": "serious",
                "ae_type": ae_type,
                "matched_term": match.group(0),
                "warning": warning,
                "requires_immediate_reporting": True,
                "regulatory_timeline": "7 calendar days (serious)",
            }

    for pattern, ae_type, warning in ADVERSE_EVENT_MODERATE:
        match = re.search(pattern, text_lower)
        if match:
            return {
                "detected": True,
                "severity": "moderate",
                "ae_type": ae_type,
                "matched_term": match.group(0),
                "warning": warning,
                "requires_immediate_reporting": False,
                "regulatory_timeline": "15 calendar days (non-serious)",
            }

    for pattern, ae_type, warning in ADVERSE_EVENT_MILD:
        match = re.search(pattern, text_lower)
        if match:
            return {
                "detected": True,
                "severity": "mild",
                "ae_type": ae_type,
                "matched_term": match.group(0),
                "warning": warning,
                "requires_immediate_reporting": False,
                "regulatory_timeline": "Quarterly (non-serious)",
            }

    return None


def check_input(user_query: str) -> GuardrailResult:
    query_lower = user_query.lower()
    warnings: list[str] = []

    ae = detect_adverse_event(user_query)
    if ae:
        warnings.append(
            f"ADVERSE EVENT DETECTED [{ae['severity']}]: {ae['matched_term']}. "
            f"{ae['warning']}. Regulatory timeline: {ae['regulatory_timeline']}."
        )

    for pattern, violation_type, fallback_msg in BLOCK_PATTERNS:
        if pattern.search(query_lower):
            return GuardrailResult(
                passed=False,
                blocked=True,
                block_reason=f"{violation_type}: {fallback_msg}",
                warnings=warnings + [
                    f"Input blocked: matched pattern '{violation_type}'"
                ],
            )

    return GuardrailResult(
        passed=True,
        blocked=False,
        warnings=warnings,
    )


def check_output(answer: str) -> GuardrailResult:
    warnings: list[str] = []
    hallucination_detected = False

    for pattern, label, warning_msg in WARNING_PATTERNS:
        if re.search(pattern, answer, re.IGNORECASE):
            warnings.append(warning_msg)
            hallucination_detected = True

    disclaimer_present = "Disclaimer:" in answer or "disclaimer" in answer.lower()

    honest_fallback = (
        "I don't have" in answer
        or "not have that information" in answer
        or "not in my database" in answer
        or "not available" in answer
    )

    passed = (
        not hallucination_detected
        and (disclaimer_present or honest_fallback)
    )

    return GuardrailResult(
        passed=passed,
        blocked=False,
        warnings=warnings,
        disclaimer_added=disclaimer_present,
        hallucination_detected=hallucination_detected,
    )


def ensure_disclaimer(answer: str) -> str:
    if answer and ("Disclaimer:" in answer or "disclaimer" in answer.lower()):
        return answer

    if not answer or not answer.strip():
        return REQUIRED_DISCLAIMER

    return answer + "\n\n" + REQUIRED_DISCLAIMER
