class Registry:
    """核心只依赖插件契约，不认识任何行业公式。"""
    def __init__(self): self.plugins = {}
    def register(self, plugin):
        if plugin.key in self.plugins or plugin.contract != 1:
            raise ValueError('duplicate or incompatible plugin')
        self.plugins[plugin.key] = plugin
    def compute(self, industry, rows): return self.plugins[industry].compute(rows)
