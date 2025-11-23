# vep_tools.py
from github import Github
import re
import datetime
from langchain.tools import tool
import smtplib
from email.mime.text import MIMEText
import requests

def get_approved_veps(enh_repo):
    # Adapted from script's parse_vep_file; assumes merged PRs = approved
    merged_prs = [pr for pr in enh_repo.get_pulls(state='closed') if pr.merged]
    return {pr.number: pr for pr in merged_prs}  # Map ID to PR for details

@tool
def get_release_tracker_status() -> str:
    """Fetches VEP statuses from the project board (ID 18)."""
    # Use GraphQL or approximate via issues; extend with PyGitHub if needed
    # For simplicity, list open issues in enhancements with release labels
    summaries = []
    for issue in enh_repo.get_issues(state='open', labels=['target/v1.x']):  # Adjust label
        summaries.append(f"Issue #{issue.number}: {issue.title} - Status: {issue.state}, Labels: {[l.name for l in issue.labels]}")
    return "\n".join(summaries) or "No tracker items."

@tool
def send_alert_email(alert_content: str) -> str:
    """Sends an email alert with the provided content."""
    sender = os.getenv("EMAIL_SENDER")
    recipients = os.getenv("EMAIL_RECIPIENTS").split(",")
    msg = MIMEText(alert_content, "plain")
    msg["Subject"] = "KubeVirt Enhancement Alert"
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(sender, os.getenv("EMAIL_PASSWORD"))
        server.sendmail(sender, recipients, msg.as_string())
    return "Alert email sent successfully."



#@tool
#def get_release_tracker_status() -> str:
#    """Fetches status from KubeVirt release tracker project."""
#    # Use GraphQL or REST; example REST for items (requires project ID)
#    url = "https://api.github.com/orgs/kubevirt/projects/18/items"  # May need adjustments per docs
#    response = requests.get(url, headers=headers)
#    items = response.json()
#    # Parse for VEP statuses, e.g., columns like "In Progress", "Done"
#    summaries = [f"Item {item['id']}: {item.get('title', 'Untitled')} - Status: {item.get('status', 'Unknown')}" for item in items]
#    return "\n".join(summaries)
