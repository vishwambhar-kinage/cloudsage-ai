"""Runs the whole Lambda handler against fake AWS clients."""
import json, sys, pathlib
from unittest.mock import MagicMock
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "src"))
import app


def test_stopped_service_is_restarted_and_reported(monkeypatch):
    fake = {n: MagicMock() for n in ("ssm", "cloudtrail", "s3", "sns", "ec2")}
    db = MagicMock()
    db.get_item.return_value = {}
    db.query.return_value = {"Items": []}
    monkeypatch.setattr(app, "table", lambda: db)
    monkeypatch.setattr(app, "recent_commits", lambda: [])
    monkeypatch.setattr(app, "ai_summary", lambda r: "summary")
    monkeypatch.setattr(app, "notify_teams", lambda r: None)
    fake["ssm"].exceptions.InvocationDoesNotExist = KeyError
    fake["ssm"].send_command.return_value = {"Command": {"CommandId": "c1"}}
    fake["ssm"].get_command_invocation.return_value = {
        "Status": "Success",
        "StandardOutputContent": "--- CONFIG ---\ntest is successful\n--- DISK ---\n"}
    fake["cloudtrail"].lookup_events.return_value = {"Events": []}
    monkeypatch.setattr(app, "client", fake.__getitem__)
    monkeypatch.setattr(app.time, "sleep", lambda s: None)
    for key, value in (("INSTANCE_ID", "i-1"), ("REPORT_BUCKET", "b"), ("TOPIC_ARN", "t"),
                       ("DIAGNOSTICS_DOC", "d"), ("RESTART_DOC", "r"), ("CLEAN_DOC", "c")):
        monkeypatch.setenv(key, value)

    event = {"id": "e1", "time": "2026-01-01T00:00:00Z", "detail": {
        "alarmName": "demo-service-down", "configuration": {"metrics": [{"metricStat": {
            "metric": {"name": "ServiceUp", "dimensions": {"InstanceId": "i-1"}}}}]}}}
    record = {"body": json.dumps(event)}
    app.handler({"Records": [record]}, None)

    saved = json.loads(db.put_item.call_args.kwargs["Item"]["report"])
    assert saved["recovery_status"] == "Success"
    assert saved["confidence"] == 100
    assert fake["ssm"].send_command.call_count == 2
    fake["s3"].put_object.assert_called_once()
    fake["sns"].publish.assert_called_once()


def test_secrets_are_redacted():
    from rca import redact
    text = redact("password=hunter2 Authorization: Bearer abc123 AKIAABCDEFGHIJKLMNOP")
    assert "hunter2" not in text and "abc123" not in text and "AKIA" not in text
