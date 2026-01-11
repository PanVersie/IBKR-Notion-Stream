# filters.py
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    import pandas as pd  # type: ignore
except Exception:  # pragma: no cover
    pd = None


# -----------------------------
# Config
# -----------------------------

@dataclass(frozen=True)
class FilterConfig:
    """
    FILTER_MODE:
      - equity: require volume > 0 AND openInterest > 0
      - index : require openInterest > 0 (volume optional)

    Spread filter:
      - max_spread_pct = 0.20 (20%)
      - only applied when bid/ask are both > 0

    DTE fix:
      - we compute a safe dte_calc from Expiry and filter on it if enabled.
    """

    # Use env var FILTER_MODE=equity|index
    filter_mode: str = os.getenv("FILTER_MODE", "equity").strip().lower()

    # Spread filter (20%)
    max_spread_pct: Optional[float] = 0.20

    # DTE guardrails (set None to disable)
    # NOTE: If Expiry missing/unparseable, equity/index filter still applies;
    # you can decide later if "missing expiry" should be rejected.
    require_expiry_for_dte: bool = False
    dte_min: Optional[int] = 0          # reject if dte_calc < 0 (expired)
    dte_max: Optional[int] = None       # e.g. 180 if you want to cap far-dated

    # Debug printing cadence (counts processed rows)
    debug_every: int = 500

    # If True, treat strings like "0" as numeric zeros.
    coerce_numeric: bool = True


DEFAULT_CONFIG = FilterConfig()


# -----------------------------
# Helpers
# -----------------------------

def _is_nan(x: Any) -> bool:
    try:
        return x != x
    except Exception:
        return False


def _to_float(x: Any) -> Optional[float]:
    if x is None:
        return None
    if isinstance(x, bool):
        return float(int(x))
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, str):
        s = x.strip()
        if not s:
            return None
        try:
            return float(s)
        except Exception:
            return None
    return None


def _get(row: Any, field: str) -> Any:
    # dict
    if isinstance(row, dict):
        return row.get(field)

    # pandas Series
    if pd is not None:
        try:
            if isinstance(row, pd.Series):
                return row.get(field, None)
        except Exception:
            pass

    # mapping-like
    if hasattr(row, "get") and callable(getattr(row, "get")):
        try:
            return row.get(field)
        except Exception:
            pass

    return getattr(row, field, None)


def _as_records(data: Any) -> List[Dict[str, Any]]:
    """
    Convert input into list[dict].
    Prevents the DataFrame iteration bug (iterating yields column names).
    """
    if data is None:
        return []

    if isinstance(data, list) and (len(data) == 0 or isinstance(data[0], dict)):
        return data  # type: ignore

    if isinstance(data, dict):
        return [data]

    if pd is not None:
        try:
            if isinstance(data, pd.DataFrame):
                return data.to_dict("records")
            if isinstance(data, pd.Series):
                return [data.to_dict()]
        except Exception:
            pass

    if isinstance(data, Iterable) and not isinstance(data, (str, bytes)):
        out: List[Dict[str, Any]] = []
        for item in data:
            if isinstance(item, dict):
                out.append(item)
            else:
                d = getattr(item, "__dict__", None)
                if isinstance(d, dict):
                    out.append(d)
        return out

    return []


def _spread_pct(bid: Optional[float], ask: Optional[float]) -> Optional[float]:
    if bid is None or ask is None:
        return None
    if bid <= 0 or ask <= 0:
        return None
    mid = (bid + ask) / 2.0
    if mid <= 0:
        return None
    return (ask - bid) / mid


def _parse_date_any(x: Any) -> Optional[date]:
    """
    Best-effort parse:
      - datetime/date objects
      - ISO-ish strings: 'YYYY-MM-DD', 'YYYYMMDD', 'YYYY-MM', 'YYYY-MM-DDTHH:MM:SS'
    """
    if x is None or _is_nan(x):
        return None

    if isinstance(x, date) and not isinstance(x, datetime):
        return x

    if isinstance(x, datetime):
        return x.date()

    if isinstance(x, str):
        s = x.strip()
        if not s:
            return None

        # Try ISO datetime/date
        try:
            # handles 'YYYY-MM-DD' and 'YYYY-MM-DDTHH:MM:SS...'
            return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
        except Exception:
            pass

        # Try YYYYMMDD
        if len(s) == 8 and s.isdigit():
            try:
                return date(int(s[0:4]), int(s[4:6]), int(s[6:8]))
            except Exception:
                return None

        # Try YYYY-MM (assume 1st)
        if len(s) == 7 and s[4] == "-":
            try:
                return date(int(s[0:4]), int(s[5:7]), 1)
            except Exception:
                return None

    return None


def _dte_from_expiry(row: Any) -> Optional[int]:
    """
    Compute DTE like Notion should: dateBetween(now(), Expiry, "days")
    i.e. (Expiry - today).days
    """
    expiry_raw = _get(row, "expiry") or _get(row, "Expiry")
    exp = _parse_date_any(expiry_raw)
    if exp is None:
        return None
    return (exp - date.today()).days


def _get_open_interest(row: Any, coerce: bool) -> Optional[float]:
    """
    Try common keys. We want to standardise on 'openInterest' in Notion/code.
    """
    for k in ("openInterest", "open_interest", "OpenInterest", "oi", "OI"):
        v = _get(row, k)
        if v is None or _is_nan(v):
            continue
        f = _to_float(v) if coerce else (float(v) if isinstance(v, (int, float)) else None)
        if f is not None:
            return f
    return None


def _get_volume(row: Any, coerce: bool) -> Optional[float]:
    for k in ("volume", "vol", "Volume"):
        v = _get(row, k)
        if v is None or _is_nan(v):
            continue
        f = _to_float(v) if coerce else (float(v) if isinstance(v, (int, float)) else None)
        if f is not None:
            return f
    return None


# -----------------------------
# Core filtering
# -----------------------------

def passes_filters(row: Any, cfg: FilterConfig) -> Tuple[bool, str]:
    mode = cfg.filter_mode

    oi = _get_open_interest(row, cfg.coerce_numeric)
    vol = _get_volume(row, cfg.coerce_numeric)

    # Mode rules
    if mode == "equity":
        if oi is None or oi <= 0:
            return False, "oi<=0_or_missing"
        if vol is None or vol <= 0:
            return False, "vol<=0_or_missing"
    elif mode == "index":
        if oi is None or oi <= 0:
            return False, "oi<=0_or_missing"
        # volume optional
    else:
        # Unknown mode: don't kill flow, but flag it.
        return True, "mode_unknown_passthrough"

    # DTE filter (computed correctly)
    dte_calc = _dte_from_expiry(row)
    if cfg.require_expiry_for_dte and dte_calc is None:
        return False, "expiry_missing"
    if dte_calc is not None:
        if cfg.dte_min is not None and dte_calc < cfg.dte_min:
            return False, f"dte<{cfg.dte_min}"
        if cfg.dte_max is not None and dte_calc > cfg.dte_max:
            return False, f"dte>{cfg.dte_max}"

    # Spread filter (only when bid/ask are both sane)
    if cfg.max_spread_pct is not None:
        bid = _to_float(_get(row, "bid"))
        ask = _to_float(_get(row, "ask"))
        sp = _spread_pct(bid, ask)
        if sp is not None and sp > cfg.max_spread_pct:
            return False, f"spread>{cfg.max_spread_pct:.2f}"

    return True, ""


def apply_filters(md_df: Any, cfg: FilterConfig = DEFAULT_CONFIG):
    """
    Returns:
      - pandas DataFrame (if pandas available) else list[dict]

    Also prints reject counters every cfg.debug_every rows.
    """
    records = _as_records(md_df)
    kept: List[Dict[str, Any]] = []

    rejected_counts: Dict[str, int] = {}
    processed = 0

    for r in records:
        processed += 1
        ok, reason = passes_filters(r, cfg)
        if ok:
            kept.append(r)
        else:
            rejected_counts[reason] = rejected_counts.get(reason, 0) + 1

        if cfg.debug_every > 0 and processed % cfg.debug_every == 0:
            _print_debug(processed, len(kept), rejected_counts, cfg)

    _print_debug(processed, len(kept), rejected_counts, cfg, final=True)

    if pd is not None:
        try:
            return pd.DataFrame(kept)
        except Exception:
            return kept
    return kept


def _print_debug(processed: int, kept: int, rejected: Dict[str, int], cfg: FilterConfig, final: bool = False) -> None:
    if processed == 0:
        return
    tag = "FINAL" if final else "DBG"
    rej_total = sum(rejected.values())
    top = sorted(rejected.items(), key=lambda x: x[1], reverse=True)[:8]
    top_str = ", ".join([f"{k}={v}" for k, v in top]) if top else "none"
    print(f"[filters:{tag}] mode={cfg.filter_mode} processed={processed} kept={kept} rejected={rej_total} top_reasons={top_str}")
