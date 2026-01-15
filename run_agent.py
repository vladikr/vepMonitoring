import argparse
import sys
from agent import app

def main():
    parser = argparse.ArgumentParser(description="KubeVirt VEP Monitoring Agent")
    parser.add_argument(
        "--phase", 
        required=True, 
        choices=["design", "development", "stabilization"], 
        help="Current release cycle phase"
    )
    args = parser.parse_args()

    print(f"Starting KubeVirt Monitor for Phase: {args.phase}")
    
    # Invoke the Graph
    final_state = app.invoke({"phase": args.phase})
    
    print("\n--- Execution Complete ---")
    print(f"Analysis: {final_state.get('analysis')}")
    print(f"Email Sent: {final_state.get('email_sent')}")

if __name__ == "__main__":
    main()
