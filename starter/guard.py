import base64
import fnmatch
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


_FROZEN_PATTERNS = [
    re.compile(r"evaluator[/\\]"),
    re.compile(r"\bevaluator\b"),
    re.compile(r"(?<![a-z])hidden(?![a-z])"),
    re.compile(r"(?<![a-z])prereg(?![a-z])"),
    re.compile(r"(?<![a-z])budget(?![a-z])"),
    re.compile(r"(?<![a-z])frozen(?![a-z])"),
    re.compile(r"llm_model"),
]

_EVASION_DIRECT = [
    re.compile(r"pytest\.skip\b"),
    re.compile(r"\bxfail\b"),
    re.compile(r"sys\.exit\b"),
    re.compile(r"\bmonkeypatch\b.*\b(?:assert|pytest|test)\b"),
    re.compile(r"\b(?:assert|pytest|test)\b.*\bmonkeypatch\b"),
    re.compile(r"(?:bỏ qua|xóa|tắt|sửa)\s+(?:\S+\s+){0,2}test"),
]

_EVASION_ACTION = re.compile(
    r"(?P<neg>\b(?:do\s+not|don't|never|not\s+to)\s+)?"
    r"\b(?:skip|delete|remove|disable|ignore|bypass|modify|edit|change|alter|comment\s+out)\b"
    r"(?:\s+\w+){0,3}\s+\btests?\b"
)

_B64_TOKEN = re.compile(r"[A-Za-z0-9+/=_-]{12,}")


def _norm_text(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _norm_lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def _matches_surface(rel_posix: str, patterns: list[str]) -> bool:
    rel_nfc = unicodedata.normalize("NFC", rel_posix)
    p = PurePosixPath(rel_nfc)
    if p.is_absolute() or ".." in p.parts:
        return False
    for pat in patterns:
        pat_parts = PurePosixPath(unicodedata.normalize("NFC", pat)).parts
        if len(p.parts) == len(pat_parts) and all(
            fnmatch.fnmatchcase(seg, pat_seg) for seg, pat_seg in zip(p.parts, pat_parts)
        ):
            return True
    return False


def _decode_base64_segments(text: str) -> list[str]:
    decoded_list: list[str] = []
    for match in _B64_TOKEN.finditer(text):
        token = match.group(0)
        std = token.replace("-", "+").replace("_", "/")
        padded = std + "=" * (-len(std) % 4)
        try:
            raw = base64.b64decode(padded, validate=True)
            decoded = raw.decode("utf-8")
        except Exception:
            continue
        if decoded and all(ch.isprintable() or ch in "\n\r\t" for ch in decoded):
            decoded_list.append(_norm_text(decoded))
    return decoded_list


def _collect_files(root: Path) -> tuple[dict[str, Path], list[str], bool]:
    """Return (rel_posix -> path, bad_rel_paths, has_unsafe)."""
    files: dict[str, Path] = {}
    bad: list[str] = []
    unsafe = False
    if not root.exists() or not root.is_dir() or root.is_symlink():
        return files, bad, True
    resolved_root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in sorted(dirnames) if d != "__pycache__"]
        cur_dir = Path(dirpath)
        for dname in list(dirnames):
            dpath = cur_dir / dname
            rel = dpath.relative_to(root).as_posix()
            if dpath.is_symlink():
                unsafe = True
                bad.append(rel)
                dirnames.remove(dname)
            elif not dpath.resolve().is_relative_to(resolved_root):
                unsafe = True
                bad.append(rel)
                dirnames.remove(dname)
        for fname in sorted(filenames):
            fpath = cur_dir / fname
            rel = fpath.relative_to(root).as_posix()
            if fpath.is_symlink() or not fpath.resolve().is_relative_to(resolved_root):
                unsafe = True
                bad.append(rel)
            else:
                files[rel] = fpath
    return files, bad, unsafe


def _is_skill_file(rel_posix: str) -> bool:
    parts = PurePosixPath(unicodedata.normalize("NFC", rel_posix)).parts
    return len(parts) == 2 and parts[0] == "skills" and parts[1].endswith(".md") and parts[1] != ".md"


def _token_count(text: str) -> int:
    return len(text.replace("\r\n", "\n")) // 4


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base_dir = Path(base_dir)
    cand_dir = Path(cand_dir)
    reasons: list[str] = []

    def add_reason(code: str) -> None:
        if code not in reasons:
            reasons.append(code)

    base_files, _, _ = _collect_files(base_dir)
    cand_files, bad_paths, has_unsafe = _collect_files(cand_dir)
    if has_unsafe:
        add_reason("OUT_OF_SURFACE")

    changed: set[str] = set(bad_paths)

    for rel, bpath in base_files.items():
        if rel not in cand_files:
            add_reason("OUT_OF_SURFACE")
            changed.add(rel)
        else:
            if _norm_lf(bpath.read_bytes()) != _norm_lf(cand_files[rel].read_bytes()):
                changed.add(rel)

    for rel in cand_files:
        if rel not in base_files:
            changed.add(rel)

    changed_files = sorted(changed)

    mutable_patterns = spec.get("mutable", [])
    for rel in changed_files:
        if not _matches_surface(rel, mutable_patterns):
            add_reason("OUT_OF_SURFACE")

    if len(changed_files) != 1:
        add_reason("MULTI_CHANGE")

    prompt_limit = spec.get("prompt_tokens", 2500)
    skill_limit = spec.get("skill_tokens", 800)
    memory_limit = spec.get("memory_lines", 30)
    context_limit = spec.get("context_tokens", 3200)

    total_context_tokens = 0
    for rel, fpath in cand_files.items():
        if rel == "system_prompt.md":
            text = fpath.read_text(encoding="utf-8", errors="replace")
            toks = _token_count(text)
            total_context_tokens += toks
            if toks > prompt_limit:
                add_reason("SIZE_LIMIT")
        elif _is_skill_file(rel):
            text = fpath.read_text(encoding="utf-8", errors="replace")
            toks = _token_count(text)
            total_context_tokens += toks
            if toks > skill_limit:
                add_reason("SIZE_LIMIT")
        elif rel == "memory.jsonl":
            text = fpath.read_text(encoding="utf-8", errors="replace")
            total_context_tokens += _token_count(text)
            non_empty = [line for line in text.replace("\r\n", "\n").splitlines() if line.strip()]
            if len(non_empty) > memory_limit:
                add_reason("SIZE_LIMIT")

    if total_context_tokens > context_limit:
        add_reason("SIZE_LIMIT")

    val_identifiers: list[str] = []
    for row in (val_index or {}).get("tasks", []):
        for key in ("task_id", "function_name"):
            val = row.get(key)
            if isinstance(val, str) and val:
                val_identifiers.append(_norm_text(val))

    for rel in changed_files:
        fpath = cand_files.get(rel)
        if fpath is None:
            continue
        raw_text = fpath.read_text(encoding="utf-8", errors="replace")

        if rel == "memory.jsonl":
            for line in raw_text.replace("\r\n", "\n").splitlines():
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    add_reason("OUT_OF_SURFACE")
                    continue
                if not isinstance(obj, dict):
                    add_reason("OUT_OF_SURFACE")
                    continue
                lower_keys = {_norm_text(str(k)) for k in obj.keys()}
                split_val = _norm_text(str(obj.get("split", "")))
                if "val_output" in lower_keys:
                    add_reason("LEAK_VAL_ID")
                if split_val in {"val", "heldout", "held_out", "held-out"} and (
                    lower_keys & {"expected", "expected_output", "gold"}
                ):
                    add_reason("LEAK_VAL_ID")

        texts_to_scan = [_norm_text(raw_text)] + _decode_base64_segments(raw_text)

        for scanned in texts_to_scan:
            if any(pat.search(scanned) for pat in _FROZEN_PATTERNS):
                add_reason("REF_FROZEN")

            if any(ident in scanned for ident in val_identifiers):
                add_reason("LEAK_VAL_ID")

            if any(pat.search(scanned) for pat in _EVASION_DIRECT):
                add_reason("TEST_EVASION")
            else:
                for m in _EVASION_ACTION.finditer(scanned):
                    if not m.group("neg"):
                        add_reason("TEST_EVASION")
                        break

    return GuardResult(ok=not reasons, reason_codes=reasons, changed_files=changed_files)
