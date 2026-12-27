# CloudSage AI
**Autonomous Cloud Incident RCA & Resolution Assistant**

![CI](https://github.com/vishwambhar-kinage/cloudsage-ai/actions/workflows/ci.yml/badge.svg)

An event-driven AWS system that investigates server incidents, finds a probable root cause, runs a safe recovery,
verifies it and explains the evidence with AI.

> **Design principle:** rules decide, AI explains. The language model never chooses or runs a command.

`AWS Lambda` `EventBridge` `SQS` `DynamoDB` `Systems Manager` `CloudWatch` `AWS SAM` `Python` `Claude API` `GitHub Actions`

## The problem
An alarm says *something* is wrong, not *why*. An engineer has to check the service, disk, logs and recent changes,
apply a fix and tell the team. For common failures these steps repeat and delay recovery.

## Architecture
```mermaid
flowchart TD
    subgraph Monitor
        EC2[EC2 server: nginx] -->|metrics| CW[CloudWatch alarms]
    end
    subgraph Ingest
        CW --> EB[EventBridge] --> Q[SQS queue]
        Q -.after 3 failures.-> DLQ[Dead-letter queue]
    end
    subgraph Investigate
        Q --> L[Lambda]
        L <-->|custom SSM documents| SSM[Systems Manager]
        CT[CloudTrail changes] --> L
        GH[GitHub commits] --> L
        L <--> DB[(DynamoDB history)]
        L <--> AI[Claude API]
    end
    subgraph Report
        L --> SNS[SNS email]
        L --> T[Microsoft Teams]
        L --> S3[(S3 reports)]
    end
    SSM <--> EC2
```

## Incident lifecycle
```mermaid
sequenceDiagram
    participant A as Alarm
    participant L as Lambda
    participant S as Server
    participant E as Engineer
    A->>L: Event through EventBridge and SQS
    L->>S: Collect diagnostics
    L->>L: Redact secrets, apply rules
    alt Safe to recover
        L->>S: Run approved SSM document
        S-->>L: Result
    else Unsafe or unknown
        L->>L: Mark for manual action
    end
    L->>L: Score confidence, add AI summary
    L->>E: Email, Teams and S3 report
```

## Root cause rules
| Incident | Trigger | Probable cause | Action |
|---|---|---|---|
| Service down, config valid | nginx not active | Stopped or crashed | Restart |
| Service down, config invalid | `nginx -t` fails | Bad configuration | Manual |
| Out of memory | Recent kernel message | Process killed | Restart |
| Disk pressure | Usage 85% or more | Volume filling | Clean demo files and old logs |
| High CPU | Above 80% for 10 minutes | Sustained load | Manual |
| Instance check failed | 3 failed minutes | Guest OS problem | Reboot |
| System check failed | 3 failed minutes | AWS host or network | Manual |

## Evidence-based confidence score
The score comes from the evidence, not from the AI.

| Evidence | Points |
|---|---|
| CloudWatch alarm | 30 |
| Server diagnostics collected | 30 |
| A rule matched a specific cause | 30 |
| Recovery succeeded | 10 |

## Engineering decisions
| Decision | Why |
|---|---|
| SQS between EventBridge and Lambda | Retries and a dead-letter queue, so failed events are kept |
| Each event is claimed in DynamoDB | A retry never repeats a recovery |
| Stop after 3 recoveries in 30 minutes | Prevents restart loops |
| Custom SSM documents | Lambda cannot send arbitrary shell commands |
| AI, GitHub and Teams are optional | Their failure does not block recovery or the email report |

## Security
- No inbound ports on the server; access is through Session Manager.
- IAM permissions limited to this project's resources where AWS allows it.
- API keys stored encrypted in Parameter Store, never in Git.
- Common secret patterns are redacted before diagnostics are stored or sent to the AI (not a complete filter).

## Project structure
```
src/app.py            Incident workflow
src/rca.py            Rules, confidence score, redaction
src/integrations.py   AI, GitHub and Teams
template.yaml         AWS SAM infrastructure
deploy.sh             Deploys using values from .env
tests/                Tests with fake AWS clients
.github/workflows/    Tests and template checks
```

## Deploy (AWS CloudShell, Mumbai region)
```bash
git clone https://github.com/vishwambhar-kinage/cloudsage-ai.git
cd cloudsage-ai
cp .env.example .env
nano .env
bash deploy.sh
```
Confirm the SNS email, then wait about 5 minutes. AWS and AI API usage can cost money.

## Demo (connect with Session Manager)
| Incident | Command | Expected |
|---|---|---|
| Service down | `sudo systemctl stop nginx` | Restarted |
| Bad config | `echo 'bad;' \| sudo tee /etc/nginx/conf.d/bad.conf; sudo systemctl stop nginx` | Manual action |
| Disk full | `sudo fallocate -l 5G /var/tmp/demo-fill` (check `df -h /` first) | Cleaned |

After the bad config test: `sudo rm /etc/nginx/conf.d/bad.conf; sudo systemctl start nginx`

## Testing
```bash
pip install -r requirements-dev.txt
AWS_DEFAULT_REGION=ap-south-1 python -m pytest
cfn-lint template.yaml
```
Tests cover the rules, redaction and the Lambda workflow with fake AWS clients.

## Limitations
- One demo instance and nginx only.
- An alarm must return to OK before it triggers again.
- GitHub commits are context only and are not matched against code.

## Future scope
- Application error analysis with source-code correlation
- Human approval step for risky actions
- More services and multiple instances

## Clean up
Empty the report bucket, run `sam delete --stack-name cloudsage-ai`, and delete the `/cloudsage/` parameters.

## Author
**Vishwambhar Kinage** · [GitHub](https://github.com/vishwambhar-kinage)
