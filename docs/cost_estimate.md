# Cost estimate (AWS, us-east-2)

The team's cost estimate for the ECS Express Mode deployment of v1.5. Rounding: each row is shown in cents; totals are summed from the unrounded values.

## Table 1: Prices used (US East (Ohio), read 2026-12-09)

| Item | Price | Source |
|---|---|---|
| Fargate vCPU (Linux/X86) | $0.04048 per vCPU-hour | aws.amazon.com/fargate/pricing |
| Fargate memory (Linux/X86) | $0.004445 per GB-hour | aws.amazon.com/fargate/pricing |
| Fargate ephemeral storage | first 20 GB included | aws.amazon.com/fargate/pricing |
| Application Load Balancer | $0.0225 per ALB-hour | aws.amazon.com/elasticloadbalancing/pricing |
| ALB LCU | $0.008 per LCU-hour | aws.amazon.com/elasticloadbalancing/pricing |
| Public IPv4 (in-use) | $0.005 per address-hour | aws.amazon.com/vpc/pricing |
| Data transfer out to internet | first 100 GB/month free, then $0.09/GB | aws.amazon.com/ec2/pricing/on-demand |
| ECR Standard storage | $0.10 per GB-month | aws.amazon.com/ecr/pricing |
| CloudWatch Logs | $0.50 per GB ingested (5 GB/month free), $0.03 per GB-month stored (compressed, 0.15 ratio) | aws.amazon.com/cloudwatch/pricing |

## Table 2: Measured inputs

| Input | Value | How measured |
|---|---|---|
| Task size | 0.5 vCPU, 1 GB, Linux/X86_64, Fargate | aws ecs describe-task-definition / describe-tasks |
| Public IPv4 | 3 on the ALB (us-east-2a, 2b, 2c), plus 1 per task | aws ec2 describe-network-interfaces |
| ECR images | 4 (v1, v2, v3, v1.5) = 617,162,671 bytes = 0.5748 GB | aws ecr describe-images |
| /triage response (10 delays) | 1,690 bytes | curl on AWS URL, 2026-12-09 |
| Log bytes | 144 bytes per /triage request; 60 bytes per ALB health check (21,600 bytes per task-hour) | CloudWatch log group of the service |
| Throughput per container at p95 300 ms | 19.5 req/s (50 users) | load test, docs/load_test_results.md |

## Table 3: Demo deployment (Dec 9, 8:44 PM → Dec 10, ~3:30 PM = 18.77 h)

| Line item | Unit price | Quantity | Hours | Cost |
|---|---|---|---|---|
| Fargate vCPU | $0.04048 / vCPU-hr | 0.5 vCPU | 18.77 | $0.38 |
| Fargate memory | $0.004445 / GB-hr | 1 GB | 18.77 | $0.08 |
| ALB-hours | $0.0225 / ALB-hr | 1 | 19 (partial hours billed as full) | $0.43 |
| Public IPv4 (ALB) | $0.005 / IP-hr | 3 | 18.77 | $0.28 |
| Public IPv4 (task) | $0.005 / IP-hr | 1 | 18.77 | $0.09 |
| LCU (upper bound) | $0.008 / LCU-hr | 1 | 18.77 | $0.15 |
| CloudWatch Logs | $0.50/GB ingest, $0.03/GB-month stored | 0.0004 GB | 18.77 | $0.00 |
| Data transfer, ephemeral storage | | | | $0 (within free amounts) |
| Total (estimate) | | | | $1.42 |
| Actual (Cost Explorer) | | | Dec 9 8:44 PM to Dec 11 ~7:07 PM | $2.25 before credits (ECS $0.82, ELB $0.77, public IPv4 $0.66, CloudWatch $0.00), $0.00 after credits |

## Table 4: Monthly, 1x (today's setup, 730 h, traffic 19.5 req/s)

| Line item | Unit price | Quantity | Hours | Cost |
|---|---|---|---|---|
| Fargate vCPU | $0.04048 | 0.5 vCPU | 730 | $14.78 |
| Fargate memory | $0.004445 | 1 GB | 730 | $3.24 |
| ALB-hours | $0.0225 | 1 | 730 | $16.43 |
| Public IPv4 (ALB) | $0.005 | 3 | 730 | $10.95 |
| Public IPv4 (task) | $0.005 | 1 | 730 | $3.65 |
| LCU (upper bound) | $0.008 | 1 | 730 | $5.84 |
| ECR storage | $0.10 / GB-month | 0.5748 GB | 1 month | $0.06 |
| CloudWatch Logs | ingest $0.50/GB (5 GB free), store $0.03/GB compressed | 6.89 GB | 730 | $0.97 ($0.94 + $0.03) |
| Data transfer | | | | $0 (under 100 GB) |
| Total | | | | $55.92 |

## Table 5: Monthly, 10x production

Peak traffic 195 req/s. Billed LCU = 7.8 ("new connections" dimension).

| Line item | A: Fixed (10 × 730 h) | B LOW (150 h × 10 + 580 h × 1) | B HIGH (200 h × 10 + 530 h × 1) |
|---|---|---|---|
| Task-hours | 7,300 | 2,080 | 2,530 |
| Fargate vCPU | $147.75 | $42.10 | $51.21 |
| Fargate memory | $32.45 | $9.25 | $11.25 |
| ALB-hours | $16.43 | $16.43 | $16.43 |
| Public IPv4 (ALB, 3) | $10.95 | $10.95 | $10.95 |
| Public IPv4 (tasks) | $36.50 | $10.40 | $12.65 |
| LCU | $45.55 | $14.00 | $16.72 |
| ECR storage | $0.06 | $0.06 | $0.06 |
| CloudWatch Logs | $32.25 (68.87 GB) | $4.65 (14.16 GB) | $7.02 (18.88 GB) |
| Data transfer out | $63.59 (806.58 GB) | $5.92 (165.74 GB) | $10.89 (220.98 GB) |
| Total per month | $385.52 | $113.74 | $137.17 |

## Table 6: Assumptions

| # | Assumption |
|---|---|
| 1 | List prices before credits, US East (Ohio), read 2026-12-09. AWS's always-free allowances are applied (100 GB data transfer out and 5 GB CloudWatch Logs per month, account-wide); no other free tier. |
| 2 | Version A assumes peak traffic (195 req/s) for all 730 hours, so it's a worst-case upper bound. |
| 3 | Version B counts data transfer and request logs only for peak hours, and assumes 1 LCU during the 1-task hours. |
| 4 | LCU uses the "new connections" dimension with every request opening a new connection (worst case); keep-alive would lower it. |
| 5 | ECR storage is the sum of image sizes; actual billed storage is lower because shared layers are stored once. |
| 6 | Demo hours use the planned deletion time (~3:30 PM Dec 10); update with the real time and compare with Cost Explorer. ALB is billed for 19 h because partial hours count as full hours. |
| 7 | The 19.5 req/s per container at p95 300 ms was measured on a local Docker container on a MacBook Air M3, not on a 0.5 vCPU Fargate task. A 0.5 vCPU task is likely slower, so 195 req/s may need more than 10 tasks; the 10x compute cost is a lower bound until we load-test on Fargate. |
| 8 | Each Fargate task has its own public IPv4 address (checked on the running task, 2026-12-09), billed per task-hour in addition to the ALB's 3 addresses. |
| 9 | CloudWatch Logs: measured 144 bytes per /triage request (2 lines) and 60 bytes per ALB health check (3 ALB nodes every 30 s = 21,600 bytes per task-hour). The 5 GB/month free tier is applied to ingestion only (it is shared with storage and queries, account-wide). Storage uses AWS's 0.15 compression ratio and covers one month; with "never expire" retention it keeps growing. |
| 10 | 1x traffic = one container's maximum, 19.5 req/s, so Table 4 is an upper bound. |
