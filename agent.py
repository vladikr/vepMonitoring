import argparse
from typing import Annotated, Sequence, TypedDict
from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool  # If needed for custom tools
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode  # Use prebuilt tool node for simplicity
from dotenv import load_dotenv
import json
from langchain_groq import ChatGroq
import langchain
#from langchain.globals import set_verbose, set_debug
#set_verbose(True)  # Prints important events in a readable format
#set_debug(True)    # Prints all events with full raw inputs/outputs
from tools import *
langchain.verbose = True
langchain.debug = True



load_dotenv()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="VEP Helper Agent")
    parser.add_argument("--phase", required=True, choices=["design", "development", "stabilization"], help="Current release phase")
    args = parser.parse_args()
    check_development_phase_risks()
    


