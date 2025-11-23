from langchain import hub
from langchain.agents import create_react_agent, AgentExecutor
from langchain.tools import tool
from langchain_openai import ChatOpenAI  # Replace with Grok if preferred
from github import Github
import os
from dotenv import load_dotenv
import datetime
import smtplib
from email.mime.text import MIMEText
import re  # For improved VEP reference parsing

load_dotenv()
github_token = os.getenv("GITHUB_TOKEN")
llm = ChatOpenAI(temperature=0)

g = Github(github_token)
main_repo = g.get_repo("kubevirt/kubevirt")
enh_repo = g.get_repo("kubevirt/enhancements")  # Separate enhancements repo

@tool
def check_design_phase_stale_prs() -> str:
    """Adapted from label-approved-veps.py: Checks stale/under-reviewed VEP PRs in enhancements."""
    alerts = []
    prs = enh_repo.get_pulls(state='open')
    for pr in prs:
        last_updated = pr.updated_at
        days_stale = (datetime.datetime.utcnow() - last_updated).days
        comments = pr.get_comments().totalCount
        if days_stale > 7 or comments < 2:
            alerts.append(f"Stale PR #{pr.number}: {pr.title} - {days_stale} days stale, {comments} comments. Link: {pr.html_url}")
    return "\n".join(alerts) or "No issues."

@tool
def check_development_phase_risks() -> str:
    """Incorporates logic from label-approved-veps.py to verify tied PRs and risks."""
    alerts = []
    # Get approved VEPs: Merged PRs in enhancements (assuming merged = approved)
    approved_veps = [pr for pr in enh_repo.get_pulls(state='closed') if pr.merged]
    approved_ids = [pr.number for pr in approved_veps]  # Or parse titles for VEP IDs

    # Get open PRs in main repo (optionally filter by 'approved-vep' label)
    prs = main_repo.get_pulls(state='open')
    for pr in prs:
        # Improved check from script: Search title/body for VEP references
        content = pr.title + " " + pr.body if pr.body else pr.title
        related_veps = re.findall(r'VEP-?(\d+)', content, re.IGNORECASE)  # Extract VEP numbers
        approved_related = [int(v) for v in related_veps if int(v) in approved_ids]
        if approved_related:
            # Check reviews/staleness
            reviews = pr.get_reviews().totalCount
            days_stale = (datetime.datetime.utcnow() - pr.updated_at).days
            if reviews < 1 or days_stale > 5:
                alerts.append(f"Risky PR #{pr.number}: {pr.title} - Tied to VEP {approved_related}, {reviews} reviews, {days_stale} days stale. Link: {pr.html_url}")
        else:
            # Flag if labeled but not tied (error check)
            if 'approved-vep' in [l.name for l in pr.get_labels()]:
                alerts.append(f"Mismatched label on PR #{pr.number}: {pr.title} - Has 'approved-vep' but no detected VEP tie.")
    # Check approved VEPs without PRs
    for vep in approved_veps:
        if not any(str(vep.number) in pr.title + (pr.body or "") for pr in prs):
            alerts.append(f"Approved VEP #{vep.number} lacks implementation PR in main repo.")
    return "\n".join(alerts) or "No risks."

# Add similar tool for stabilization, email tool as before

tools = [check_design_phase_stale_prs, check_development_phase_risks, ...]  # Add more
prompt = hub.pull("hwchase17/react")
agent = create_react_agent(llm, tools, prompt)
agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=True)
