## dailyTimelapse

### 说明
1. main.py -- 拍照主程序.
2. archive.py -- 合并归档和上传程序, 用于定时归档每日的快照.
3. config-example.yml -- 配置文本, 使用时修改文件名为 "config.yml".
4. 默认每日快照目录为"images",归档目录为"archive",程序会在运行时自动创建.

### 部署
1. 修改config-example.yml文件为config.yml
2. 在config.yml文件中添加自己的APP_ID和SCOPES
3. 在系统cron中添加定时任务:
`例如: 0 1 * * * /usr/bin/python /home/corttchan/app/timelapse/archive.py`
