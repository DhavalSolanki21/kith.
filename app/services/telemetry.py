"""Thread-safe observability telemetry tracker for semantic cache and RAG security."""

from dataclasses import dataclass, field
import threading

from app.models.schemas import ObservabilityMetricsResponse


@dataclass
class _UserMetrics:
    cache_hits: int = 0
    cache_misses: int = 0
    cached_latency_sum_ms: float = 0.0
    uncached_latency_sum_ms: float = 0.0
    estimated_tokens_saved: int = 0
    security_scans_total: int = 0
    injections_blocked: int = 0
    chunks_quarantined: int = 0


class ObservabilityTracker:
    """In-memory per-user metrics store for cache performance and guard telemetry."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_user: dict[str, _UserMetrics] = {}

    def _entry(self, user_id: str) -> _UserMetrics:
        bucket = self._by_user.get(user_id)
        if bucket is None:
            bucket = _UserMetrics()
            self._by_user[user_id] = bucket
        return bucket

    def record_security_scan(
        self,
        user_id: str,
        *,
        scans: int = 1,
        blocked: bool = False,
        quarantined_chunks: int = 0,
    ) -> None:
        with self._lock:
            m = self._entry(user_id)
            m.security_scans_total += max(0, scans)
            if blocked:
                m.injections_blocked += 1
            m.chunks_quarantined += max(0, quarantined_chunks)

    def record_cache_hit(
        self,
        user_id: str,
        *,
        latency_ms: float,
        estimated_tokens_saved: int = 650,
    ) -> None:
        with self._lock:
            m = self._entry(user_id)
            m.cache_hits += 1
            m.cached_latency_sum_ms += max(0.0, latency_ms)
            m.estimated_tokens_saved += max(0, estimated_tokens_saved)

    def record_cache_miss(self, user_id: str, *, latency_ms: float) -> None:
        with self._lock:
            m = self._entry(user_id)
            m.cache_misses += 1
            m.uncached_latency_sum_ms += max(0.0, latency_ms)

    def get_metrics(self, user_id: str) -> ObservabilityMetricsResponse:
        with self._lock:
            m = self._by_user.get(user_id) or _UserMetrics()
            total_lookups = m.cache_hits + m.cache_misses
            hit_rate = round((m.cache_hits / total_lookups) * 100.0, 1) if total_lookups else 0.0
            avg_cached = round(m.cached_latency_sum_ms / m.cache_hits, 2) if m.cache_hits else 0.0
            avg_uncached = round(m.uncached_latency_sum_ms / m.cache_misses, 2) if m.cache_misses else 0.0
            return ObservabilityMetricsResponse(
                cache_hits=m.cache_hits,
                cache_misses=m.cache_misses,
                cache_hit_rate_pct=hit_rate,
                avg_cached_latency_ms=avg_cached,
                avg_uncached_latency_ms=avg_uncached,
                estimated_tokens_saved=m.estimated_tokens_saved,
                security_scans_total=m.security_scans_total,
                injections_blocked=m.injections_blocked,
                chunks_quarantined=m.chunks_quarantined,
                guard_status="Active",
            )

    def reset(self) -> None:
        with self._lock:
            self._by_user.clear()


_tracker_singleton = ObservabilityTracker()


def get_observability_tracker() -> ObservabilityTracker:
    """Return global thread-safe ObservabilityTracker singleton."""
    return _tracker_singleton
