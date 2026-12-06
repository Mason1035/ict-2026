#!/bin/bash
set -euo pipefail
/usr/bin/ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 zhishao-fangzai "sed -n 's/^EDGE_ADMIN=//p' /etc/ict-windows-edge.env" | /usr/bin/tr -d '\r\n' | /usr/bin/pbcopy
/usr/bin/open 'https://123.249.30.2/gateway-keys'
printf '管理员凭据已复制，请在网页粘贴并登录。生成的网关 API 密钥填入 Windows 客户端。\n'
