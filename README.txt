校园跑腿平台 · 任务 D 后端交付
基础版本 31189be。包含 F13 和本次 D9、D10、D12、D8、D11 的变更文件。
使用已有项目运行。打开项目根目录后，按需选择一种合入方式：
1. 已应用 F13 时，用 git am 加 patches/0002 开头的完整文件路径。
2. 从基础版本开始时，用 git am 依次应用 0001 和 0002。
3. 无需 Git 补丁时，可对照 backend/ 内的文件与项目同路径文件合并。
验证：在 backend 下执行 python manage.py test errand.tests --noinput
过期处理：在 backend 下执行 python manage.py close_expired_tasks。每次扫描截至启动时已到期的招募中订单，每批 100。定期运行请交由部署环境调度。
后台统计：days 默认 30，可取 1 至 366。daily、categories 按 UTC 窗口统计；顶部 KPI 按窗口内最近有订单的创建日期统计（kpi_date），GMV 为这些订单实际结算的跑腿员入账与平台佣金之和。runner_rank 为累计排行；disputes 是当前待裁决队列。
