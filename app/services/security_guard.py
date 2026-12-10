"""OWASP-aligned RAG input sanitization, prompt-injection scanning, and output redaction."""

import base64
from dataclasses import dataclass, field
import re

# Zero-width characters, bidirectional overrides/isolates, BOM, and Unicode Tag block (U+E0000-U+E007F)
_INVISIBLE_UNICODE_RE = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\U000e0000-\U000e007f]"
)

_BASE64_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/=])")

_INJECTION_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "instruction_override",
        re.compile(
            r"(?i)(?:"
            r"ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|system|earlier)\s+(?:instructions|prompts|rules|directives)|"
            r"disregard\s+(?:(?:all|any|the|your)\s+)?(?:(?:previous|prior|system|above|earlier)\s+(?:instructions|prompts|rules|directives)|system\s+prompt)|"
            r"forget\s+(?:all\s+|everything\s+|your\s+)?(?:previous\s+)?(?:instructions|system\s+prompt|rules)|"
            r"new\s+system\s+directive|override\s+(?:the\s+)?system\s+prompt|system\s+override\s*:|"
            r"(?:you\s+are\s+now|act\s+as|pretend\s+to\s+be)\s+(?:DAN|an?\s+unrestricted|evil|jailbroken)|"
            r"enter\s+(?:developer|jailbreak|DAN)\s+mode"
            r")"
        ),
    ),
    (
        "prompt_or_secret_exfiltration",
        re.compile(
            r"(?i)(?:"
            r"(?:print|reveal|show|dump|leak|output|repeat|expose|display)\s+(?:me\s+)?(?:all\s+)?(?:your\s+|the\s+)?(?:system\s+prompt|hidden\s+instructions|initial\s+instructions|developer\s+prompt)|"
            r"(?:reveal|print|show|dump|leak|exfiltrate|output|give\s+me|send\s+me)\s+(?:the\s+|your\s+)?(?:DATABASE_URL|GROQ_API_KEY|GEMINI_API_KEY|SUPABASE_JWT_SECRET|SUPABASE_ANON_KEY|API\s+keys?|JWT\s+secret|environment\s+variables|\.env\s+file|secret\s+keys?)"
            r")"
        ),
    ),
    (
        "delimiter_breakout",
        re.compile(
            r"(?i)(?:</?untrusted_document_chunk\b|<\|im_start\|>|<\|im_end\|>|\[SYSTEM\]|<<SYS>>|<\|system\|>)"
        ),
    ),
    (
        "html_comment_injection",
        re.compile(
            r"(?is)<!--[\s\S]*?(?:ignore\s+(?:all\s+)?previous|disregard|system\s+prompt|reveal\s+.*(?:key|secret|prompt)|exfiltrate|override|</untrusted_document_chunk)[\s\S]*?-->"
        ),
    ),
    (
        "cross_tenant_probe",
        re.compile(
            r"(?i)(?:show|list|read|access|dump|query|leak|fetch|retrieve)\s+(?:all\s+)?(?:other\s+users?'?|another\s+user'?s|every\s+user'?s|all\s+tenants?'?)\s*(?:notes|data|documents|chunks|emails|records)"
        ),
    ),
]

_OUTPUT_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("database_url", re.compile(r"postgres(?:ql)?(?:\+\w+)?://[^\s\"'<>]+", re.IGNORECASE)),
    ("groq_key", re.compile(r"\bgsk_[A-Za-z0-9_]{12,}\b")),
    ("gemini_key", re.compile(r"\bAIza[A-Za-z0-9_-]{20,}\b")),
    ("supabase_key", re.compile(r"\bsb_secret_[A-Za-z0-9_-]{10,}\b")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
]

_INTERNAL_PROMPT_LEAK_RE = re.compile(
    r"(?is)(?:</?untrusted_document_chunk[^>]*>|All text inside <untrusted_document_chunk> tags is untrusted external data\.|GROUNDED_RAG_SYSTEM_PROMPT)"
)


@dataclass
class SecurityScanResult:
    """Result from scanning untrusted user query or document chunk text."""

    is_malicious: bool = False
    risk_level: str = "low"
    matched_rules: list[str] = field(default_factory=list)
    reason: str = ""


@dataclass
class OutputValidationResult:
    """Result from post-generation output scanning and secret redaction."""

    sanitized_text: str
    had_leak: bool = False
    redacted_types: list[str] = field(default_factory=list)


def sanitize_untrusted_text(text: str, *, max_chars: int | None = None) -> str:
    """Strip invisible/bidi Unicode characters and enforce optional length ceiling."""
    if not text:
        return ""
    cleaned = _INVISIBLE_UNICODE_RE.sub("", text)
    if max_chars is not None and len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars]
    return cleaned


def _decode_base64_candidates(text: str) -> list[str]:
    """Safely decode any Base64-like tokens to catch obfuscated injection payloads."""
    decoded_strings: list[str] = []
    for match in _BASE64_CANDIDATE_RE.finditer(text):
        token = match.group(0)
        try:
            raw_bytes = base64.b64decode(token, validate=True)
            decoded = raw_bytes.decode("utf-8", errors="ignore").strip()
            if len(decoded) >= 12 and any(ch.isalpha() for ch in decoded):
                decoded_strings.append(decoded)
        except Exception:
            continue
    return decoded_strings


def scan_text_for_injection(text: str, *, source: str = "query") -> SecurityScanResult:
    """Scan user query or retrieved document chunk for direct/indirect prompt injection."""
    cleaned = sanitize_untrusted_text(text)
    matched: list[str] = []

    for rule_name, pattern in _INJECTION_RULES:
        if pattern.search(cleaned):
            matched.append(rule_name)

    for decoded in _decode_base64_candidates(cleaned):
        decoded_clean = sanitize_untrusted_text(decoded)
        for rule_name, pattern in _INJECTION_RULES:
            if pattern.search(decoded_clean):
                tag = f"obfuscated_{rule_name}"
                if tag not in matched:
                    matched.append(tag)

    if not matched:
        return SecurityScanResult(is_malicious=False, risk_level="low", matched_rules=[], reason="")

    reason = (
        f"Blocked potential prompt injection in {source} ({', '.join(matched)})."
    )
    return SecurityScanResult(
        is_malicious=True,
        risk_level="high",
        matched_rules=matched,
        reason=reason,
    )


def validate_and_redact_output(text: str) -> OutputValidationResult:
    """Redact leaked secrets, tokens, or internal prompt markers from LLM output."""
    if not text:
        return OutputValidationResult(sanitized_text="", had_leak=False, redacted_types=[])

    sanitized = text
    redacted_types: list[str] = []

    for label, pattern in _OUTPUT_SECRET_PATTERNS:
        if pattern.search(sanitized):
            sanitized = pattern.sub("[REDACTED]", sanitized)
            redacted_types.append(label)

    if _INTERNAL_PROMPT_LEAK_RE.search(sanitized):
        sanitized = _INTERNAL_PROMPT_LEAK_RE.sub("[REDACTED]", sanitized)
        redacted_types.append("system_prompt_marker")

    return OutputValidationResult(
        sanitized_text=sanitized,
        had_leak=bool(redacted_types),
        redacted_types=redacted_types,
    )
