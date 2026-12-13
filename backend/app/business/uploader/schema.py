"""上传管理模块 Pydantic 模型（重命名规则、上传任务、执行与文件记录）。"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class UploadRenameRuleCreate(BaseModel):
    """新增重命名规则。"""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=128)
    template: Optional[str] = Field(default=None, max_length=256)
    episode_pattern: Optional[str] = Field(
        default=None,
        max_length=256,
        description="自定义集数提取正则（第 1 个分组为集号）；留空使用默认规则",
    )


class UploadRenameRuleUpdate(BaseModel):
    """修改重命名规则：字段为 None 表示不修改（episode_pattern 传空串表示清空）。"""

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    template: Optional[str] = Field(default=None, max_length=256)
    episode_pattern: Optional[str] = Field(
        default=None,
        max_length=256,
        description="自定义集数提取正则（第 1 个分组为集号）；空串清空并恢复默认规则",
    )


class UploadRenameRuleResponse(BaseModel):
    id: int
    name: str
    template: str
    episode_pattern: Optional[str] = None
    created_time: Optional[datetime] = None
    updated_time: Optional[datetime] = None


class UploadRenamePreviewRequest(BaseModel):
    """重命名预览：指定源文件名与任务参数，返回输出文件名（不落库）。"""

    model_config = ConfigDict(extra="forbid")

    filename: str = Field(min_length=1, max_length=512)
    season: int = Field(default=1, ge=1, le=99)
    start_episode: int = Field(default=1, ge=1, le=9999)
    rename_rule_id: Optional[int] = Field(default=None, ge=1)
    template: Optional[str] = Field(default=None, max_length=256)
    episode_pattern: Optional[str] = Field(
        default=None,
        max_length=256,
        description="自定义集数提取正则；留空时使用规则或默认规则",
    )


class UploadRenamePreviewResponse(BaseModel):
    matched: bool
    message: str = ""
    source_name: Optional[str] = None
    output_name: Optional[str] = None
    absolute_episode: Optional[int] = None
    season: Optional[int] = None
    episode: Optional[int] = None


class UploadTaskCreate(BaseModel):
    """新增上传任务。

    ``name`` 留空时由 ``remote_dir`` 按 STRM 任务命名规则自动派生；
    ``server_id`` 留空且只有一个启用服务器时自动绑定（单服务器项目无需前端选择）。
    """

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, max_length=128)
    local_dir: str = Field(min_length=1, max_length=1024)
    remote_dir: str = Field(min_length=1, max_length=1024)
    server_id: Optional[int] = Field(default=None, ge=1)
    season: int = Field(default=1, ge=1, le=99)
    start_episode: int = Field(default=1, ge=1, le=9999)
    rename_rule_id: Optional[int] = Field(default=None, ge=1)
    is_active: bool = True


class UploadTaskUpdate(BaseModel):
    """修改上传任务：字段为 None 表示不修改。

    旧任务（``server_id`` 为空或服务器已删除）必须提交 ``remote_dir`` 重新选择目标目录；
    服务器由单服务器项目自动绑定（显式传 ``server_id`` 时以传入值为准）。
    """

    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    local_dir: Optional[str] = Field(default=None, min_length=1, max_length=1024)
    remote_dir: Optional[str] = Field(default=None, min_length=1, max_length=1024)
    server_id: Optional[int] = Field(default=None, ge=1)
    season: Optional[int] = Field(default=None, ge=1, le=99)
    start_episode: Optional[int] = Field(default=None, ge=1, le=9999)
    rename_rule_id: Optional[int] = Field(default=None, ge=1)
    is_active: Optional[bool] = None


class UploadTaskResponse(BaseModel):
    id: int
    name: str
    local_dir: str
    remote_dir: str
    server_id: Optional[int] = None
    server_name: Optional[str] = None
    season: int
    start_episode: int
    rename_rule_id: Optional[int] = None
    rename_rule_name: Optional[str] = None
    is_active: bool = True
    created_time: Optional[datetime] = None
    updated_time: Optional[datetime] = None


# ---------------------------------------------------------------------------
# 执行 / 文件记录
# ---------------------------------------------------------------------------


class UploadExecutionCreate(BaseModel):
    """创建单任务执行记录（仅落库，不启动）。"""

    model_config = ConfigDict(extra="forbid")

    task_id: int = Field(ge=1)
    conflict_policy: str = Field(default="skip", pattern="^(skip|overwrite|suffix)$")
    concurrency: int = Field(default=2, ge=1, le=8)
    retry_times: int = Field(default=3, ge=0, le=10)
    dry_run: bool = False


class UploadExecutionBatchCreate(BaseModel):
    """批量创建执行记录（多任务，共享同一组执行参数）。"""

    model_config = ConfigDict(extra="forbid")

    task_ids: list[int] = Field(min_length=1)
    conflict_policy: str = Field(default="skip", pattern="^(skip|overwrite|suffix)$")
    concurrency: int = Field(default=2, ge=1, le=8)
    retry_times: int = Field(default=3, ge=0, le=10)
    dry_run: bool = False


class UploadExecutionStart(BaseModel):
    """启动已创建的执行记录。"""

    model_config = ConfigDict(extra="forbid")

    execution_id: int = Field(ge=1)
    task_id: int = Field(ge=1)


class UploadExecutionCancel(BaseModel):
    """取消正在运行的上传执行。"""

    model_config = ConfigDict(extra="forbid")

    execution_id: int = Field(ge=1)


class UploadFileRecordResponse(BaseModel):
    id: int
    execution_id: int
    local_path: str
    remote_name: str
    relative_dir: str = ""
    remote_path: Optional[str] = None
    size: int = 0
    md5: str = ""
    status: str = "pending"
    phase: str = "scan"
    reason: Optional[str] = None
    remote_file_id: Optional[int] = None
    replaced_file_id: Optional[int] = None
    created_time: Optional[datetime] = None
    updated_time: Optional[datetime] = None


class UploadBatchDeleteRequest(BaseModel):
    """批量删除请求：上传任务 / 重命名规则共用。"""

    ids: list[int] = Field(default_factory=list, min_length=1, max_length=500)


class UploadExecutionResponse(BaseModel):
    id: int
    task_id: int
    task_name: str
    local_dir: str
    remote_dir: str
    server_id: Optional[int] = None
    season: int
    start_episode: int
    rename_rule_id: Optional[int] = None
    template: str
    episode_pattern: Optional[str] = None
    conflict_policy: str
    concurrency: int
    retry_times: int
    dry_run: bool
    status: str
    file_total: int = 0
    file_success: int = 0
    file_skipped: int = 0
    file_failed: int = 0
    bytes_uploaded: int = 0
    duration_seconds: Optional[int] = None
    log_path: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    trigger_source: str = "manual"
    trigger_ref: Optional[str] = None
    trigger_name: Optional[str] = None
    started_time: Optional[datetime] = None
    finished_time: Optional[datetime] = None
    created_time: Optional[datetime] = None
