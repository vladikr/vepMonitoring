import argparse
from typing import TypedDict, Annotated, Sequence
from langchain_core.messages import BaseMessage, add_messages
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
from langchain_google_genai import ChatGoogleGenerativeAI
from dotenv import load_dotenv
import json
from tools import get_tracked_veps, check_design_phase_stale_prs, check_development_phase_risks, check_stabilization_phase_lingering_prs, send_alert_email

load_dotenv()

llm = ChatGoogleGenerativeAI(model="gemini-1.5-pro-latest", temperature=0)

tools = [get_tracked_veps, check_design_phase_stale_prs, check_development_phase_risks, check_stabilization_phase_lingering_prs, send_alert_email]
tool_node = ToolNode(tools)

class AgentState(TypedDict):
    messages: Annotated[Sequence[BaseMessage], add_messages]
    phase: str
    raw_data: dict
    alerts: list
    email_sent: bool

def router(state: AgentState) -> str:
    phase = state["phase"]
    if phase == "design":
        return "design_check"
    elif phase == "development":
        return "development_check"
    elif phase == "stabilization":
        return "stabilization_check"
    else:
        return END

def design_check(state: AgentState) -> AgentState:
    raw_data = json.loads(check_design_phase_stale_prs.invoke({}))
    state["raw_data"] = {"design_prs": raw_data}
    return state

def development_check(state: AgentState) -> AgentState:
    raw_data = json.loads(check_development_phase_risks.invoke({}))
    state["raw_data"] = {"dev_risks": raw_data}
    return state

def stabilization_check(state: AgentState) -> AgentState:
    raw_data = json.loads(check_stabilization_phase_lingering_prs.invoke({}))
    state["raw_data"] = {"stab_prs": raw_data}
    return state

def evaluator(state: AgentState) -> AgentState:
    prompt = f"Analyze this raw data for {state['phase']} phase risks: {json.dumps(state['raw_data'])}. Generate alert strings only if thresholds met."
    response = llm.invoke(prompt)
    alerts = response.content.split("\n") if response.content else []
    state["alerts"] = [a.strip() for a in alerts if a.strip()]
    return state

def compiler(state: AgentState) -> AgentState:
    if not state.get("alerts"):
        state["messages"].append("No risks found.")
        return state
    alert_content = "\n".join(state["alerts"])
    state["messages"].append(f"Compiled alerts: {alert_content}")
    return state

def conditional_email(state: AgentState) -> str:
    if state.get("alerts"):
        alert_content = "\n".join(state["alerts"])
        result = send_alert_email.invoke({"alert_content": alert_content})
        state["email_sent"] = "success" in result.lower()
        state["messages"].append(result)
    return END

# Build graph
graph = StateGraph(AgentState)
graph.add_node("router", router)
graph.add_node("design_check", design_check)
graph.add_node("development_check", development_check)
graph.add_node("stabilization_check", stabilization_check)
graph.add_node("evaluator", evaluator)
graph.add_node("compiler", compiler)
graph.add_node("email", conditional_email)

# Edges
graph.set_entry_point("router")
graph.add_conditional_edges("router", router, {"design_check": "design_check", "development_check": "development_check", "stabilization_check": "stabilization_check", END: END})
graph.add_edge("design_check", "evaluator")
graph.add_edge("development_check", "evaluator")
graph.add_edge("stabilization_check", "evaluator")
graph.add_edge("evaluator", "compiler")
graph.add_edge("compiler", "email")
graph.add_edge("email", END)

app = graph.compile()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="KubeVirt VEP Agent")
    parser.add_argument("--phase", required=True, choices=["design", "development", "stabilization"], help="Release phase")
    args = parser.parse_args()

    initial_state = {"messages": [], "phase": args.phase, "raw_data": {}, "alerts": [], "email_sent": False}
    result = app.invoke(initial_state)
    print("Final Output:", "\n".join(str(m) for m in result["messages"]))
