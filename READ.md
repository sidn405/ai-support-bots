# AI Support Bots (Monorepo)


One codebase, separate deployables per **Tier**:
- **Tier 1**: FAQ-only, static JSON/regex, no DB.
- **Tier 2**: Integrations (CRM/Orders/Email/SMS) + DB.
- **Tier 3**: (Placeholder) SSO, audit, skills routing, queues.


## Quick Start (Tier 1)
```bash
python -m venv .venv && source .venv/bin/activate # (Windows: .venv\\Scripts\\activate)
pip install -r requirements.txt
uvicorn services.tier1_faq.app:app --reload --port 8000
# Open http://localhost:8000/widget?company_id=greenglow
```


### Container
```bash
# Tier 1
docker build -f infra/docker/Dockerfile.tier1 -t tier1-faq:local .
docker run -p 8000:8000 --env ADMIN_API_KEY=devkey tier1-faq:local
```


### One-click (Render / Railway examples)
- Render: push repo, add a Web Service → `render.yaml` autodetects.
- Railway: `railway.toml` provided; set env vars in dashboard.


## Repo Layout
```
ai-support-bots/
    packages/
        core/ # retrieval, matching, schemas (shared)
        adapters/ # integrations behind interfaces (Tier2+)
        ui_widget/ # embeddable widget assets (optional)
    services/
        tier1_faq/ # FastAPI app (FAQ only)
        tier2_integrated/ # FastAPI app (DB + adapters)
    templates/
        client_starter/ # bootstrap script to scaffold new brand(s)
    infra/
        docker/ # Dockerfiles per tier
        render/ # render.yaml
        railway/ # railway.toml
    scripts/
        upgrade_tier1_to_tier2.py
    requirements.txt
    README.md
```


## Tiers
- **Tier 1**: static data in `services/tier1_faq/brands/*.json` (created by bootstrap).
- **Tier 2**: Postgres (or Firestore) for FAQs & conversations, plus adapters for CRM/Orders.
- **Tier 3**:

## Bootstrap a Client Brand
```bash
python templates/client_starter/bootstrap.py
# Generates services/tier1_faq/brands/<company_id>.json
```


---