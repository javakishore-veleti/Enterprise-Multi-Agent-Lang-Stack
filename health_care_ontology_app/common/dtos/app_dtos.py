"""Request-scoped DTOs shared by DAO and service calls.

Every DAO method takes one AppReqCtx. The API layer builds it, so the DAO
signatures stay the same as more fields are needed.
"""

from typing import Any


class AppReq:
    def __init__(self, ctxData: dict[str, Any] | None = None):
        self.ctxData: dict[str, Any] = dict(ctxData or {})

    def to_dict(self) -> dict[str, Any]:
        return {"ctxData": self.ctxData}


class AppResp:
    def __init__(self, ctxData: dict[str, Any] | None = None):
        self.ctxData: dict[str, Any] = dict(ctxData or {})

    def to_dict(self) -> dict[str, Any]:
        return {"ctxData": self.ctxData}


class AppReqCtx:
    def __init__(self, req: AppReq | None = None, resp: AppResp | None = None, ctxData: dict[str, Any] | None = None):
        self.req: AppReq = req if req is not None else AppReq()
        self.resp: AppResp = resp if resp is not None else AppResp()
        self.ctxData: dict[str, Any] = dict(ctxData or {})

    def to_dict(self) -> dict[str, Any]:
        return {"req": self.req.to_dict(), "resp": self.resp.to_dict(), "ctxData": self.ctxData}
