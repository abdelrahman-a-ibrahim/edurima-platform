# Roadmap: phases and the tickets that implement them

`#N` links to the GitHub issue. Epics list their dev tasks (sub-issues). Live board: [Edurima Platform project](https://github.com/users/abdelrahman-a-ibrahim/projects/1).

```mermaid
flowchart TB
  subgraph P1["Phase 1 · Launch live cohorts · on sale 15 Jan 2027"]
    direction LR
    subgraph INF[Infrastructure]
      e1["#1 Monorepo scaffold"]
      e2["#2 Terraform (OCI)"]
      e3["#3 k3s + hardening"]
      e4["#4 Argo CD GitOps"]
      e5["#5 CI/CD, supply chain"]
      e6["#6 Postgres, backups"]
      e22["#22 Observability"]
      e42["#42 DNS to Cloudflare"]
    end
    subgraph BE[Backend API]
      e7["#7 API foundation"]
      e8["#8 Data model"]
      e9["#9 Auth + MFA"]
      e16["#16 Billing core"]
      e17["#17 Paymob"]
      e19["#19 InstaPay"]
      e20["#20 Email"]
    end
    subgraph WEB[Web and product]
      e10["#10 Web foundation"]
      e11["#11 Auth pages"]
      e12["#12 Catalog, cohort page"]
      e28["#28 Cohorts, sessions"]
      e29["#29 Live on Jitsi"]
      e21["#21 Admin panel"]
    end
    subgraph LCH[Launch and business]
      e23["#23 Security review"]
      e27["#27 QA and go-live"]
      e24["#24 Legal pages"]
      e25["#25 Landing pre-sale"]
      e26["#26 Cohort plan (owner)"]
      e18["#18 Paymob KYC (owner)"]
    end
  end
  subgraph P2["Phase 2 · Recorded courses · Feb–Mar 2027"]
    e13["#13 Video pipeline"] --- e14["#14 Secure playback + drip"] --- e15["#15 Lesson player"] --- e30["#30 Recordings → course"]
    e31["#31 Paddle (USD)"] --- e32["#32 Consulting form"] --- e157["#157 Recording blocker + invisible watermark"]
  end
  subgraph P3["Phase 3 · Hands-on labs · H2 2027"]
    e33["#33 Lab orchestrator"] --- e34["#34 Browser terminal"] --- e35["#35 Templates + auto-grading"] --- e36["#36 Lab capacity"]
  end
  subgraph P4["Phase 4 · LMS product · 2028"]
    e37["#37 Multi-tenancy (RLS)"] --- e38["#38 Onboarding, domains"] --- e39["#39 Tenant billing"] --- e40["#40 White-label"] --- e41["#41 Per-tenant gateways"]
  end
  P1 -- "Gate: first paid cohort sold" --> P2
  P2 -- "Gate: recorded course on sale" --> P3
  P3 -- "Gate: revenue covers hosting 10× and an academy asks" --> P4
```

## Phase 1: dev tasks per epic

| Area | Epic | Dev tasks (sub-issues) |
| --- | --- | --- |
| Infrastructure | #1 Monorepo scaffold | #43–#47 |
| | #2 Terraform (OCI) | #48–#51 |
| | #3 k3s + hardening | #52–#55, #134, #142–#146 |
| | #4 Argo CD GitOps | #56–#58, #135 |
| | #5 CI/CD, supply chain | #59–#62, #147, #148 |
| | #6 Postgres, backups | #63–#65, #136 |
| | #22 Observability | #116–#119, #154, #155 |
| | #42 DNS to Cloudflare | single task |
| Backend | #7 API foundation | #66–#71, #137–#141 |
| | #8 Data model | #72–#75 |
| | #9 Auth + MFA | #76–#82, #149–#151 |
| | #16 Billing core | #96–#100 |
| | #17 Paymob | #101–#104 |
| | #19 InstaPay | #105–#107, #152 |
| | #20 Email | #108–#110 |
| Web and product | #10 Web foundation | #83–#87 |
| | #11 Auth pages | #88–#91 |
| | #12 Catalog, cohort page | #92–#95 |
| | #28 Cohorts, sessions | #127–#130, #163, #168 |
| | #29 Live on Jitsi | #131–#133, #173, #175, #176 |
| | #21 Admin panel | #111–#115, #153 |
| Launch and business | #23 Security review | #120–#122, #156, #159 |
| | #27 QA and go-live | #123–#126 |
| | #24 Legal pages, #25 Landing pre-sale | single tasks |
| | #26 Cohort plan, #18 Paymob KYC | owner tasks |

## Phase 2: #157 Recording blocker + invisible watermark

Dev tasks: #158, #160–#162, #164–#167, #169, #170, #172, #177.
