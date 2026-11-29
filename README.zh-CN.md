# PAI（Personal Assistant AI，个人 AI 助手）中文说明

[English README](README.md) · [用户手册（英文）](MANUAL.md) · [桌面版说明（英文）](DESKTOP.md) · [AI 数据边界（英文）](AI_DATA_POLICY.md)

> 桌面版（[第 4 节](#4-桌面版windows-exe)）是主要使用方式；只在浏览器中运行的版本保存在 `webapp` 分支。

PAI 是一个类似 ChatGPT 的个人 AI 工作台，使用你自己的模型：默认是你自己的 [Ollama](https://ollama.com) 服务器，也可以在 **AI settings** 里改用 OpenAI、Azure OpenAI、DeepSeek 等 API 服务。除了聊天，它还集成了：

- **聊天**：文字、图片和文本附件，带分类和总结
- **PDF 项目与学习中心**：回答会标出引用的具体页码
- **可复用的技能（skills）**
- **写作库**：让模型学会你的写作风格
- **资料库（Library）**
- **地点与行程（Places）**
- **日历、待办和笔记**
- **邮件助手（Emailer）**

程序和你的数据都保存在你自己的电脑上；模型运行在你指定的地方，可以是本机、一台通过 SSH 隧道连接的工作站，或你选择的 API 服务。

![项目聊天：回答引用 PDF 的具体页码，给出后续选项，并列出所用的段落](docs/screenshots/chat.png)

## 目录

1. [整体架构](#1-整体架构)
2. [网页版与桌面版（exe）：区别与选择](#2-网页版与桌面版exe区别与选择)
3. [快速开始：网页版](#3-快速开始网页版)
4. [桌面版（Windows exe）](#4-桌面版windows-exe)
5. [AI 设置：Ollama 或 API 服务](#5-ai-设置ollama-或-api-服务)
6. [功能详解](#6-功能详解)
7. [数据存储与隐私](#7-数据存储与隐私)
8. [设置项（.env）](#8-设置项env)
9. [文件结构](#9-文件结构)
10. [测试](#10-测试)
11. [常见问题](#11-常见问题)

---

## 1. 整体架构

```
浏览器（网页版）或 PAI.exe 窗口（桌面版）
        │
        ▼
http://127.0.0.1:<端口>  ──>  本机上的 Django 程序（chat.py）和本地数据
                                   │
                                   ├──> 聊天模型：Ollama（直连或经 SSH 隧道），
                                   │    或 AI settings 里选的 API 服务（OpenAI / Azure OpenAI / DeepSeek / 其他）
                                   └──> 向量（embedding）模型：始终是 Ollama
```

- **`chat.py`** 是服务器：全部业务逻辑都在这一个 Django 文件里（聊天、项目、笔记、待办、日历、资料库、设置……）。
- **`index.html`** 是你看到的整个页面（单页应用）；**`itinerary_app/`** 是地点与行程（Places）的 Django 应用，数据库为 SQLite（`travel.sqlite3`）。
- **`skills/`** 是内置技能；**`desktop.py`** 是桌面版入口，把同一套程序包进一个 Windows 窗口。
- 程序只在本机 `127.0.0.1` 上监听，**没有登录功能**，不要把它暴露到网络上。

---

## 2. 网页版与桌面版（exe）：区别与选择

### 2.1 为什么已经有能用的网页版，还要做 exe？

一句话：**exe 不是另一个程序，而是把同一个网页应用连同 Python 一起打包，换了一种启动方式。** 它解决的是"怎么启动、在哪台电脑上能用"，而不是"功能"。如果你只在自己这台电脑上用、也习惯开终端，网页版已经够用，exe 不是必需的。

| | 网页版（Web app） | 桌面版（exe） |
|---|---|---|
| 怎么启动 | 打开 WSL 终端 → 激活 venv → `python chat.py runserver` → 打开浏览器 | 双击 `PAI.exe` |
| 需要什么 | WSL（或 Python 环境）、安装好的依赖包 | 只要 Windows 10/11，不用装 Python 或 WSL |
| 界面 | 浏览器里的一个标签页 | 独立窗口，像普通桌面软件 |
| 数据位置 | WSL 里的 `~/.local/share/ollama_web` | `%LOCALAPPDATA%\PAI` |
| 设置文件 | 仓库里的 `.env` | `%LOCALAPPDATA%\PAI\.env` |
| 关闭 | 关掉标签页后服务器仍在终端里运行，要手动 `Ctrl+C` | 关窗口，服务器和子进程一起结束 |

**做 exe 的实际好处：**

1. **能给别人用，或在别的电脑上用。** 这是最主要的理由。网页版要求对方安装 WSL、Python 和一堆依赖，还要会用终端；exe 复制过去双击就能运行。
2. **日常启动更省事。** 不用每次开终端、激活环境、记命令，也不会忘了关服务器。
3. **更稳妥的运行细节：**
   - 只监听本机，网络上的其他电脑访问不到；
   - 同一份数据同时只能开一个 PAI，避免两个程序互相覆盖保存；
   - 关闭甚至强制结束时，后台进程一起结束，不留残余；
   - 端口按数据文件夹固定，界面设置和麦克风授权在重启后都保留。
4. **数据和程序分开。** 数据在 `%LOCALAPPDATA%\PAI`，换新版本的 exe 不影响数据；升级数据库前会自动备份。

**代价（同样要考虑）：**

- **两份数据各自独立。** 网页版和 exe 各用各的数据，在一边新建的聊天在另一边看不到。
- **改了代码要重新打包。** 网页版改完代码重启就生效；exe 是一个快照，要重新运行 `build_windows.ps1`（约 15 分钟）。
- **体积和启动时间。** 文件夹版约 210 MB、启动约 5 秒；单文件版约 76 MB、启动约 16 秒。
- **依赖并没有消失。** AI 功能仍然需要 Ollama 或你设置的 API 服务；Markdown 显示等仍需要联网，这和网页版一样。
- **没有数字签名。** 第一次运行时 Windows 可能弹出 SmartScreen 警告（点"更多信息" → "仍要运行"）。

**建议：**

- **开发、改代码时用网页版。** 它是"源头"，改完马上生效。
- **日常使用或给别人用时用 exe。** 双击即开，不依赖终端和 WSL。
- **只在这台电脑上自己用、又习惯终端的话，继续用网页版完全没问题。** exe 可以留着，等需要分享时再用。

### 2.2 两个 exe：`dist` 和 `dist-onefile` 用哪个？

构建脚本会生成两个版本，功能完全相同，使用同一份数据（`%LOCALAPPDATA%\PAI`），区别只在打包方式：

| | `dist\PAI\PAI.exe`（文件夹版） | `dist-onefile\PAI.exe`（单文件版） |
|---|---|---|
| 形态 | `PAI.exe` 加旁边的 `_internal` 文件夹，共约 210 MB | 一个约 76 MB 的文件 |
| 启动 | 约 5 秒 | 约 16 秒：每次启动先把自己解压到 `%TEMP%`，杀毒软件也会每次扫描 |
| 移动 | 必须整个 `PAI` 文件夹一起移动，单独的 `PAI.exe` 无法运行 | 复制一个文件即可 |
| 适合 | **日常在本机使用** | 发给别人或带到另一台电脑 |

**日常请用文件夹版。** 建议把整个 `C:\Users\<你>\AppData\Local\PAI-build\dist\PAI` 文件夹复制到一个固定位置（例如 `%LOCALAPPDATA%\Programs\PAI`），再右键其中的 `PAI.exe` → **发送到 → 桌面快捷方式**。原因是下次运行构建脚本会覆盖 `dist\PAI`；如果当时 PAI 正在从那里运行，覆盖还会失败。数据不受影响，因为数据不在程序旁边。

两个版本不要同时打开同一份数据：第二个会提示 "PAI is already running"。

---

## 3. 快速开始：网页版

需要 Python 3.10+，以及一个能连接到的 Ollama 服务器（或改用 API 服务，见[第 5 节](#5-ai-设置ollama-或-api-服务)）。

**只需做一次：**

1. 在本文件夹安装依赖：
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate        # Windows PowerShell：.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```
2. 在 Ollama 服务器上下载一个聊天模型和一个向量模型（用于 PDF 搜索）：
   ```bash
   ollama pull YOUR_CHAT_MODEL      # 支持 tools 才能用技能，支持 vision 才能看图片
   ollama pull nomic-embed-text
   ```
3. 创建设置文件，然后在 `.env` 中填写 `OLLAMA_URL` 和 `OLLAMA_MODEL`：
   ```bash
   cp .env.example .env             # Windows PowerShell：copy .env.example .env
   ```
   Ollama 在本机：`OLLAMA_URL=http://127.0.0.1:11434`。Ollama 在另一台电脑：保持 `http://127.0.0.1:11435`，并使用下面的隧道。

**每次使用：**

1. 仅当 Ollama 在另一台电脑上时，在另一个终端打开隧道并保持运行：
   ```bash
   ssh -N -L 11435:127.0.0.1:11434 YOUR_USER@YOUR_HOST
   ```
2. 启动程序：
   ```bash
   source .venv/bin/activate
   python chat.py runserver         # 换端口：python chat.py runserver 8080
   ```
3. 打开 <http://127.0.0.1:8000>，用 `Ctrl+C` 停止。

**检查安装**（不需要 Ollama）：`python test_chat.py` 输出 `ok` 即正常。

---

## 4. 桌面版（Windows exe）

### 4.1 工作方式

`desktop.py` 在程序内部启动 `chat.py` 里的 Django，由 [Waitress](https://docs.pylonsproject.org/projects/waitress/) 提供服务，只监听 `127.0.0.1`（其他电脑无法访问），并用 Microsoft Edge WebView2 显示在一个 [pywebview](https://pywebview.flowrl.com/) 窗口里。

- **端口固定：** 端口按数据文件夹固定（20000–29999 之间），所以页面保存的设置和麦克风授权在多次启动之间保持不变；如果端口被其他程序占用，就换下一个空闲端口。
- **干净退出：** 关闭窗口，甚至强制结束 PAI 时，服务器和子进程（WebView2、知识图谱构建）都会一起结束。
- **单实例：** 同一份数据只能运行一个 PAI。
- **网页版不受影响：** `python chat.py runserver` 照常可用。

### 4.2 文件和数据放在哪里

| 内容 | 位置 |
|---|---|
| 程序（文件夹版） | `PAI\PAI.exe` 和旁边的 `PAI\_internal` 文件夹，两者要放在一起 |
| 程序（单文件版） | `PAI.exe`，每次启动解压到临时文件夹 |
| 设置 | `%LOCALAPPDATA%\PAI\.env`（首次启动时创建，内容与 [.env.example](.env.example) 相同但全部注释掉） |
| 数据 | `%LOCALAPPDATA%\PAI\data`（聊天、论文、待办、笔记、日历、资料库、地点数据库） |
| 日志 | `%LOCALAPPDATA%\PAI\logs\pai.log` |
| WebView2 浏览器数据 | `%LOCALAPPDATA%\PAI\webview`（cookie、页面保存的界面设置） |

`PAI.exe` 旁边不写入任何东西，所以用新版本替换它不会丢数据。新版本需要升级地点数据库时，会先在旁边保存一份 `travel.sqlite3.before-upgrade-<日期>.bak`。想把数据放在别处，在 `%LOCALAPPDATA%\PAI\.env` 中设置 `DATA_DIR=`（不要放进 OneDrive）。

### 4.3 运行要求

- Windows 10 或 11，64 位。
- **Microsoft Edge WebView2 Runtime。** Windows 11 自带；较新的 Windows 10 会通过 Windows 更新安装。如果缺少，PAI 会提示并打开下载页，安装 *Evergreen Bootstrapper* 后再启动即可：<https://developer.microsoft.com/microsoft-edge/webview2/>
- AI 功能需要 Ollama（默认 `http://127.0.0.1:11435`，即 SSH 隧道）或一个 API 服务，在程序里的 **AI settings** 中设置。
- 与网页版一样，以下功能需要联网：
  - 聊天和笔记中的 Markdown 显示（marked 和 DOMPurify 从 jsDelivr 加载）
  - 录音的 MP3 编码器和浏览器内转写
  - 地点的地图、底图和地点搜索

### 4.4 把网页版的数据搬进桌面版

桌面版一开始没有数据。要导入 WSL 里网页版的数据，先关闭 PAI。然后在 WSL 中运行 `wslpath -w ~/.local/share/ollama_web` 查出这个文件夹在 Windows 下的路径（类似 `\\wsl.localhost\Ubuntu\home\<WSL 用户名>\.local\share\ollama_web`；**WSL 用户名可能和 Windows 用户名不同**）。

在**命令提示符（cmd）**中运行：

```bat
robocopy "\\wsl.localhost\Ubuntu\home\<WSL 用户名>\.local\share\ollama_web" "%LOCALAPPDATA%\PAI\data" /E /R:2 /W:2
```

在 **PowerShell** 中，把目标写成 `"$env:LOCALAPPDATA\PAI\data"`。`%LOCALAPPDATA%` 只在 cmd 中有效，`$env:LOCALAPPDATA` 只在 PowerShell 中有效；用错了，robocopy 会把它当成一个普通文件夹名，复制到当前目录下。

这条命令做的事：

- **从** WSL 中网页版的数据文件夹，**复制到**桌面版的数据文件夹 `C:\Users\<你>\AppData\Local\PAI\data`。
- 复制的内容：聊天（含附件）、PDF 项目（含论文、段落、向量和知识图谱）、笔记和项目文件、待办、日历、Daystreak、资料库、写作库、地点数据库。
- 是**复制而不是移动**，WSL 中的原件不变；目标中已有的文件不会被删除。
- `/E` 包含所有子文件夹；`/R:2 /W:2` 遇到被占用的文件只重试两次、每次等 2 秒（robocopy 默认会重试一百万次、每次等 30 秒）。
- **不包括设置：** 设置在仓库的 `.env` 里而不在数据文件夹中。请打开桌面版的 **AI settings** 设置 Ollama 地址和模型；受密码保护的笔记项目，要把仓库 `.env` 中对应的 `NOTES_PASSWORD_...` 行复制到 `%LOCALAPPDATA%\PAI\.env`，否则这些项目打开时就没有密码保护了。

复制一次即可。之后网页版和桌面版各有一份数据，互不同步。单个项目也可以用 **Export project** 和 **Projects → Import** 迁移（见[第 6.2 节](#62-项目与学习中心projects--learning-hubs)）。

### 4.5 构建 exe

在 Windows 10/11 x64 上，于仓库文件夹中运行：

```powershell
powershell -ExecutionPolicy Bypass -File build_windows.ps1
```

**构建脚本会做什么：**

- 从 nuget.org 下载固定版本的便携 CPython 3.12 到 `%LOCALAPPDATA%\PAI-build`（**不在系统中安装任何东西**）。
- 用 [requirements.txt](requirements.txt) 和固定版本的 [requirements-desktop.txt](requirements-desktop.txt) 创建一个全新的虚拟环境。
- 用 [pai_desktop.spec](pai_desktop.spec) 构建，并对每个版本运行自检。

**它读取的：** 仓库中的程序文件（`desktop.py`、`chat.py`、`pai_urls.py`、`itinerary_app\`、`index.html`、`icons\`、`templates\`、`skills\`、`.env.example` 等）。**不读取** `.env`、你的数据或测试文件。

**它写入的（全部在 `%LOCALAPPDATA%\PAI-build\` 中）：**

| 位置 | 内容 |
|---|---|
| `dist\PAI\` | 文件夹版 |
| `dist-onefile\PAI.exe` | 单文件版 |
| `work\`、`work-onefile\` | 临时构建文件 |
| `build-versions.txt` | 构建所用的每个包的版本 |

每次运行都会覆盖上一次的结果。构建过程不会复制、修改你的数据，也不会碰仓库里的 `.env` 和 `%LOCALAPPDATA%\PAI`。

**可选参数：** `-SkipOneFile`、`-SkipCheck`、`-WorkDir <文件夹>`。构建故意放在 OneDrive 之外，因为 OneDrive 会在 PyInstaller 改写文件时锁住它们。

不构建也可以在 Windows 上用 `python desktop.py` 从源码运行桌面版（需要先 `pip install -r requirements.txt -r requirements-desktop.txt`）。

### 4.6 自检

`PAI.exe --check` 会在不打开窗口的情况下测试主要功能：

- 页面、图标和静态文件
- 地点页面和数据库
- 保存并读回一条待办
- 上传并下载一个非英文文件名的项目文件
- 一次加密的项目导出
- PDF 文字提取
- 知识图谱工具

它会写入测试记录，所以只在 `PAI_HOME` 指向一个临时文件夹时才会运行。结果写在 `<PAI_HOME>\logs\check.txt` 中，全部通过时退出码为 0。构建脚本在自检时会创建临时文件夹 `%TEMP%\PAI check <随机名>`：通过后删除，失败时保留以便查看日志。

### 4.7 已知限制

- 仓库的 `.env` 永远不会被打包，每台电脑需要在 `%LOCALAPPDATA%\PAI\.env`（或 **AI settings**）中单独设置。
- 暂无自定义程序图标（使用 PyInstaller 默认图标）；可执行文件未签名，首次运行可能出现 SmartScreen 提示。
- 窗口里可以按 F12 打开开发者工具，和浏览器一样。
- 网页版中会在新标签页打开的链接（论文 PDF、知识图谱）会在默认浏览器中打开，地址同样是本机，只在 PAI 运行时可用。
- 离线时，聊天列表、待办和日历仍可使用，但 Markdown 显示失败，已保存的聊天无法打开（与网页版相同）。

---

## 5. AI 设置：Ollama 或 API 服务

点击侧边栏底部的 **AI settings**（齿轮图标），网页版和桌面版相同。

**可以选择聊天模型运行在哪里：**

| 选项 | 预填内容 |
|---|---|
| **Ollama (your own server)**（默认） | Ollama 地址、聊天模型、思考强度（Thinking）、向量模型 |
| **OpenAI** | 地址 `https://api.openai.com/v1`，建议模型 `gpt-5-mini`、`gpt-5`、`gpt-4.1-mini` |
| **Azure OpenAI** | 地址格式 `https://YOUR-RESOURCE.openai.azure.com/openai/v1`（Azure 的 v1 API）；"Model" 一栏变为 **Deployment name**，填你的部署名 |
| **DeepSeek** | 地址 `https://api.deepseek.com`，建议模型 `deepseek-chat`、`deepseek-reasoner` |
| **Other OpenAI-compatible API** | 任何兼容 OpenAI 接口的服务（例如本机的 LM Studio） |

建议的模型名只是提示，可以填写任何模型名。

**Save and test** 会把设置保存到 `.env`（网页版是仓库的 `.env`，桌面版是 `%LOCALAPPDATA%\PAI\.env`），**无需重启立即生效**，然后向模型发一个只要求回答一个词的测试问题，显示回复或服务返回的错误。

**哪些功能跟随这个设置：** 所有 AI 功能，包括带技能和工具的聊天、图片、标题、待办和日历的 AI 填写、地点的 Inspire Me、总结、资料元数据提取，以及知识图谱构建。

**例外：** 论文"按意思搜索"始终使用 **Ollama 的向量模型**；如果换成别的向量模型，已有论文的向量就无法使用了。

**API 密钥的安全措施：**

- 密钥只保存在你的电脑上（`.env`），页面永远不会再显示它，只显示"已保存"。
- 更换服务地址会忘掉已保存的密钥，所以 OpenAI 的密钥不会误发给 DeepSeek。
- API 服务必须使用 `https://`，除非它运行在你自己的电脑上。

**隐私提示：** 选择 API 服务后，PAI 平时发给 AI 的所有内容都会发到该公司，并受其条款约束，包括你的问题和聊天记录、附件和图片、论文段落、你提问的笔记等。设置窗口会提示这一点，[AI_DATA_POLICY.md](AI_DATA_POLICY.md) 也已同步更新。

**限制：**

- 思考强度（Thinking）只对 Ollama 有效；API 服务使用各自默认的推理方式。
- `deepseek-reasoner` 可能不接受 PAI 的技能工具，建议用 `deepseek-chat`；DeepSeek 不能读取图片。
- 需要填表的功能（待办和日历的 AI 填写、Inspire Me）对 API 服务要求 JSON 的方式比 Ollama 宽松，但 PAI 在使用前都会检查结果。

---

## 6. 功能详解

### 6.1 聊天（Chats）

- 用 **New chat** 开始新聊天，在右上角选择 **Category**（Work、Research、Life 或 Miscellaneous），然后输入。**Enter** 发送，**Shift+Enter** 换行。
- 回答会流式显示并带格式；回答上方的 **Thinking** 显示模型的推理过程；停止按钮会保留已生成的部分。
- 每个聊天的标题跟随讨论的主题，在每次回答后重写。
- 可以用 **+** 或粘贴来附加图片（需要支持视觉的模型）或 500 KB 以内的文本文件；PDF 请放进项目里。
- 当问题有歧义、好的答案取决于只有你能做的选择时，模型会问一个简短的问题，并在回复下方给出 2–4 个按钮选项。点击即可发送，也可以自己输入；只有最新的回复保留按钮。
- **压缩长聊天：** 用 **+** 旁边的压缩按钮，聊天接近模型上下文窗口时它会变成琥珀色；任何时候都可以输入 `/compact`（后面可以写要保留什么）。之后模型看到的是总结而不是之前的消息，但这些消息仍然显示在页面上。
- **总结：** Work 和 Research 标题旁的 **Summary** 可以总结该分类的聊天（全部、某个日期范围或选定的聊天），生成一个新聊天，你可以在里面继续追问。
- ◫ 按钮可以把侧边栏收起为图标；页面跟随系统的浅色或深色主题。

### 6.2 项目与学习中心（Projects / Learning hubs）

**项目按名字共享：** 在 **To-do**、**Notes**、**Calendar** 中任何地方创建的项目（例如 *PhD!*）都会出现在所有地方，**Projects** 面板列出全部项目。

- 打开一个还没有论文的项目会为它创建论文页面；项目页面链接到同名的 **To-dos**、**Notes** 和 **Calendar**。
- 重命名和删除只在各自功能内生效；删除 PDF 项目只删除它的论文。
- 共享名字不会把待办或笔记发给项目聊天。

**论文：**

- 一个项目最多 50 篇论文。打开 **Projects → New**，再 **Upload papers**：PDF、TXT、Markdown、HTML 或 EPUB，每个最多 50 MB（其他格式会转换成 PDF）。
- 聊天模型会根据前几页给文件重命名，用 `paper-overview` 技能为每篇论文写结构化概览，并为每个文件建立关键词和语义索引。
- 处理在后台进行：页面显示每一步并带有 **Cancel** 按钮，失败的文件可以直接重试，不用重新上传。

**提问：**

- 在 **New chat in project** 中，每个问题会检索最匹配的 8 段文字，模型据此回答。
- 引用如 `[1]` 会在对应页码打开 PDF，回答下方的 **Sources** 列出用到的段落；输入框中的 **All PDFs** 可以把问题限定在你勾选的论文上。
- **Build knowledge graph**（使用 graphify）会梳理论文之间的概念及其联系，项目聊天随后可以搜索这个图谱。
- **Export paper overviews (JSON)** 下载所有概览。

**学习中心：** 学习中心（learning hub）是用于一次文献综述的项目。

- 每篇新论文都会与已有论文做主题检查（on topic / borderline / off topic）。
- **Find sub-themes** 给论文分组；**Open topic graph** 显示分组和论文共有的主题。
- `/research-gaps`、`/conflicting-findings`、`/related-work-draft` 可以跨整个学习中心使用。
- **Convert to learning hub** 把已有项目转换为学习中心。

**把项目搬到另一台电脑：**

- 在项目页面点 **Export project**，下载一个 ZIP，包含论文（及其段落、向量和概览）、知识图谱、聊天、待办、笔记页面和文件、日历事件。
- 受密码保护的项目会要求输入密码，ZIP 用同一密码做 AES 加密：7-Zip 或 WinRAR 可以打开，Windows 资源管理器自带的 ZIP 功能不行。
- 在另一台电脑上选 **Projects → Import** 并选择 ZIP（需要时输入密码），项目会完全恢复原样，包括相同的密码。
- 如果那台电脑已有同名项目，导入会被拒绝，且不写入任何东西。
- 不包括：资料库的分类和标签、学习中心、Notes Ask 聊天和 Daystreak。只有两台电脑的 `OLLAMA_EMBED_MODEL` 相同时，向量才能通用。

### 6.3 技能（Skills）

技能是一个 `SKILL.md` 文件，写着某一类任务的指示。

- 每次发消息时，模型会拿到已安装技能及其触发条件的目录，按需加载，并在回答中注明用了哪些技能。
- 消息以 `/技能名` 开头可以强制使用某个技能；点击 **Skills** 下的技能会自动帮你输入。**Skills → Install** 可以添加你自己的 `SKILL.md`。
- 内置技能在 `skills/<分组>/<名称>/SKILL.md`，全部列在 [`skills/CATALOG.md`](skills/CATALOG.md) 中；修改技能头部后运行 `python chat.py catalog`。

### 6.4 资料库（Library）

打开 **Learning hubs → Library**，用类似 Zotero 的分类和子分类整理聊天图片、文本附件和项目论文。

- **Add PDF：** 直接上传 PDF（最多 50 MB）。**Extract paper metadata with AI** 默认开启，它只读取该 PDF 开头几页的文字来补全标题、作者、年份、出版物和 DOI；关闭它即为纯本地上传。
- **核对 AI 结果：** 在条目详情中用 **Fill missing metadata with AI** 重试；展开 **AI extraction evidence** 可以核对原文引用和页码。已有信息会保留，无依据的字段留空。
- **用到项目里：** 在学习中心或项目中选 **Add from Library**，可以把资料库的 PDF 加进去。分类名、标签和条目详情不会进入 AI 输入。
- **整理：** 一个条目可以放进多个分类；可以拖动选中的行到分类、批量加标签、按类型/标签/文字筛选。**Unfiled Items** 和 **Starred** 方便管理阅读清单。删除分类不会删除文件。
- 整理信息保存在 `DATA_DIR/library.json`，从不调用 AI。

### 6.5 地点（Places）

打开侧边栏的 **Places**，可以保存全球地图标记，记录到访日期、活动和印象，与行程相互独立。

- 点击地图或输入坐标即可添加地点。
- 地图下方可以创建多城市行程，安排活动、交通和住宿。
- 数据保存在本地的 `DATA_DIR/travel.sqlite3`。
- 地点搜索发给 OpenStreetMap Nominatim，地图底图来自 Esri；地点笔记不会发给这些服务或 AI。
- 只有在你点击 **Inspire Me** 后，才会把所选城市名发给 PAI 配置的聊天模型。

### 6.6 日历（Calendar）

- 支持月、周、日和议程视图，可以搜索标题、地点和描述。
- 新建事件时可以输入一句话描述（例如"下周五中午1点和 Mei 在 Tiong Bahru 吃午饭"），按 **Fill with AI** 由模型填表，保存前你自己核对。
- 支持颜色、全天或定时事件。全天事件的结束日期是"不含"的：10 月 25 日的一天事件结束于 10 月 26 日。
- **项目日历：** 每个项目都有自己的日历：显示该项目有日期的待办和 **Project** 字段为该项目的事件。**All calendars** 显示全部。
- **重复事件：** 支持每天、每周、每月、每年，可设结束日期。每月和每年重复可以使用**农历**，直接选农历月和日；包含闰月处理，不存在的日期会被跳过。
- **农历数据：** 来自香港天文台官方的公历–农历对照表（1901 年 2 月 19 日至 2100 年 2 月 8 日），并已逐日与天文计算核对。不使用浏览器自带的中国历法，因为它在某些月份会差一天。
- 事件保存在 `DATA_DIR/calendar.json`，定时事件使用浏览器的本地时区。这是本地日历，不支持 Google 同步、邀请和通知。

![日历月视图：事件、每天的农历日期，以及黄色的待办开始和红色的截止标记](docs/screenshots/calendar.png)

### 6.7 待办（To-do）与 Daystreak

**清单：**

| 清单 | 用途 |
|---|---|
| Inbox | 收集新任务 |
| Today | 今天要做的，包括开始日期或截止日期已过的任务，另有晚上的分区 |
| Upcoming | 已安排的未来任务 |
| Anytime | 随时可做的事 |
| Someday | 以后再说的想法 |
| Logbook | 已完成的任务，取消勾选即可重新打开 |
| Trash | 已删除的任务，可以恢复 |

**新建与编辑：**

- 可以快速输入，也可以打开 **New to-do** 用自然语言描述，再点 **Fill with AI** 起草标题、日期、备注、项目、标签和清单，确认后 **Save**。只会发送你输入的描述和浏览器的本地日期。
- 备注用 Markdown 写，在列表中点 **Notes** 展开。搜索可匹配标题、备注、项目、区域、标签或清单。

**Your week ahead 每周简报：**

- 在 To-do 最上方，由 AI 推荐未来七天最紧急的任务和下一步。
- 每周第一次访问时生成并缓存到下周一；平时编辑任务或刷新页面都不会重新生成。
- 点 **Regenerate summary** 可以立即重新生成。
- 简报会参考每个任务的备注和 Progress 的最新 1,000 个字符，所以更新进展后点 **Regenerate summary**，就能看到按新进展调整的建议。
- 模型不可用时，任务照常可用，简报可以稍后重试。
- 看完简报后，点卡片里的 **Update progress with AI**，用自己的话写下这周的进展，再点 **Draft updates**。AI 会把它整理成一张表，每个相关任务一行：任务、当前进展、要添加的进展。可以修改或取消勾选任意一行，然后点 **Update tasks** 并确认；勾选的内容会带上日期，追加到对应任务 Progress 的末尾。确认之前不会修改任何任务。只发送你输入的文字和进行中任务的标题与项目，不发送备注或已有的进展。

**和日历的联动：** 有日期的待办会在日历中显示为全天标记，**黄色**表示开始日期，**红色**表示截止日期；点击标记即可编辑或完成原任务。

**Daystreak：** 在 **To-do → Daystreak** 中添加一个过去的事件和日期，看已经过了多少天（今天算 0 天）。Daystreak 单独保存在 `DATA_DIR/daystreaks.json`，**从不发送给 AI**，也不出现在每周简报或日历中。

### 6.8 笔记（Notes）

- **结构：** 像 OneNote 一样，**项目**包含**分区（section）**，分区包含**页面**。快速草稿放在 **To be classified**，以后再归档。
- **编辑：** 页面用 Markdown 编写，边输入边保存；**Preview** 显示排版效果，点击预览回到编辑。在标题上方的路径栏输入项目（和分区）即可归档或移动页面。搜索框覆盖所有页面。
- **项目文件（Project files）：**
  - 在项目中的页面展开 **Project files**，上传文件（每个最多 50 MB），同一项目的所有页面共享这些文件。
  - **Cite** 会在光标处插入一个链接：在预览中，PDF 链接会在弹出的查看器中打开，其他文件则直接下载。
  - **Move** 把文件移到另一个项目；**Delete** 会删除文件，已有的引用会变成失效链接。
- **录音（Record）：**
  - 页面列表上方的 **Record** 开始录音，**Stop** 结束，最长 30 分钟自动停止。
  - 录音保存为当前项目的 MP3 文件；如果是在 *To be classified* 下开始的，则保存到 **Unorganised** 项目。
  - 文件名为 `YYYYMMDD-HHMMSS-项目名-NN.mp3`，NN 是该项目当天的录音序号。
  - 录音需要 `localhost` 或 https；保存失败时 MP3 会改为下载到本地。
- **转写（Transcribe）：**
  - 音频文件（MP3、WAV、M4A、OGG、WebM、FLAC）旁有 **Transcribe** 按钮。输入所说的语言（如 *English* 或 *Chinese*，留空为英文）后，Whisper 模型**在浏览器内**把语音转成文字，音频不会发给 AI 服务器或任何地方。
  - 第一次使用要下载约 150 MB 的模型（来自 Hugging Face）并缓存；30 分钟录音约需 5–15 分钟，支持 WebGPU 的浏览器更快。
  - 转写结果保存为该项目中的新页面 *Transcript …*，开头是录音的链接。
- **项目密码（Protect）：**
  - 可以为项目设置密码。离开 Notes、刷新或重新打开页面后，受保护的项目会重新锁定；锁定的页面不出现在搜索中，服务器也会拒绝访问。
  - 密码以加盐 PBKDF2 哈希保存在 `.env` 中。这是本地的项目锁，文件本身没有加密。
- **导出（Export）：** 把页面下载为 Markdown 文件，开头的 YAML 信息记录标题、项目、分区、位置和时间，便于在其他工具中使用或交给另一个 AI。
- **提问（Ask）：**
  - **Ask project / Ask section / Ask page** 会新开一个聊天，并附上对应范围的笔记，可以连续追问。只有在你发送问题时才会发送笔记，其他笔记永远不会被发送。
  - 在这类聊天中，模型可以读取笔记中链接的项目文件。
  - 从受保护项目发起的聊天同样受该密码保护。

![笔记：项目和分区、Thesis 项目的页面与 Ask project，以及一个带 Markdown 清单的页面](docs/screenshots/notes.png)

### 6.9 写作库（Writing library）

- **建立风格档案：** 在侧边栏打开 **Writing library**，添加你自己写的论文、学位论文或报告（PDF、Word `.docx`、TXT、Markdown、LaTeX、HTML 或 EPUB）。聊天模型用内置的 `writing-style-profile` 技能读取它们，写出一份风格档案：语气、句子、段落、用词、引用习惯、带引文的标志性写法，以及应避免的写法。增减样本时档案会重写。
- **用你的风格写作：** 点 **Chat in my writing style** 开一个每次回复都遵循你风格档案的聊天；或者在请求写作帮助时，模型会加载 `write-in-my-style` 技能（也可以输入 `/write-in-my-style` 强制使用）。
- **只发送档案：** 进入聊天的只有档案，从不发送样本。样本和档案保存在 `DATA_DIR/writing/`。

### 6.10 邮件助手（Emailer）

侧边栏的 **Emailer** 有两种用途，模型会根据每条消息自动判断：

1. **解读收到的邮件：** 粘贴一封邮件，它会站在 **Your name** 一栏所填的人的角度判断：邮件是否写给你、是否提到你、只是抄送你，还是通过群组发来。然后列出发件人和要点、对你的要求（连同原文写的截止日期）、给别人的或仅供参考的内容，以及需要警惕的地方（例如意外的付款请求、索要密码的链接），最后可以帮你起草回复。
2. **起草邮件：** 描述你要写的邮件，它会写出主题和正文，并以你的名字署名。

除非打开 **Saved mode**，否则离开这个聊天（切换页面、刷新或关闭标签页）时，聊天会被删除，也不会出现在侧边栏、资料库或分类总结中。

### 6.11 转交给其他 AI（Continue with another AI）

如果某个回答不够好，可以点最新回答下方的 **Continue with another AI**（或输入框的总结图标）。

- 你可以写上希望改进的地方，然后点 **Generate prompt**：配置的模型会生成一段可编辑的交接提示词，包含对话总结、未解决的问题和更好答案的要求。
- **Copy prompt** 只复制提示词本身；下面有 Claude、ChatGPT、Gemini、Grok 的链接。链接不会传送你的聊天，需要你自己粘贴。
- 生成时只使用所选聊天和其中已保存的有限资料摘录，不包括隐藏的推理、工具指示、原始附件和其他数据（包括 Daystreak）。

---

## 7. 数据存储与隐私

### 7.1 数据放在哪里

网页版默认放在 `~/.local/share/ollama_web/`（WSL 中），桌面版放在 `%LOCALAPPDATA%\PAI\data`。两者都可以用 `DATA_DIR` 修改。

| 内容 | 文件或文件夹（在数据目录内） |
|---|---|
| 聊天和附件 | `chats/` |
| PDF 项目：论文、段落、向量、知识图谱 | `projects/` |
| 笔记页面 / 项目文件 | `notes.json` / `notes_files/` 和 `notes_files.json` |
| 待办 / 每周简报缓存 | `todos.json` / `todo-weekly-summary.json` |
| 日历 | `calendar.json` |
| Daystreak | `daystreaks.json` |
| 资料库的整理信息 / 直接上传的 PDF | `library.json` / `library_files/` 和 `library_files.json` |
| 写作库 | `writing/` |
| 通过程序安装的个人技能 | `skills/` |
| 地点和行程 | `travel.sqlite3` |

- **不要放进同步文件夹。** 数据目录故意放在仓库之外，因为仓库可能在 OneDrive 中，而 OneDrive、Dropbox、iCloud 会把文件上传到云端。如果数据文件夹在 OneDrive 里，程序启动时会给出警告。
- **备份。** 数据可能是唯一的副本，请备份到可信的位置，例如：`tar czf ~/ollama_web_backup_$(date +%F).tgz -C ~/.local/share ollama_web`
- **删除没有回收站。** 在程序里删除聊天、附件、PDF 或项目会立即生效。

### 7.2 哪些内容会发给 AI

规则写在 [AI_DATA_POLICY.md](AI_DATA_POLICY.md)（英文）中，它是唯一的权威来源；[CLAUDE.md](CLAUDE.md)、[CODEX.md](CODEX.md)、[AGENTS.md](AGENTS.md) 都指向它。要点：

- **聊天：** 每次回答都会把整个聊天记录（含保存的图片和文本附件）发给配置的模型；项目提问还会发送匹配的论文段落。
- **笔记：** 只有在 **Ask** 时才发送；Daystreak 永远不发送；资料库的分类、标签和详情永远不发送。
- **向量也算发送数据：** 向量（embedding）始终发给 Ollama。
- **API 服务：** 选了 API 服务后，以上内容都发到该服务。
- **"本地程序"不等于提示词从不离开电脑：** 模型服务器、代理、浏览器扩展和备份都可能有自己的数据处理方式。
- **CDN：** 页面从 jsDelivr 加载 Markdown 库；CDN 会收到浏览器的请求和 IP 地址，但程序不会有意把聊天内容发给它。

### 7.3 安全提醒

- 程序没有登录功能：只在 `127.0.0.1` 上运行，不要暴露到网络上。
- 永远不要提交或分享 `.env`（里面有 API 密钥和笔记密码哈希）、数据目录、日志或备份。

---

## 8. 设置项（.env）

网页版的设置在仓库的 `.env` 中（从 `.env.example` 复制），桌面版在 `%LOCALAPPDATA%\PAI\.env`。每行一个 `KEY=value`，留空或注释掉即使用默认值。大多数 AI 相关设置可以直接在 **AI settings** 中修改并立即生效；其他设置修改后需要重启。启动时设置的环境变量会覆盖 `.env`。

| 变量 | 默认值 | 作用 |
|---|---|---|
| `OLLAMA_URL` | `http://127.0.0.1:11435` | Ollama 地址（通常是 SSH 隧道的本地端；本机 Ollama 一般是 11434） |
| `OLLAMA_MODEL` | `qwen3:latest` | Ollama 上的聊天模型；要用技能需支持 tools，要看图片需支持 vision |
| `OLLAMA_THINK` | `max` | 思考强度：`low`、`medium`、`high`、`max`、`true` 或 `false` |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | 按意思搜索 PDF 的向量模型；修改后需重新上传 PDF |
| `OLLAMA_CONTEXT_LENGTH` | `32768` | 服务器的上下文长度（token），决定何时启用压缩按钮和输入预算 |
| `AI_PROVIDER` | `ollama` | 聊天模型来源：`ollama`、`openai`、`azure`、`deepseek` 或 `custom` |
| `AI_BASE_URL` | （空） | API 服务地址，例如 `https://api.openai.com/v1` |
| `AI_MODEL` | （空） | API 服务的模型名（Azure 填部署名） |
| `AI_API_KEY` | （空） | API 密钥；建议在 **AI settings** 中填写 |
| `DATA_DIR` | `~/.local/share/ollama_web`（桌面版：`%LOCALAPPDATA%\PAI\data`） | 所有数据的位置，不要放在 OneDrive 等同步文件夹中 |
| `CHAT_DIR` / `PROJECT_DIR` / `SKILLS_DIR` / `WRITING_DIR` | 在 `DATA_DIR` 之下 | 单独移动聊天、项目、个人技能或写作库 |
| `NOTES_PASSWORD_...` | — | 笔记项目密码的哈希，由程序自动写入，不要手改 |
| `PAI_ENV_FILE` | 仓库中的 `.env` | 设置文件的位置（桌面版用它指向 `%LOCALAPPDATA%\PAI\.env`） |
| `PAI_HOME` | `%LOCALAPPDATA%\PAI` | 桌面版整个文件夹的位置，主要用于测试（`--check` 必须设置它） |

---

## 9. 文件结构

| 文件 | 说明 |
|---|---|
| `chat.py` | 服务器：全部应用逻辑（单文件 Django） |
| `index.html` | 浏览器中看到的页面 |
| `pai_urls.py` | URL 总配置：`chat.py` 的接口、`/travel/` 地点应用和静态文件 |
| `itinerary_app/` | 地点与行程的 Django 应用（模型、视图、模板、静态文件、数据库迁移） |
| `templates/` | 地点应用使用的页面模板 |
| `icons/` | 页面图标；`chat.py` 只提供 `ICON_NAMES` 列表中的图标 |
| `skills/` | 内置技能，每组一个文件夹（`skills/<分组>/<名称>/SKILL.md`） |
| `skills/CATALOG.md` | 所有内置技能及其触发条件，由 `python chat.py catalog` 生成 |
| `desktop.py` | 桌面版入口：Waitress + pywebview（WebView2） |
| `pai_desktop.spec` | PyInstaller 打包配置（文件夹版；设置 `PAI_ONEFILE=1` 则为单文件版） |
| `build_windows.ps1` | Windows 自动构建脚本 |
| `requirements.txt` | Python 依赖 |
| `requirements-desktop.txt` | 桌面版额外依赖（固定版本） |
| `.env.example` | 设置模板，复制为 `.env`（不进 git）后编辑 |
| `test_*.py`、`test_*.js` | 自测，见[第 10 节](#10-测试) |
| `README.md` / `README.zh-CN.md` | 英文 / 中文说明 |
| `MANUAL.md` | 完整用户手册（英文） |
| `DESKTOP.md` | 桌面版说明和验证记录（英文） |
| `AI_DATA_POLICY.md` | 各功能可以把哪些数据发给模型 |
| `AGENTS.md`、`CLAUDE.md`、`CODEX.md` | 给编程助手的规则，都指向 `AI_DATA_POLICY.md` |
| `docs/screenshots/` | README 中的截图（使用示例数据） |

---

## 10. 测试

所有测试都使用临时数据，不需要 Ollama 或隧道。

| 命令 | 检查内容 |
|---|---|
| `python test_chat.py` | 聊天主流程（**每次改代码后都运行**，输出 `ok`） |
| `python test_ai_settings.py` | AI 设置、API 服务的请求和流式回复、密钥保护 |
| `python test_project_archive.py` | 项目导出 / 导入（含加密和恶意 ZIP） |
| `python test_notes.py`、`node test_notes.js` | 笔记、项目文件、录音命名、转写、密码 |
| `python test_todos.py`、`node test_todo_views.js` | 待办 |
| `python test_calendar.py`、`node test_calendar_recurrence.js`、`node test_calendar_todos.js` | 日历、重复和农历、日历与待办的联动 |
| `python test_daystreaks.py`、`node test_daystreaks.js` | Daystreak 及其不发送给 AI 的边界 |
| `python test_library.py`、`test_library_import.py`、`test_library_metadata.py`、`node test_library.js` | 资料库 |
| `python test_emailer.py`、`node test_emailer.js` | 邮件助手 |
| `python test_handoff.py` | 转交给其他 AI 的数据边界 |
| `python test_writing_chat.py` | 写作风格聊天 |
| `node test_navigation.js` | 页面导航 |
| `python chat.py test itinerary_app` | 地点应用（Django 测试） |
| `PAI.exe --check`（需设置 `PAI_HOME`） | 已构建的桌面版 |

输出中出现 `Not Found:` 或 `Conflict:` 是正常的，因为测试会检查错误请求是否被拒绝。

---

## 11. 常见问题

**聊天报错 "Cannot reach Ollama … Is the SSH tunnel open?"**
Ollama 连不上。如果 Ollama 在另一台电脑，先打开 SSH 隧道（[第 3 节](#3-快速开始网页版)）。注意：隧道开在 Windows 上时，WSL 里的网页版不一定能访问，反之亦然。也可以在 **AI settings** 中检查地址，点 **Save and test** 测试。

**robocopy 报错 "ERROR 3 … The system cannot find the path specified"**
多半有两个原因：WSL 用户名写错了（用 `wslpath -w ~/.local/share/ollama_web` 查出正确路径），或者在 cmd 中用了 PowerShell 的写法 `$env:LOCALAPPDATA`（cmd 要写 `%LOCALAPPDATA%`）。见[第 4.4 节](#44-把网页版的数据搬进桌面版)。

**为什么在 exe 里看不到我在网页版里的聊天？**
两者的数据是分开的。按[第 4.4 节](#44-把网页版的数据搬进桌面版)复制一次即可；之后两边各自独立。

**改了代码，exe 里没有变化？**
exe 是打包时的快照，需要重新运行 `build_windows.ps1`。网页版重启即可生效。

**第一次打开 exe 时 Windows 提示"已保护你的电脑"。**
因为程序没有签名。点"更多信息" → "仍要运行"。

**提示缺少 WebView2。**
从 <https://developer.microsoft.com/microsoft-edge/webview2/> 安装 Evergreen Bootstrapper 后再启动。

**提示 "PAI is already running"。**
同一份数据已经有一个 PAI 在运行（可能是另一个版本的 exe），先把它关掉。

**断网后聊天打不开。**
Markdown 显示依赖从 jsDelivr 加载的库，网页版和桌面版都一样；待办、日历和聊天列表仍可使用。

**用 API 服务时报 401。**
API 密钥无效或缺失。更换过服务地址的话，旧密钥会被自动忘掉，需要重新粘贴。

更多英文说明见 [MANUAL.md 的故障排除](MANUAL.md#13-troubleshooting)。
