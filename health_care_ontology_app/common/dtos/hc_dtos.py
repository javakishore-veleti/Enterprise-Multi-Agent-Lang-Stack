from typing import Any


class HcAgentReq:
    def __init__(self):
        pass

    def to_dict(self):
        return {}


class HcAgentResp:
    def __init__(self):
        self.ctx_data = {}

    def to_dict(self):
        return {
            "ctx_data": self.ctx_data
            }

class HcAgentCtx:
    def __init__(self, agent_name: str, agent_description: str, agent_role: str, agent_goals: list[str]):
        self.req = HcAgentReq()
        self.resp = HcAgentResp()
        self.checkpointer: Any = None
        self.compiled_graph: Any = None

    def to_dict(self):
        return {
            "req": self.req.to_dict(),
            "resp": self.resp.to_dict()
        }
        