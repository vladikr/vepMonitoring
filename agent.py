import os
from typing import TypedDict, Optional
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage
from langgraph.graph import StateGraph, END
from dotenv import load_dotenv
from langchain_groq import ChatGroq

# Import our tools (used as functions here)
from tools import (
    check_design_phase_stale_prs,
    check_development_phase_risks,
    check_stabilization_phase_lingering_prs,
    send_alert_email
)

load_dotenv()

class MonitorState(TypedDict):
    phase: str
    raw_data: str
    analysis: str
    email_draft: str
    email_sent: bool

llm = ChatGroq(
            model="llama-3.3-70b-versatile",
            temperature=0,
        )


#llm = ChatGoogleGenerativeAI(
#    model="gemini-1.5-pro",
#    temperature=0,
#    google_api_key=os.getenv("GOOGLE_API_KEY")
#)

def router_node(state: MonitorState):
    """Pass-through node to start the graph."""
    return state

def design_check_node(state: MonitorState):
    result = check_design_phase_stale_prs.invoke({}) 
    return {"raw_data": result}

def development_check_node(state: MonitorState):
    result = check_development_phase_risks.invoke({})
    return {"raw_data": result}

def stabilization_check_node(state: MonitorState):
    result = check_stabilization_phase_lingering_prs.invoke({})
    return {"raw_data": result}

def evaluator_node(state: MonitorState):
    data = state.get("raw_data", "")
    
    if "No " in data[:30] and "risk" in data.lower():
        return {"analysis": "SAFE"}
        
    prompt = (
        f"Analyze the following KubeVirt VEP data for the '{state['phase']}' phase.\n"
        f"Data:\n{data}\n\n"
        "Identify strictly 'High Risk' items. "
        "If there are no high risks, output 'SAFE'. "
        "Otherwise, provide a concise bulleted summary of the risks."
    )
    response = llm.invoke([HumanMessage(content=prompt)])
    return {"analysis": response.content}

def compiler_node(state: MonitorState):
    analysis = state.get("analysis", "")
    
    if analysis == "SAFE":
        return {"email_draft": None}
    
    prompt = (
        "You are a release manager assistant. Write a professional alert email "
        "to the KubeVirt dev team based on this risk analysis.\n\n"
        f"Phase: {state['phase']}\n"
        f"Risks:\n{analysis}\n\n"
        "Subject line: [ALERT] KubeVirt VEP Risks Detected\n"
        "Body: Concise, actionable, professional."
    )
    response = llm.invoke([HumanMessage(content=prompt)])
    return {"email_draft": response.content}

def email_node(state: MonitorState):
    draft = state.get("email_draft")
    if not draft:
        return {"email_sent": False}
    
    send_alert_email.invoke(draft)
    return {"email_sent": True}

# Build Graph
workflow = StateGraph(MonitorState)

# Add Nodes
workflow.add_node("router", router_node)
workflow.add_node("design_check", design_check_node)
workflow.add_node("development_check", development_check_node)
workflow.add_node("stabilization_check", stabilization_check_node)
workflow.add_node("evaluator", evaluator_node)
workflow.add_node("compiler", compiler_node)
workflow.add_node("email", email_node)

# Entry Point
workflow.set_entry_point("router")

# Routing Logic
def route_phase(state: MonitorState):
    p = state['phase'].lower()
    if "design" in p: return "design_check"
    if "development" in p: return "development_check"
    if "stabilization" in p: return "stabilization_check"
    return END

workflow.add_conditional_edges(
    "router",
    route_phase,
    {
        "design_check": "design_check",
        "development_check": "development_check",
        "stabilization_check": "stabilization_check",
        END: END
    }
)

# Edges
workflow.add_edge("design_check", "evaluator")
workflow.add_edge("development_check", "evaluator")
workflow.add_edge("stabilization_check", "evaluator")
workflow.add_edge("evaluator", "compiler")
workflow.add_edge("compiler", "email")
workflow.add_edge("email", END)

app = workflow.compile()
