import os
import datetime
import smtplib
import requests
from email.mime.text import MIMEText
from datetime import timezone
from github import Github
from langchain.tools import tool
from dotenv import load_dotenv

load_dotenv()

# Configuration
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
g = Github(GITHUB_TOKEN)
MAIN_REPO_NAME = "kubevirt/kubevirt"
ENH_REPO_NAME = "kubevirt/enhancements"
GRAPHQL_API_URL = "https://api.github.com/graphql"
CURRENT_PROJECT_BOARD_NUMBER = int(os.getenv("CURRENT_PROJECT_BOARD"))

# GraphQL Query to fetch VEPs from Project Board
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
                    selected_option_name: name
                    field {
                      field_actual_typename: __typename
                      ... on ProjectV2SingleSelectField {
                          field_definition_name: name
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

def execute_graphql_query(query, variables):
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}", "Content-Type": "application/json"}
    response = requests.post(GRAPHQL_API_URL, json={"query": query, "variables": variables}, headers=headers)
    response.raise_for_status()
    return response.json()

def get_tracked_veps(project_number=19):
    """Fetch VEPs from the project board that are 'Tracked' or 'At risk'."""
    tracked = []
    variables = {"orgName": "kubevirt", "projectNumber": project_number, "cursor": None}
    has_next_page = True

    while has_next_page:
        result = execute_graphql_query(_TRACKED_ISSUES_QUERY, variables)
        if 'errors' in result:
            print(f"GraphQL Error: {result['errors']}")
            break

        data = result.get('data', {}).get('organization', {}).get('projectV2', {}).get('items', {})
        for item in data.get('nodes', []):
            content = item.get('content')
            if content and content.get('__typename') == 'Issue' and content.get('repository', {}).get('nameWithOwner') == ENH_REPO_NAME:
                
                # Extract Status
                status = None
                for fv in item.get('fieldValues', {}).get('nodes', []):
                    if fv.get('field', {}).get('field_definition_name') == 'Status':
                        status = fv.get('selected_option_name')
                        break
                
                if status in ["Tracked", "At risk", "Exception Required"]:
                    tracked.append({
                        "number": content['number'],
                        "title": content['title'],
                        "status": status,
                        "url": content['url']
                    })

        page_info = data.get('pageInfo', {})
        has_next_page = page_info.get('hasNextPage', False)
        variables['cursor'] = page_info.get('endCursor')

    return tracked

@tool
def check_design_phase_stale_prs() -> str:
    """Checks for stale VEP PRs in the enhancements repo (Design Phase)."""
    try:
        repo = g.get_repo(ENH_REPO_NAME)
        alerts = []
        prs = repo.get_pulls(state='open')
        
        for pr in prs:
            days_stale = (datetime.datetime.now(timezone.utc) - pr.updated_at).days
            comments = pr.get_comments().totalCount
            
            if days_stale > 7 or comments < 2:
                alerts.append(f"- PR #{pr.number} '{pr.title}': {days_stale} days stale, {comments} comments. ({pr.html_url})")
        
        return "\n".join(alerts) if alerts else "No risks found in Design phase."
    except Exception as e:
        return f"Error checking design phase: {e}"

@tool
def check_development_phase_risks() -> str:
    """Checks Tracked VEPs for missing or risky implementation PRs (Development Phase)."""
    try:
        tracked_veps = get_tracked_veps(CURRENT_PROJECT_BOARD_NUMBER)
        if not tracked_veps:
            return f"No tracked VEPs found on Project Board {CURRENT_PROJECT_BOARD_NUMBER}."

        main_repo = g.get_repo(MAIN_REPO_NAME)
        open_main_prs = list(main_repo.get_pulls(state='open'))
        alerts = []
        
        for vep in tracked_veps:
            found = False
            tied_prs = []
            
            # Simple substring matching for VEP-ID in PR title/body
            for pr in open_main_prs:
                content = (pr.title + (pr.body or "")).lower()
                if f"vep-{vep['number']}" in content or f"vep {vep['number']}" in content:
                    found = True
                    tied_prs.append(pr)

            if not found:
                alerts.append(f"- [Missing Implementation] VEP-{vep['number']} '{vep['title']}' ({vep['status']}) has no open PRs.")
            else:
                for pr in tied_prs:
                    days_stale = (datetime.datetime.now(timezone.utc) - pr.updated_at).days
                    reviews = pr.get_reviews().totalCount
                    if days_stale > 5 or reviews < 1:
                        alerts.append(f"- [Risk] PR #{pr.number} (VEP-{vep['number']}): {days_stale} days stale, {reviews} reviews.")

        return "\n".join(alerts) if alerts else "No risks found in Development phase."
    except Exception as e:
        return f"Error checking development phase: {e}"

@tool
def check_stabilization_phase_lingering_prs() -> str:
    """Checks for open 'approved-vep' PRs near release (Stabilization Phase)."""
    try:
        main_repo = g.get_repo(MAIN_REPO_NAME)
        alerts = []
        # Note: Iterating all open PRs to check labels can be slow on large repos; 
        # filtering via search API is often better, but this works for smaller sets.
        prs = main_repo.get_pulls(state='open')
        
        for pr in prs:
            if 'approved-vep' in [l.name for l in pr.get_labels()]:
                days_stale = (datetime.datetime.now(timezone.utc) - pr.updated_at).days
                if days_stale > 2:
                    alerts.append(f"- Lingering PR #{pr.number}: {days_stale} days stale. ({pr.html_url})")
                    
        return "\n".join(alerts) if alerts else "No lingering PRs found."
    except Exception as e:
        return f"Error checking stabilization phase: {e}"

@tool
def send_alert_email(content: str) -> str:
    """Sends an email via SMTP."""
    print("message: ", content)
#    sender = os.getenv("EMAIL_SENDER")
#    password = os.getenv("EMAIL_PASSWORD")
#    recipients = os.getenv("EMAIL_RECIPIENTS")
#
#    if not all([sender, password, recipients]):
#        return "Email config missing."
#
#    msg = MIMEText(content, "plain")
#    msg["Subject"] = f"KubeVirt VEP Alert - {datetime.date.today()}"
#    msg["From"] = sender
#    msg["To"] = recipients
#
#    try:
#        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
#            server.login(sender, password)
#            server.sendmail(sender, recipients.split(","), msg.as_string())
#        return "Email sent successfully."
#    except Exception as e:
#        return f"Email failed: {e}"
