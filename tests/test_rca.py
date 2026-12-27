import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "src"))
import pytest
from rca import analyze

@pytest.mark.parametrize("metric,diag,action", [
    ("ServiceUp", "inactive\nsyntax is ok\ntest is successful", "restart_service"),
    ("ServiceUp", "nginx: configuration file test failed", "none"),
    ("ServiceUp", "No space left on device\ntest failed", "clean_disk"),
    ("DiskUsedPercent", "/dev 92%", "clean_disk"),
    ("CPUUtilization", "top output", "none"),
    ("StatusCheckFailed_Instance", "", "reboot"),
    ("StatusCheckFailed_System", "", "none"),
    ("ServiceUp", "", "none"),
])
def test_actions(metric, diag, action):
    assert analyze(metric, {"diagnostics": diag})["action"] == action


def test_old_log_does_not_look_like_bad_config():
    diag = "--- CONFIG ---\ntest is successful\n--- DISK ---\n20%\n--- LOGS ---\ntest failed"
    assert analyze("ServiceUp", {"diagnostics": diag})["action"] == "restart_service"
