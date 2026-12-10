"""Industry-neutral ports. Implementations are injected at composition time."""
# 本模块定义 Agent 扩展契约。当前运行链在 worker.calculate，
# 同步指标 API 则使用 app.platform_core.registry 中的计算插件注册表。
from dataclasses import dataclass
from typing import Protocol,Mapping,Any
@dataclass(frozen=True)
class Manifest:
    industry: str
    version: str
    contract: int=1
# 模型适配器通过结构化消息和输出 Schema 交互。Protocol 描述调用约定，
# 运行期的输出验证要由调用方实现。接入时应在服务端使用连接凭据，
# 构造 messages 时只放任务所需且授权可见的数据和证据引用。
class ModelPort(Protocol):
    def generate(self, messages: list[dict], schema: Mapping[str,Any]) -> dict: ...
# context 适合承载服务端解析的租户、门店、快照等可信信息，arguments 承载业务参数。
# 接入工具时，权限校验、超时和输入校验需由执行层落实。
class ToolPort(Protocol):
    def invoke(self, context: Mapping[str,Any], arguments: Mapping[str,Any]) -> dict: ...
class IndustryPlugin(Protocol):
    manifest: Manifest
    def tools(self) -> Mapping[str,ToolPort]: ...
class Registry:
    def __init__(self): self._plugins={}
    def register(self, plugin: IndustryPlugin):
        # 注册时检查行业唯一性、契约版本与工具命名空间，例如 hotel.profit_bridge。
        # 命名空间用于防止行业工具名称冲突，运行时能否调用仍取决于授权策略。
        m=plugin.manifest
        if m.contract!=1 or not m.industry or m.industry in self._plugins: raise ValueError('incompatible or duplicate plugin')
        if any(not k.startswith(m.industry+'.') for k in plugin.tools()): raise ValueError('tool namespace')
        self._plugins[m.industry]=plugin
    def resolve(self,industry): return self._plugins[industry]
