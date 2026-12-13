# 坐伴 SitWell 云同步服务：本地 / 局域网部署

本目录用 Docker Compose 启动两个容器：

- `db`：PostgreSQL 17，数据保存在命名卷 `sitwell_pgdata`，不对外暴露端口；
- `server`：SitWell 服务端（FastAPI），启动时先自动执行数据库迁移，再监听 `0.0.0.0:8000`。

> **注意：这是临时的局域网方案。** 当前配置走明文 HTTP，只适合在自己家里或实验室的局域网里使用。
> 在公网部署之前，**必须**在前面加一层 HTTPS 反向代理（例如 Caddy），并且不要再把 8000 端口直接暴露出去。见文末“上公网前”。

## 1. 准备配置

```bash
cp deploy/.env.example deploy/.env
```

编辑 `deploy/.env`：

| 变量 | 说明 |
|---|---|
| `SITWELL_JWT_SECRET` | JWT 签名密钥，至少 32 个字符。生成方法：`python -c "import secrets; print(secrets.token_urlsafe(48))"`。仍用默认值或太短时服务会拒绝启动 |
| `POSTGRES_PASSWORD` | 数据库密码。它会拼进连接串，所以请只用字母和数字 |
| `SITWELL_PUBLIC_BASE_URL` | 手机访问服务器用的地址，会写进扫码登录的二维码，例如 `http://192.168.1.10:8000` |
| `SITWELL_PORT` | 宿主机端口，默认 `8000` |

查看本机局域网 IP：Linux 用 `ip -4 addr`，Windows 用 `ipconfig`，macOS 用 `ipconfig getifaddr en0`。建议在路由器里给这台电脑固定 IP，否则 IP 变了以后手机就连不上，二维码也会失效。

## 2. 启动 / 停止

在仓库根目录执行（构建上下文是仓库根目录，因为服务端依赖 `packages/protocol`）：

```bash
docker compose -f deploy/compose.yaml up -d --build   # 构建并启动
docker compose -f deploy/compose.yaml ps              # 查看状态（server 应为 healthy）
docker compose -f deploy/compose.yaml logs -f server  # 查看日志
docker compose -f deploy/compose.yaml down            # 停止（数据卷保留）
```

如果提示 `permission denied ... docker.sock`，说明当前用户不在 `docker` 组里。可以执行 `sudo usermod -aG docker $USER` 后重新登录，或者用 sudo 运行上面的命令。

验证服务：

```bash
curl http://127.0.0.1:8000/api/v1/health      # {"status":"ok","version":"..."}
```

浏览器打开 `http://<局域网IP>:8000/docs` 可以看到交互式 API 文档。

## 3. 让手机连上

1. 手机和电脑连同一个 Wi-Fi（访客网络通常开启了“设备隔离”，连不上）。
2. 先在手机浏览器打开 `http://<局域网IP>:8000/api/v1/health`，能看到 `{"status":"ok"...}` 就说明网络通了。
3. 在桌面端登录后生成“手机扫码登录”二维码，用手机 App 扫码即可；也可以在手机上手动填写服务器地址和账号密码登录。

### 防火墙

访问不通时多半是防火墙拦截了 8000 端口：

- Linux（firewalld）：`sudo firewall-cmd --add-port=8000/tcp --permanent && sudo firewall-cmd --reload`
- Linux（ufw）：`sudo ufw allow from 192.168.0.0/16 to any port 8000 proto tcp`
- Windows：在“Windows Defender 防火墙 → 高级设置 → 入站规则”中新建规则，放行 TCP 8000，并且只勾选“专用”网络。

只放行局域网网段，**不要**在路由器上把 8000 端口映射到公网。

## 4. 备份与恢复

备份（生成一个 SQL 文件）：

```bash
docker compose -f deploy/compose.yaml exec -T db pg_dump -U sitwell -d sitwell --clean --if-exists > sitwell-$(date +%F).sql
```

恢复（会覆盖现有数据）：

```bash
docker compose -f deploy/compose.yaml exec -T db psql -U sitwell -d sitwell < sitwell-2026-12-13.sql
```

可以把备份命令写进 cron，定期执行。备份文件里有账号信息（密码只以 argon2 哈希的形式保存），请妥善保管。
注意：`docker compose down -v` 会**删除数据卷**，执行前务必先备份。

## 5. 上公网前（必须做）

- 用 HTTPS 反向代理放在服务前面，例如 Caddy：

  ```
  sitwell.example.com {
      reverse_proxy server:8000
  }
  ```

  然后把 `SITWELL_PUBLIC_BASE_URL` 改成 `https://sitwell.example.com`，去掉 compose 里 `server` 的 `ports` 映射（只让 Caddy 访问它），并在 `server` 的启动命令里加上 `--proxy-headers --forwarded-allow-ips=<Caddy 容器的 IP 或网段>`，这样限流才能拿到真实的客户端 IP。
- 使用足够强的 `SITWELL_JWT_SECRET` 和数据库密码，并定期备份。
- 登录和扫码接口的限流保存在进程内存里，只对单个进程有效，重启后清零。公网环境建议在反向代理层再加一层限流。

## 附：不用 Docker 的本地开发

```bash
# 在仓库根目录
export SITWELL_ENV=dev                                  # 允许使用默认 JWT 密钥
export SITWELL_DATABASE_URL=sqlite:///./data/sitwell-server.db
mkdir -p data
uv run sitwell-server migrate                           # 建表 / 升级
uv run sitwell-server serve --host 127.0.0.1 --port 8000
# 想让手机访问，就改成 --host 0.0.0.0，并设置 SITWELL_PUBLIC_BASE_URL
```

运行测试：`cd apps/server && ../../.venv/bin/python -m pytest -q`
