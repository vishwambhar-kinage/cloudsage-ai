import json
import os
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import boto3

from rca import analyze, confidence, redact
from integrations import ai_summary, notify_teams, recent_commits

@lru_cache
def client(name):
    return boto3.client(name)

def run_command(instance_id, document):
    """Run one of our SSM documents and wait for the result."""
    ssm = client("ssm")
    cid = ssm.send_command(
        InstanceIds=[instance_id], DocumentName=os.environ[document], TimeoutSeconds=60,
    )["Command"]["CommandId"]
    for _ in range(30):
        time.sleep(3)
        try:
            out = client("ssm").get_command_invocation(CommandId=cid, InstanceId=instance_id)
        except ssm.exceptions.InvocationDoesNotExist:
            continue
        if out["Status"] not in ("Pending", "InProgress", "Delayed"):
            return out["Status"], out["StandardOutputContent"]
    return "TimedOut", ""

def recent_changes(instance_id):
    events = client("cloudtrail").lookup_events(
        LookupAttributes=[{"AttributeKey": "ResourceName", "AttributeValue": instance_id}],
        StartTime=datetime.now(timezone.utc) - timedelta(hours=1), MaxResults=10,
    )["Events"]
    return [f"{e['EventName']} by {e.get('Username', 'unknown')} at {e['EventTime']:%H:%M:%S} UTC"
            for e in events]

def reboot_and_verify(instance_id):
    client("ec2").reboot_instances(InstanceIds=[instance_id])
    time.sleep(90)
    for _ in range(10):
        s = client("ec2").describe_instance_status(InstanceIds=[instance_id])["InstanceStatuses"]
        if s and s[0]["InstanceStatus"]["Status"] == "ok":
            return "Success"
        time.sleep(15)
    return "Unverified"

def safely(label, fn, default):
    try:
        return fn()
    except Exception as exc:  # evidence is best effort
        print(f"{label} failed: {exc}")
        return default

LOOP_LIMIT = 3  # automatic recoveries per alarm type in 30 minutes
ACTION_DOCUMENTS = {"restart_service": "RESTART_DOC", "clean_disk": "CLEAN_DOC"}


def table():
    return boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def too_many_attempts(instance_id, metric):
    since = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
    items = table().query(
        KeyConditionExpression="pk = :p",
        FilterExpression="#m = :m AND #c > :s AND #a = :a",
        ExpressionAttributeNames={"#m": "metric", "#c": "created", "#a": "attempted"},
        ExpressionAttributeValues={":p": instance_id, ":m": metric, ":s": since, ":a": True},
    )["Items"]
    return len(items) >= LOOP_LIMIT


def investigate(event, instance_id, metric):
    evidence = {"changes": safely("CloudTrail", lambda: recent_changes(instance_id), [])}
    if not metric.startswith("StatusCheckFailed"):
        raw = safely("Diagnostics", lambda: run_command(instance_id, "DIAGNOSTICS_DOC")[1], "")
        evidence["diagnostics"] = redact(raw)

    report = analyze(metric, evidence)
    action = report["action"]
    if action != "none" and too_many_attempts(instance_id, metric):
        action = report["action"] = "none"
        report["evidence"] += "; automatic recovery stopped after repeated attempts"

    if action == "none":
        status = "ManualActionNeeded"
    elif action == "reboot":
        status = safely("Reboot", lambda: reboot_and_verify(instance_id), "Failed")
    else:
        document = ACTION_DOCUMENTS[action]
        status = safely("Recovery", lambda: run_command(instance_id, document)[0], "Failed")

    report.update(alarm=event["detail"]["alarmName"], instance=instance_id,
                  recovery_status=status, time=event["time"],
                  diagnostics=evidence.get("diagnostics", ""))
    report["confidence"] = confidence(metric, report, evidence)
    report["recent_commits"] = safely("GitHub", recent_commits, [])
    report["ai_summary"] = safely("AI", lambda: ai_summary(report), "AI summary unavailable")
    return report


def process(event):
    metric = event["detail"]["configuration"]["metrics"][0]["metricStat"]["metric"]
    instance_id = metric["dimensions"]["InstanceId"]
    if instance_id != os.environ["INSTANCE_ID"]:
        raise ValueError(f"Instance not allowed: {instance_id}")

    key = {"pk": instance_id, "sk": event["id"]}
    saved = table().get_item(Key=key, ConsistentRead=True).get("Item")
    if saved and "report" in saved:  # retry after a failed notification
        report = json.loads(saved["report"])
    elif saved:  # an earlier attempt stopped midway: never repeat a recovery
        report = {"alarm": event["detail"]["alarmName"], "instance": instance_id,
                  "root_cause": "Earlier analysis was interrupted", "action": "none",
                  "recovery_status": "ManualActionNeeded", "confidence": 0,
                  "ai_summary": "Not generated"}
    else:
        now = datetime.now(timezone.utc)
        item = {**key, "metric": metric["name"], "created": now.isoformat(), "attempted": False,
                "expires": int((now + timedelta(days=30)).timestamp())}
        table().put_item(Item=item, ConditionExpression="attribute_not_exists(pk)")
        report = investigate(event, instance_id, metric["name"])
        table().put_item(Item={**item, "attempted": report["action"] != "none",
                               "report": json.dumps(report)})

    body = json.dumps(report, indent=2)
    print(body)
    client("s3").put_object(Bucket=os.environ["REPORT_BUCKET"],
                            Key=f"reports/{event['id']}.json", Body=body)
    client("sns").publish(TopicArn=os.environ["TOPIC_ARN"],
                          Subject=f"[{report['recovery_status']}] {report['alarm']}"[:100],
                          Message=body)
    safely("Teams", lambda: notify_teams(report), None)
    return report


def handler(event, context):
    for record in event["Records"]:
        process(json.loads(record["body"]))
