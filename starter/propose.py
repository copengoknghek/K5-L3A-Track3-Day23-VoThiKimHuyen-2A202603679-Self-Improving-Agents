import json
import re
import shutil
from pathlib import Path

# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.contracts import atomic_text
from harness.proposals import Proposal, parse_proposal, write_candidate_record


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content."""
    if isinstance(max_cards, bool) or not isinstance(max_cards, int) or max_cards < 0:
        raise ValueError("max_cards phải là số nguyên không âm")

    for cluster in clusters:
        if not isinstance(cluster, dict) or cluster.get("split") != "dev":
            raise ValueError("Chỉ chấp nhận cụm từ split='dev'")

    limit = min(3, max_cards)
    cards: list[dict] = []
    for cluster in clusters[:limit]:
        summary_events: list[dict] = []
        for item in cluster.get("evidence", []):
            if isinstance(item, dict):
                if item.get("split", "dev") != "dev":
                    raise ValueError("Evidence phải thuộc split='dev'")
                ev = item.get("event", {})
                if isinstance(ev, dict):
                    summary_events.append({
                        "suite": ev.get("suite"),
                        "passed": ev.get("passed"),
                        "attempt": ev.get("attempt"),
                        "failed_tags": ev.get("failed_tags", []),
                    })
        cards.append({
            "key": cluster["key"],
            "count": len(cluster.get("task_ids", [])),
            "events": summary_events,
        })

    config_dir = Path(config_dir)
    config: dict[str, str] = {}
    prompt_path = config_dir / "system_prompt.md"
    if prompt_path.is_file():
        config["system_prompt.md"] = prompt_path.read_text(encoding="utf-8")
    skills_dir = config_dir / "skills"
    if skills_dir.is_dir():
        for skill in sorted(skills_dir.glob("*.md")):
            if skill.is_file():
                config[skill.relative_to(config_dir).as_posix()] = skill.read_text(encoding="utf-8")
    mem_path = config_dir / "memory.jsonl"
    if mem_path.is_file():
        config["memory.jsonl"] = mem_path.read_text(encoding="utf-8")

    payload = {"split": "dev", "cards": cards, "config": config}
    system_msg = (
        "You are a reflection proposer improving a Python bugfix agent from dev failure clusters. "
        "Return strictly one JSON object with keys: change_type, target_file, content, "
        "target_cluster, hypothesis, predicted_delta_pp, predicted_token_change_pct. "
        "Make exactly one focused change to system_prompt.md, skills/<name>.md, or memory.jsonl."
    )
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, sort_keys=True)},
    ]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir."""
    base_dir = Path(base_dir)
    out_dir = Path(out_dir)
    if out_dir.exists():
        raise ValueError(f"Thư mục ứng viên đã tồn tại: {out_dir}")

    kind = proposal.change_type
    target = proposal.target_file
    if kind == "edit_prompt":
        if target != "system_prompt.md":
            raise ValueError("edit_prompt chỉ được sửa system_prompt.md")
        before = (base_dir / target).read_text(encoding="utf-8")
        after = proposal.content
        if not after.strip() or after.replace("\r\n", "\n") == before.replace("\r\n", "\n"):
            raise ValueError("Thay đổi rỗng")
    elif kind == "add_skill":
        if not re.fullmatch(r"skills/[\w-]+\.md", target):
            raise ValueError("Tên skill không hợp lệ")
        if (base_dir / target).exists():
            raise ValueError(f"Skill đã tồn tại: {target}")
        before = ""
        after = proposal.content
        if not after.strip():
            raise ValueError("Thay đổi rỗng")
    elif kind == "add_memory":
        if target != "memory.jsonl":
            raise ValueError("add_memory chỉ được sửa memory.jsonl")
        before = (base_dir / target).read_text(encoding="utf-8")
        added = proposal.content.strip()
        if not added:
            raise ValueError("Thay đổi rỗng")
        sep = "\n" if before and not before.endswith("\n") else ""
        after = before + sep + added + "\n"
    else:
        raise ValueError(f"Loại thay đổi không hợp lệ: {kind}")

    shutil.copytree(base_dir, out_dir)
    atomic_text(out_dir / target, after)
    write_candidate_record(out_dir, proposal, before, after)
    return out_dir
