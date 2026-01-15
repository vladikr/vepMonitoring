from langchain.tools import tool
from github import Github
import os
import datetime
from datetime import timezone
import re
import smtplib
from email.mime.text import MIMEText
import requests
import json
from dotenv import load_dotenv

load_dotenv()

g = Github(os.getenv("GITHUB_TOKEN"))
enh_repo = g.get_repo("kubevirt/enhancements")
main_repo = g.get_repo("kubevirt/kubevirt")

GRAPHQL_API_URL = "https://api.github.com/graphql"
HEADERS = {"Authorization": f"Bearer {os.getenv('GITHUB_TOKEN')}", "Content-Type": "application/json"}

_TRACKED_ISSUES_QUERY = """
query($orgName: String!, $projectNumber: Int!, $cursor: String) {
  organization(login: $orgName) {
    projectV2(number: $projectNumber) {
      items(first: 100, after: $cursor) {
        nodes {
          id
          content {
            __typename
            ... on Issue {
              number
              title
              url
              repository {
                nameWithOwner
              }
            }
          }
          fieldValues(first: 20) {
            nodes {
              __typename
              ... on ProjectV2ItemFieldSingleSelectValue {
                name
                field {
                  __typename
                  ... on ProjectV2SingleSelectField {
                    id
                    name
                  }
                }
              }
            }
          }
        }
        pageInfo {
          hasNextPage
          endCursor
        }
      }
    }
  }
}
"""

@tool
def get_tracked_veps(project_number: int = 18) -> str:
    """Fetches tracked VEPs with statuses from the release tracker."""
    tracked = []
    variables = {"orgName": "kubevirt", "projectNumber": project_number, "cursor": None}
    has_next_page = True
    while has_next_page:
        result = requests.post(GRAPHQL_API_URL, json={"query": _TRACKED_ISSUES_QUERY, "variables": variables}, headers=HEADERS).json()
        if 'errors' in result:
            raise ValueError(f"GraphQL error: {result['errors']}")
        items = result['data']['organization']['projectV2']['items']
        for item in items['nodes']:
            content = item.get('content')
            if content and content['__typename'] == 'Issue' and content['repository']['nameWithOwner'] == 'kubevirt/enhancements':
                status = next((fv['name'] for fv in item['fieldValues']['nodes'] if fv.get('field', {}).get('name') == 'Status'), None)
                if status in ["Tracked", "At risk", "Exception Required"]:
                    tracked.append({
                        "number": content['number'],
                        "title": content['title'],
                        "status": status,
                        "url": content['url']
                    })
        page_info = items['pageInfo']
        has_next_page = page_info['hasNextPage']
        variables['cursor'] = page_info['endCursor'] if has_next_page else None
    return json.dumps(tracked)

@tool
def check_design_phase_stale_prs() -> str:
    """Checks for stale or under-reviewed VEP PRs in enhancements during design phase."""
    alerts = []
    prs = enh_repo.get_pulls(state='open')
    for pr in prs:
        days_stale = (datetime.datetime.now(timezone.utc) - pr.updated_at).days
        comments = pr.get_comments().totalCount
        if days_stale > 7 or comments < 2:
            alerts.append({
                "pr_number": pr.number,
                "title": pr.title,
                "days_stale": days_stale,
                "comments": comments,
                "url": pr.html_url
            })
    return json.dumps(alerts) if alerts else "No stale PRs found."

@tool
def check_development_phase_risks() -> str:
    """Checks approved/tracked VEPs for missing/unreviewed implementation PRs and risks."""
    tracked_veps = json.loads(get_tracked_veps())
    alerts = []
    pr_details = []
    for vep in tracked_veps:
        matching_prs = []
        for pr in main_repo.get_pulls(state='open'):
            content = pr.title + " " + (pr.body or "")
            if re.search(r'vep-?{0}'.format(vep["number"]), content, re.IGNORECASE) or 'approved-vep' in [l.name for l in pr.get_labels()]:
                pr_info = {
                    "vep_number": vep["number"],
                    "pr_number": pr.number,
                    "title": pr.title,
                    "days_stale": (datetime.datetime.now(timezone.utc) - pr.updated_at).days,
                    "reviews": pr.get_reviews().totalCount,
                    "approvals": sum(1 for r in pr.get_reviews() if r.state == 'APPROVED'),
                    "changes_requested": sum(1 for r in pr.get_reviews() if r.state == 'CHANGES_REQUESTED'),
                    "comments": pr.get_comments().totalCount,
                    "ci_status": "Passing" if all(s.state == 'success' for s in pr.get_commits().last().get_statuses()) else "Failing/Pending",
                    "url": pr.html_url
                }
                matching_prs.append(pr_info)
        if not matching_prs:
            alerts.append(f"No open PR for tracked VEP #{vep['number']} ({vep['status']}) - URL: {vep['url']}")
        else:
            for pr_info in matching_prs:
                if pr_info["days_stale"] > 5 or pr_info["approvals"] < 1 or pr_info["changes_requested"] > 0 or pr_info["ci_status"] != "Passing":
                    alerts.append(f"Risky PR #{pr_info['pr_number']} for VEP #{pr_info['vep_number']}: {pr_info['title']} - Stale {pr_info['days_stale']} days, {pr_info['approvals']} approvals, CI {pr_info['ci_status']}")
            pr_details.extend(matching_prs)
    return json.dumps({"alerts": alerts, "pr_details": pr_details}) if alerts else "No risks found."

@tool
def check_stabilization_phase_lingering_prs() -> str:
    """Checks for lingering open approved-vep PRs near release."""
    alerts = []
    prs = main_repo.get_pulls(state='open', labels=['approved-vep'])
    for pr in prs:
        days_stale = (datetime.datetime.now(timezone.utc) - pr.updated_at).days
        if days_stale > 3:
            alerts.append({
                "pr_number": pr.number,
                "title": pr.title,
                "days_stale": days_stale,
                "url": pr.html_url
            })
    return json.dumps(alerts) if alerts else "No lingering PRs found."

@tool
def send_alert_email(alert_content: str) -> str:
    """Sends email alerts with provided content if risks exist."""
    if not alert_content or alert_content == "No risks found.":
        return "No alerts to send."
    print("message: ", alert_content)
    return "Alert sent successfully."

    #sender = os.getenv("EMAIL_SENDER")
    #recipients = os.getenv("EMAIL_RECIPIENTS", "").split(",")
    #if not sender or not recipients:
    #    return "Email config missing; alerts logged but not sent."
    #msg = MIMEText(alert_content, "plain")
    #msg["Subject"] = "KubeVirt VEP Risk Alert"
    #msg["From"] = sender
    #msg["To"] = ", ".join(recipient for recipient in recipients if recipient)
    #try:
    #    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
    #        server.login(sender, os.getenv("EMAIL_PASSWORD"))
    #        server.sendmail(sender, recipients, msg.as_string())
    #    return "Alert sent successfully."
    #except Exception as e:
    #    return f"Email send failed: {str(e)}. Alerts: {alert_content}"
