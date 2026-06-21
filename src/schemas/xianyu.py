from typing import Optional, List
from pydantic import BaseModel, Field


class XianyuPublishRequest(BaseModel):
    title: str = Field(..., description="商品标题")
    price: str = Field(..., description="价格（元）")
    description: str = Field(..., description="商品描述")
    images: Optional[List[str]] = Field(default=None, description="图片本地路径列表")


class XianyuStatusResponse(BaseModel):
    logged_in: bool = False
    browser_ready: bool = False
