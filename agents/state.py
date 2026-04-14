import operator
from typing import Annotated, Optional
from langchain_core.messages import BaseMessage
from typing_extensions import TypedDict


class AgentState(TypedDict):
    messages:          Annotated[list[BaseMessage], operator.add]
    query:             str
    query_type:        str
    sql_result:        Optional[str]
    rag_result:        Optional[str]
    analytics_result:  Optional[str]
    final_response:    str
    agent_trace:       Annotated[list[str], operator.add]
