<<<<<<< HEAD
# CloudSage AI
**Autonomous Cloud Incident RCA & Resolution Assistant**

> Rules find the cause and choose the recovery. AI only explains the evidence and never runs commands.

An event-driven AWS system that investigates a server incident, identifies a probable root cause with clear rules,
attempts a safe recovery, verifies it and reports the result.

## Problem
An alarm says something is wrong, but not why. Checking the service, disk, logs and recent changes by hand
repeats for common failures and delays recovery.

## Architecture
```mermaid
flowchart TD
    EC2[EC2 server] --> CW[CloudWatch alarms]
    CW --> EB[EventBridge] --> Q[SQS queue]
    Q -.failed 3 times.-> DLQ[Dead-letter queue]
    Q --> L[Lambda]
    CT[CloudTrail] --> L
    L <-->|custom SSM documents| EC2
    L <--> DB[DynamoDB history]
    GH[GitHub commits] --> L
    L <--> AI[Claude API summary]
    L --> N[SNS email and Teams]
    L --> S3[S3 report]
```

## Features
- Rule-based root cause analysis with an evidence-based confidence score
- AI summary of the evidence, with common secret patterns removed first
- Recovery limited to approved SSM documents
- Stops automatic recovery after 3 attempts in 30 minutes
- Retries through SQS without repeating a recovery
- Incident history in DynamoDB (kept 30 days) and reports in S3
- Recent GitHub commits added as context
- Tests and template checks in GitHub Actions

## Analysis and recovery rules
| Incident | Probable cause | Action |
|---|---|---|
| nginx down, config test passes | Stopped or crashed | Restart |
| nginx down, config test fails | Invalid configuration | Manual |
| Out-of-memory message | Process killed | Restart |
| Disk at 85% or more | Volume filling up | Clean demo files and old logs |
| High CPU | Sustained load | Manual |
| Instance status check failed | Guest OS problem | Reboot |
| System status check failed | AWS host or network | Manual |

## Design decisions
- **Rules instead of AI for actions:** predictable and testable.
- **Manual handling when unsure:** a bad config or high CPU is reported, not "fixed".
- **Systems Manager instead of SSH:** no inbound ports or keys on the server.

## Project structure
    src/app.py            Lambda workflow
    src/rca.py            Rules, confidence score, redaction
    src/integrations.py   AI, GitHub and Teams
    tests/                Tests with fake AWS clients
    template.yaml         AWS SAM infrastructure
    deploy.sh             Deploys using values from .env

## Deploy (AWS CloudShell)
    cp .env.example .env
    nano .env
    bash deploy.sh

Confirm the SNS email, then wait about 5 minutes. AWS and AI API usage can cost money.
`.env` is ignored by Git: never commit it.

## Try it (connect with Session Manager)
| Incident | Command | Expected |
|---|---|---|
| Service down | `sudo systemctl stop nginx` | Restarted |
| Bad config | `echo 'bad;' \| sudo tee /etc/nginx/conf.d/bad.conf; sudo systemctl stop nginx` | Manual action |
| Disk full | check `df -h /`, then `sudo fallocate -l 5G /var/tmp/demo-fill` (size it to pass 85%) | Cleaned |

After the bad config test: `sudo rm /etc/nginx/conf.d/bad.conf; sudo systemctl start nginx`

## Run tests
    pip install -r requirements-dev.txt
    python -m pytest

## Security
- No inbound ports on the server.
- Lambda can run only this project's SSM documents, on the demo instance.
- Keys are stored encrypted in Parameter Store.
- Diagnostics are sent to the AI provider when a key is set. Redaction is pattern-based and not complete.

## Limitations
- One demo instance and nginx only.
- An alarm must return to OK before it triggers again.
- Commits are context only; they are not analyzed against code.

## Clean up
Empty the report bucket, run `sam delete --stack-name cloudsage-ai`, and delete the `/cloudsage/` parameters.
=======
# cloudsage-ai
AI-powered AWS incident management platform for automated failure detection, root cause analysis, AI-generated incident summaries, and intelligent recovery recommendations with human approval.
>>>>>>> 84d54aa6d036b1d76d83430b33984392d2748eff
