import os
import aiosqlite
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from backend.app.core.state import HarnessState
from backend.app.core.nodes import (
    node_load_data,
    node_call_model,
    node_parse_result,
    node_score,
    node_gen_report,
    node_persist,
    node_error_handler,
)

CHECKPOINT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "data")
os.makedirs(CHECKPOINT_DIR, exist_ok=True)

CHECKPOINT_DB_PATH = os.path.join(CHECKPOINT_DIR, "checkpoints.db")

# 构建 StateGraph
workflow = StateGraph(HarnessState)

# 注册节点
workflow.add_node("load_data", node_load_data)
workflow.add_node("call_model", node_call_model)
workflow.add_node("parse_result", node_parse_result)
workflow.add_node("score", node_score)
workflow.add_node("gen_report", node_gen_report)
workflow.add_node("persist", node_persist)
workflow.add_node("error_handler", node_error_handler)

# 条件路由：出错时进入 error_handler，正常时继续
workflow.add_conditional_edges("load_data", lambda s: "error_handler" if s.get("error_message") else "call_model", {"error_handler": "error_handler", "call_model": "call_model"})
workflow.add_conditional_edges("call_model", lambda s: "error_handler" if s.get("error_message") else "parse_result", {"error_handler": "error_handler", "parse_result": "parse_result"})
workflow.add_conditional_edges("parse_result", lambda s: "error_handler" if s.get("error_message") else "score", {"error_handler": "error_handler", "score": "score"})
workflow.add_conditional_edges("score", lambda s: "error_handler" if s.get("error_message") else "gen_report", {"error_handler": "error_handler", "gen_report": "gen_report"})
workflow.add_conditional_edges("gen_report", lambda s: "error_handler" if s.get("error_message") else "persist", {"error_handler": "error_handler", "persist": "persist"})

workflow.set_entry_point("load_data")
workflow.add_edge("persist", END)
workflow.add_edge("error_handler", "persist")


async def run_evaluation(initial_state: HarnessState):
    """运行评测任务，返回最终状态"""
    task_id = initial_state["task_id"]
    config = {"configurable": {"thread_id": task_id}}

    async with aiosqlite.connect(CHECKPOINT_DB_PATH) as conn:
        checkpointer = AsyncSqliteSaver(conn)
        graph = workflow.compile(checkpointer=checkpointer)
        result = await graph.ainvoke(initial_state, config)
        return result
