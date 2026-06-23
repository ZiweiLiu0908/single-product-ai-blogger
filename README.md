# 单品带货品牌号创建系统

独立前后端系统，包含任务工作台、Prompt 配置页、Gemini/Evolink 调用接口和 Docker 部署配置。

## 本地运行

```bash
cp .env.example .env
docker compose up --build
```

访问：

```text
http://localhost
```

## Prompt 配置

默认 Prompt 会从 `单品带货品牌号创建模块PRD.md` 自动加载。页面中可逐个修改并保存，也可恢复 PRD 默认值。
