from langchain.tools import tool
from github import Github
import os
import datetime
from datetime import timezone
import re
import smtplib
from email.mime.text import MIMEText
from dotenv import load_dotenv
import requests
import sys
import json
load_dotenv()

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
                    selected_option_name: name
                    field {
                      field_actual_typename: __typename
                      ... on ProjectV2SingleSelectField {
                          field_definition_id: id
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

g = Github(os.getenv("GITHUB_TOKEN"))
enh_repo = g.get_repo("kubevirt/enhancements")
main_repo = g.get_repo("kubevirt/kubevirt")


def execute_graphql_query(query, variables):
    response = requests.post(GRAPHQL_API_URL, json={"query": query, "variables": variables}, headers=HEADERS)
    response.raise_for_status()
    return response.json()

def _extract_page_data_from_gql_result(result, project_number_for_logging):
    """
    Extracts item nodes and page info from a GraphQL query result.
    """
    if not result or "errors" in result:
        error_payload = result.get('errors') if result else 'No response'
        print(f"GraphQL query errors: {error_payload}")
        return None, None

    data = result.get("data", {})
    organization = data.get("organization", {})
    project_data = organization.get("projectV2", {})

    if not project_data or not project_data.get("items"):
        print(
            f"Warning: No items found for kubevirt project number "
            f"{project_number_for_logging} in GraphQL response."
        )
        return None, None

    items_data = project_data.get("items", {})
    nodes = items_data.get("nodes", [])
    page_info = items_data.get("pageInfo", {})
    return nodes, page_info

def _extract_issue_if_tracked(item_node):
    """
    Processes a single project item. Returns the issue number if it's a
    KubeVirt enhancement issue and is marked as 'Tracked'. Otherwise, None.
    """
    content = item_node.get("content")

    # Guard clauses for item validity
    if not content or content.get("__typename") != "Issue":
        return None

    repo_info = content.get("repository", {})
    if repo_info.get("nameWithOwner") != "kubevirt/enhancements":
        return None

    issue_number = content.get("number")
    if not issue_number:
        return None

    field_values_data = item_node.get("fieldValues", {})
    field_value_nodes = field_values_data.get("nodes", [])

    if _check_item_fields_for_tracked_status(field_value_nodes):
        return issue_number
    return None


def _process_page_items(nodes, tracked_issues_accumulator):
    """Processes all items from a single page and updates the accumulator."""
    for item_node in nodes:
        tracked_issue_number = _extract_issue_if_tracked(item_node)
        if tracked_issue_number is not None:
            tracked_issues_accumulator[tracked_issue_number] = True

def get_tracked_veps(project_number=18):
    """Fetch tracked VEPs from GitHub Project using GraphQL, adapted from label-approved-veps.py."""
    tracked = []
    variables = {"orgName": "kubevirt", "projectNumber": project_number, "cursor": None}
    has_next_page = True
    while has_next_page:
        result = execute_graphql_query(_TRACKED_ISSUES_QUERY, variables)
        if 'errors' in result:
            print("errors in Results")
            raise ValueError(f"GraphQL error: {result['errors']}")
        #print("Results: ", result)

        #nodes, page_info = _extract_page_data_from_gql_result(
        #                        result, project_number)

        #if nodes is None or page_info is None:
        #    break

        #_process_page_items(nodes, tracked)

        #has_next_page = page_info.get("hasNextPage", False)
        #current_cursor = page_info.get("endCursor") if has_next_page else None












        items = result['data']['organization']['projectV2']['items']
        for item in items['nodes']:
            #print("Item:", item)
            content = item.get('content')
            if content and content['__typename'] == 'Issue' and content['repository']['nameWithOwner'] == 'kubevirt/enhancements':
                print("Content: ", content)
                status = next((fv['selected_option_name'] for fv in item['fieldValues']['nodes'] if fv.get('field', {}).get('field_definition_name') == 'Status' and fv['selected_option_name'] in ["Tracked", "At risk", "Exception Required"]), None)
                if status:
                    tracked.append({
                        "number": content['number'],
                        "title": content['title'],
                        "status": status,
                        "url": content['url']
                    })
        page_info = items['pageInfo']
        has_next_page = page_info['hasNextPage']
        variables['cursor'] = page_info['endCursor'] if has_next_page else None
    print("Tracked:", tracked)
    return tracked





def get_approved_veps():
    """Fetch approved VEPs (merged PRs in enhancements)."""
    return {pr.number: pr for pr in enh_repo.get_pulls(state='closed') if pr.merged}

#def get_tracked_veps(project_number=18):
#    # Adapted from label-approved-veps.py with full status filter
#    tracked = []
#    variables = {"orgName": "kubevirt", "projectNumber": project_number}
#    has_next_page = True
#    current_cursor = None
#    while has_next_page:
#        variables["cursor"] = current_cursor
#        result = requests.post(GRAPHQL_API_URL, json={"query": _TRACKED_ISSUES_QUERY, "variables": variables}, headers=HEADERS).json()
#        if 'errors' in result:
#            raise ValueError(f"GraphQL error: {result['errors']}")
#        nodes = result["data"]["organization"]["projectV2"]["items"]["nodes"]
#        for item in nodes:
#            content = item.get("content")
#            if content and content["__typename"] == "Issue" and content["repository"]["nameWithOwner"] == "kubevirt/enhancements":
#                status = None
#                for fv in item["fieldValues"]["nodes"]:
#                    if fv["field"]["name"] == "Status" and fv["name"] in ["Tracked", "A risk", "Exception Required"]:
#                        status = fv["name"]
#                        break
#                if status:
#                    tracked.append({
#                        "number": content["number"],
#                        "title": content["title"],
#                        "status": status,
#                        "url": f"https://github.com/kubevirt/enhancements/issues/{content['number']}"
#                    })
#        page_info = result["data"]["organization"]["projectV2"]["items"]["pageInfo"]
#        has_next_page = page_info["hasNextPage"]
#        current_cursor = page_info["endCursor"] if has_next_page else None
#        print("Tracked VEPs: ", tracked)
#    return tracked



def extract_enhancements_references(pr_body):
    """Get the enhancements reference numbers from the PR."""
    # Regex to find enhancement issue/pull numbers
    pattern = (
        r"(?:https://github.com/)?kubevirt/enhancements/issues/(\d+)"
        r"|(?:kubevirt/)?enhancements#(\d+)"
    )
    matches = re.findall(pattern, pr_body)

    # Extract the first non-empty group from each match
    ref_numbers = {
        group[0] or group[1] for group in matches if group[0] or group[1]
    }
    return list(ref_numbers)

def check_design_phase_stale_prs() -> str:
    """Checks for stale or under-reviewed VEP PRs in enhancements during design phase."""
    alerts = []
    prs = enh_repo.get_pulls(state='open')
    for pr in prs:
        days_stale = (datetime.datetime.utcnow() - pr.updated_at).days
        comments = pr.get_comments().totalCount
        if days_stale > 7 or comments < 2:
            alerts.append(f"Stale PR #{pr.number}: {pr.title} - {days_stale} days stale, {comments} comments. Link: {pr.html_url}")
    return "\n".join(alerts) or "No stale PRs found."

def check_development_phase_risks(project_number=18) -> str:
    """Checks approved/tracked VEPs for missing/unreviewed implementation PRs, with risk assessment data."""
    tracked_veps = get_tracked_veps(project_number)
    print("Tracked VEPs: ", tracked_veps)
    alerts = []
    pr_details = []
    for vep in tracked_veps:
        matching_prs = []
        for pr in main_repo.get_pulls(state='open'):
            content = pr.title + " " + (pr.body or "")
            if re.search(f'vep-?{vep["number"]}', content, re.IGNORECASE):
                pr_info = {
                    "vep_number": vep["number"],
                    "url": pr.html_url,
                    "title": pr.title,
                    "body": pr.body[:500],  # Truncate for efficiency
                    "days_stale": (datetime.datetime.now(timezone.utc) - pr.updated_at).days,
                    "reviews": pr.get_reviews().totalCount,
                    "approvals": sum(1 for r in pr.get_reviews() if r.state == 'APPROVED'),
                    "changes_requested": sum(1 for r in pr.get_reviews() if r.state == 'CHANGES_REQUESTED'),
                    "comments": pr.get_comments().totalCount,
                    "commits": pr.get_commits().totalCount,
                    "labels": [l.name for l in pr.get_labels()],
                    "mergeable_state": pr.mergeable_state,
                    "status_summary": "Passing" if all(s.state == 'success' for s in g.get_repo("kubevirt/kubevirt").get_commit(pr.head.sha).get_statuses()) else "Failing/Pending"
                }
                matching_prs.append(pr_info)
                print("Matching PRs: ", matching_prs)
        if not matching_prs:
            alerts.append(f"No open PR for tracked VEP #{vep['number']} ({vep['status']}) - URL: {vep['url']}")
        else:
            pr_details.extend(matching_prs)
    return f"Initial Alerts: {'; '.join(alerts)}\nPR Details for Evaluation: {json.dumps(pr_details, indent=2)}"

def check_stabilization_phase_lingering_prs() -> str:
    """Checks for lingering open approved-vep PRs near release."""
    alerts = []
    prs = main_repo.get_pulls(state='open', base='main', labels=['approved-vep'])
    for pr in prs:
        days_stale = (datetime.datetime.utcnow() - pr.updated_at).days
        if days_stale > 3:  # Adjust based on release proximity
            alerts.append(f"Lingering PR #{pr.number}: {pr.title} - {days_stale} days stale. Link: {pr.html_url}")
    return "\n".join(alerts) or "No lingering PRs found."

def get_release_tracker_status() -> str:
    """Fetches summaries from release tracker via enhancements issues (fallback if project API limited)."""
    summaries = []
    issues = enh_repo.get_issues(state='open', labels=['release-tracker'])  # Adjust label if needed
    for issue in issues:
        summaries.append(f"Issue #{issue.number}: {issue.title} - Status: {issue.state}, Labels: {[l.name for l in issue.labels]}. Link: {issue.html_url}")
    return "\n".join(summaries) or "No tracker items found."

def send_alert_email(alert_content: str) -> str:
    """Sends email alerts with provided content."""
    if not alert_content or alert_content == "No risks found.":
        return "No alerts to send."
    print("message: ", msg.as_string())
#    sender = os.getenv("EMAIL_SENDER")
#    recipients = os.getenv("EMAIL_RECIPIENTS").split(",")
#    msg = MIMEText(alert_content, "plain")
#    msg["Subject"] = "KubeVirt VEP Alert"
#    msg["From"] = sender
#    msg["To"] = ", ".join(recipients)
#    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
#        server.login(sender, os.getenv("EMAIL_PASSWORD"))
#        server.sendmail(sender, recipients, msg.as_string())
    return "Alert sent successfully."
