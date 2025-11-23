# kvagent: Experimental AI Assistant for KubeVirt

This agent monitors KubeVirt enhancements across release phases, alerting on risks like stale PRs or unlinked VEPs. Built with LangChain and PyGitHub, based on label-approved-veps.py logic.

## Setup
1. Install dependencies: `pip install -r requirements.txt`
2. Configure `.env` from `.env.example`.
3. Run: `python agent.py --phase development`

## Phases and Alerts
- **Design**: Stale/under-reviewed VEP PRs.
- **Development**: Missing PRs for approved VEPs, under-reviewed tied PRs.
- **Stabilization**: Lingering open PRs.

Extend tools in `tools.py` as needed.

podman build -t vephelper1:latest -f Containerfile .
podman run --rm --env-file=.env vephelper1:latest --phase development

