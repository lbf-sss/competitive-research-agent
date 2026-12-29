"""Plan and describe incremental updates to a published research snapshot."""
from dataclasses import asdict
from hashlib import sha256
import json

from checks import CHECKS, INTERVENTIONS


STATUS_LABELS = {"documented": "官方文档描述", "limited": "部分证实", "unknown": "待验证"}


def fingerprint(value):
    normalized = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(normalized.encode()).hexdigest()


def check_inputs(evidence, version):
    return {
        check.id: fingerprint([version, asdict(check), evidence[check.id]])
        for check in CHECKS
    }


def plan_refresh(inputs, previous):
    prior = previous.get("check_inputs", {}) if previous else {}
    return {
        "refresh": [cid for cid, key in inputs.items() if prior.get(cid) != key],
        "reuse": [cid for cid, key in inputs.items() if prior.get(cid) == key],
    }


def changes_between(previous, current):
    old = previous.get("source_records", {}) if previous else {}
    return {
        "added": sorted(current.keys() - old.keys()),
        "removed": sorted(old.keys() - current.keys()),
        "modified": sorted(sid for sid in current.keys() & old.keys() if current[sid] != old[sid]),
    }


def render_changes(audit, previous):
    update = audit["refresh"]
    old = previous["validated"]["claims"] if previous else {}
    new = audit["validated"]["claims"]
    lines = [
        "# 竞品报告更新记录",
        "",
        f"本轮复核 {len(update['refresh'])} 项，复用 {len(update['reuse'])} 项。"
        f"策略判断{'已复核' if update['decision_refreshed'] else '沿用上轮'}。",
        "",
    ]
    for key, label in (("added", "新增来源"), ("modified", "修改来源"), ("removed", "移除来源")):
        values = update["sources"][key]
        if values:
            lines.append(f"- **{label}**　" + "、".join(values))
    if not previous:
        lines.append("- 本次为首次生成，建立对照快照。")
    elif not update["refresh"]:
        lines.append("- 检查项及其引用资料未变化。")
    if previous:
        old_priority = previous["validated"]["decision"]["priority"]
        new_priority = audit["validated"]["decision"]["priority"]
        lines.extend(["", f"**优先验证项**　上轮为「{INTERVENTIONS[old_priority]}」，"
                      f"本轮为「{INTERVENTIONS[new_priority]}」。"])
        labels = {check.id: f"{check.subject} · {check.dimension}" for check in CHECKS}
        for cid in update["refresh"]:
            before, after = old.get(cid), new[cid]
            lines.extend(["", f"## {labels[cid]}",
                          f"- 上轮　{STATUS_LABELS[before['status']] + ' · ' + before['text'] if before else '无'}",
                          f"- 本轮　{STATUS_LABELS[after['status']]} · {after['text']}",
                          "- 本轮依据　" + ("、".join(dict.fromkeys(
                              c["id"] for c in after["citations"]
                          )) or "证据不足，待验证")])
    return "\n".join(lines) + "\n"
