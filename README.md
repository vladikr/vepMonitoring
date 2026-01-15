# vepMonitoring: Experimental AI Assistant for KubeVirt

This agent monitors KubeVirt enhancements across release phases, alerting on risks like stale PRs or unlinked VEPs.

## Setup
1. podman build -t vephelper1:latest -f Containerfile .
2. Create an .env file with the following fields:

```
GITHUB_TOKEN=
GROQ_API_KEY=
CURRENT_PROJECT_BOARD=19
```

3. podman run --rm --env-file=.env vephelper1:latest --phase development

## Phases and Alerts
- **Design**: Stale/under-reviewed VEP PRs.
- **Development**: Missing PRs for approved VEPs, under-reviewed tied PRs.
- **Stabilization**: Lingering open PRs.


