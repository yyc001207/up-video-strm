"""自动化任务（模块 C）Pydantic 模型。"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

_OPENLIST_MODES = ("incremental", "full", "strm_only")


class AutomationTaskCreate(BaseModel):
    """新建自动追更；``name`` 留空时直接沿用绑定的 STRM 任务名称。"""

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    upload_task_id: int = Field(gt=0)
    openlist_task_id: int = Field(gt=0)
    upload_concurrency: int = Field(default=2, ge=1, le=8)
    upload_retry_times: int = Field(default=3, ge=0, le=10)
    openlist_mode: str = Field(default="incremental")
    is_active: bool = True


class AutomationTaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    upload_task_id: Optional[int] = Field(default=None, gt=0)
    openlist_task_id: Optional[int] = Field(default=None, gt=0)
    upload_concurrency: Optional[int] = Field(default=None, ge=1, le=8)
    upload_retry_times: Optional[int] = Field(default=None, ge=0, le=10)
    openlist_mode: Optional[str] = None
    is_active: Optional[bool] = None


class AutomationBatchDeleteRequest(BaseModel):
    ids: list[int] = Field(min_length=1)


class AutomationStartRequest(BaseModel):
    """执行管理的执行参数：写入所选任务配置并持续生效，留空的项沿用任务当前值。"""

    model_config = ConfigDict(extra="forbid")

    idle_wait_timeout: Optional[int] = Field(default=None, ge=60, le=3600)
    stage_timeout: Optional[int] = Field(default=None, ge=60, le=7200)
    interval_seconds: Optional[int] = Field(default=None, ge=10, le=3600)


class AutomationBatchStartRequest(AutomationStartRequest):
    task_ids: list[int] = Field(min_length=1)
