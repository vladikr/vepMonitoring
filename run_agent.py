g = Github(os.getenv("GITHUB_TOKEN"))
main_repo = g.get_repo("kubevirt/kubevirt")
enh_repo = g.get_repo("kubevirt/enhancements")

tools = [check_design_phase_stale_prs, check_development_phase_risks, get_release_tracker_status, send_alert_email]
# Initialize agent as before

if __name__ == "__main__":
    phase = "design"  # Or argparse for input
    input_query = f"Assess {phase} phase risks in KubeVirt VEPs and send alerts if risks found."
    result = agent_executor.invoke({"input": input_query})
    print(result['output'])
