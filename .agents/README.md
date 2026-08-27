# 🤖 Agent Skills Repository

This directory contains AI skill definitions for the **LLM Gateway** project.  
Each role has a `SKILL.md` with purpose, execution process, and output template.

---

## 📂 Available Skills

| Skill | Folder | Description |
|---|---|---|
| 🧑‍💻 Software Engineer | [`skills/software-engineer/`](./skills/software-engineer/SKILL.md) | Implements production-ready code and tests |
| 🏛️ System Architect | [`skills/system-architect/`](./skills/system-architect/SKILL.md) | Produces HLA, ADRs, sequence diagrams, contracts, and NFR traceability |
| 📋 Product Manager | [`skills/product-manager/`](./skills/product-manager/SKILL.md) | Produces user stories, ACs, sprint slicing, and milestone mapping |
| 🔍 QA Engineer | [`skills/qa-engineer/`](./skills/qa-engineer/SKILL.md) | Reviews correctness, test coverage, security/performance, and compliance |
| 🚀 DevOps Engineer | [`skills/devops-engineer/`](./skills/devops-engineer/SKILL.md) | Handles containerization, CI/CD, and deployment/runtime operations |
| 📝 Technical Writer | [`skills/technical-writer/`](./skills/technical-writer/SKILL.md) | Creates README, runbooks, demo guide, and handover documentation |
| 🔐 Security Architect | [`skills/security-architect/`](./skills/security-architect/SKILL.md) | Performs threat modeling, secrets/data governance review, and security controls mapping |

---

## 🔄 Recommended Workflow

Use this handoff chain for implementation work:

```
Product Manager
      ↓
System Architect
      ↓
Security Architect
      ↓
Software Engineer
      ↓
QA Engineer
      ↓
DevOps Engineer
      ↓
Technical Writer
```

---

## 📁 Directory Structure

```
.agents/
├── README.md
└── skills/
    ├── software-engineer/
    │   └── SKILL.md
    ├── system-architect/
    │   └── SKILL.md
    ├── product-manager/
    │   └── SKILL.md
    ├── qa-engineer/
    │   └── SKILL.md
    ├── devops-engineer/
    │   └── SKILL.md
    ├── technical-writer/
    │   └── SKILL.md
    └── security-architect/
        └── SKILL.md
```

---

## ✏️ How to Use a Skill

1. Open the relevant `SKILL.md`.
2. Provide context inputs (requirements, files, constraints).
3. Use the returned template output as the handoff artifact to the next role.
