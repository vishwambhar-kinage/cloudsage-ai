"""Rule-based root cause analysis. Pure functions, no AWS calls."""
import re

def analyze(metric, evidence):
    diag = evidence.get("diagnostics", "")
    low = diag.lower()
    changes = evidence.get("changes", [])

    def result(cause, action, proof):
        return {"root_cause": cause, "action": action, "evidence": proof,
                "recent_changes": changes}

    if metric == "StatusCheckFailed_Instance":
        return result("Guest OS is failing the EC2 instance status check",
                      "reboot", "StatusCheckFailed_Instance alarm")
    if metric == "StatusCheckFailed_System":
        return result("Problem in the underlying AWS host or network",
                      "none", "StatusCheckFailed_System alarm")
    if not diag:
        return result("Unknown: diagnostics could not be collected", "none", "SSM unavailable")
    if metric == "DiskUsedPercent":
        return result("Root volume is filling up", "clean_disk", "Disk usage alarm")
    if metric == "ServiceUp":
        if "no space left on device" in low:
            return result("nginx failed because the disk is full", "clean_disk",
                          "'No space left on device' in diagnostics")
        config = low.split("--- config ---")[-1].split("--- disk ---")[0]
        if "test failed" in config:
            return result("Invalid nginx configuration", "none", "nginx -t failed")
        if "out of memory" in low or "oom-kill" in low:
            return result("A process was killed for lack of memory", "restart_service",
                          "OOM message in logs")
        return result("nginx stopped or crashed", "restart_service",
                      "Service inactive, config test passed")
    if metric == "CPUUtilization":
        return result("Sustained high CPU; see top processes in the report",
                      "none", "CPU alarm")
    return result("No rule for this metric", "none", metric)


def confidence(metric, report, evidence):
    """Score from 0 to 100 based on which evidence supports the diagnosis."""
    score = 30  # the alarm itself
    if evidence.get("diagnostics"):
        score += 30
    if report["root_cause"].startswith(("Unknown", "No rule", "Sustained")):
        return score
    if evidence.get("diagnostics") or metric.startswith("StatusCheckFailed"):
        score += 30
    if report.get("recovery_status") == "Success":
        score += 10
    return score


SECRETS = [
    r"(?i)(password|passwd|secret|token|api[_-]?key|authorization)(\s*[=:]\s*)(bearer\s+)?\S+",
    r"AKIA[0-9A-Z]{16}",
    r"gh[pousr]_[A-Za-z0-9]{20,}",
    r"sk-[A-Za-z0-9_-]{20,}",
]


def redact(text):
    text = re.sub(SECRETS[0], r"\1\2[REDACTED]", text)
    for pattern in SECRETS[1:]:
        text = re.sub(pattern, "[REDACTED]", text)
    return text
