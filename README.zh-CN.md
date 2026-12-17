![DearForever · 在这里，永远有我们认识的那一天。](cover.jpg)

[English](README.md) · [版本说明](RELEASE_NOTES.md) · [MIT 许可](LICENSE)

# <img src="logo.svg" width="36" alt=""> DearForever 1.1 · 离线聊天图书馆

**在这里，永远有我们认识的那一天。**

把 ChatGPT、Claude、Gemini、Grok、Codex 和 Claude Code 的导出记录整理成可离线搜索、阅读和收藏的私人图书馆。程序使用 Python 标准库，阅读器用浏览器打开。支持 ChatGPT 对话分支、可识别的导出图片、全文多词搜索、标签、段落摘录和 Markdown 记忆包。

## 先逛逛演示馆

在 GitHub 点击 **Code → Download ZIP**，解压后双击 **[demo.html](demo.html)**，无需安装 Python，也不用导入聊天记录。这里有 8 个文件夹、16 篇虚构对话。试试搜「蓝色车票」，打开一篇，收藏喜欢的段落。演示收藏与正式馆分开保存。

![演示馆首页，展开阅读配色和语言菜单](home.png)

## 按平台查找

在右上角「··· → 显示的模型」勾选想放在侧栏的模型。「全部」保留所有来源。点击 DearForever 旁的放大镜，或按 Ctrl+K（Mac 用 ⌘K），即可查看最近更新的对话或搜索。用方向键和回车打开结果，Esc 关闭。切换平台可筛选对话、全文搜索结果、喜欢和段落。在演示馆搜「旅行」，再依次选 Gemini、Grok、Codex 试试。

### 新增的文字导入格式（试用）

- **Gemini**：Google Takeout 的「我的活动 → Gemini Apps」选择 JSON，传入 ZIP 或其中的 MyActivity.json。支持标题提问配 safeHtmlItem 回复，以及 details 中的 Request/Response。没有会话链接时逐条展示。有的导出只有提问。暂不支持 HTML 文件及序列化的 userInteractions。
- **Grok**：传入导出 ZIP 或 prod-grok-backend.json，按时间显示 conversations 中的用户提问和助手回复。
- **Codex**：传入单个 rollout JSONL 文件，或仅包含待导入会话的目录（递归读取 rollout-*.jsonl）。读取 response_item 里的用户及助手消息。导入前请检查粘贴的敏感信息和工作区上下文。

新增三种格式只用虚构样本验证过，暂不还原分支、媒体、工具调用与隐藏推理。请保留原始导出，核对结果。只传入你希望收录的文件，例如：

```powershell
py -3 build_vault.py ..\exports\MyActivity.json ..\exports\prod-grok-backend.json ..\exports\rollout-example.jsonl -o ..\sample-library
```

## 只记得一句话，也能找到那次聊天

搜“蓝色车票”，点开结果，回到《写给明年夏天的信》。以下截图来自实际阅读器，全部使用虚构对话。

![左侧全文检索，右侧高亮原文](search.png)

<details>
<summary>查看段落收藏和沉浸阅读</summary>

从左侧收藏列表点开一段话，就能回到它所在的消息。

![夜间配色下收藏的两段话](bookmarks.png)

点击左上角的侧栏图标，把空间留给正文。刷新后仍会记住收起状态。

![收起侧栏后阅读整封信](reading.png)

</details>

## Windows 快速体验

安装 Python 3.12，完整解压程序 ZIP。在包含 build_vault.py 的文件夹地址栏输入 powershell 并回车。若找不到 py 命令，可用 python 代替 py -3。首次体验在全新目录运行，使用虚构记录，无需提供个人数据。

```powershell
New-Item -ItemType Directory -Path ..\example-input
py -3 tests\fixture_v11.py ..\example-input
py -3 build_vault.py ..\example-input\next.zip -o ..\example-library
Start-Process ..\example-library\index.html
```

页面应显示两篇对话。按 Ctrl+K 输入 violet 后回车，打开结果，点击消息下的“收藏此段”。桌面端可左右拖动分隔线调整宽度，双击恢复默认宽度。点左上角侧栏图标收起和展开，手机端点左上角菜单。右上角「···」里的「阅读配色」可选白天、夜间、暖纸、松绿和暮紫。下方「语言」可选简体中文、英语、日语、西班牙语和法语。浏览器会记住你的选择，聊天原文不变。真实聊天请另建独立馆藏。

## 建馆

把程序和馆藏放在两个独立目录。只使用自己信任的导出文件和阅读器。示例在程序目录中运行，示例文件均为占位名称。

```sh
python build_vault.py ../exports/example.zip -o ../my-library
```

可以连续列出多个导出包，或传入 Claude Code 会话目录。打开馆藏目录中的 index.html。阅读器和 _data 必须放在一起。首次搜索在弹窗输入后按回车，按分片依次搜索。提示失败时先补齐对应文件，再点重试。

## 备份和迁移

“备份”“合并导入”“恢复”“导记忆包”都在右上角的“···”里。

1. 在原浏览器打开原来的阅读器，点“备份”，将下载的 JSON 保存到私人备份目录。请确认文件确实下载完成。
2. 把 index.html 和整个 _data 复制到新位置。仅复制网页无法带走浏览器中保存的标记。
3. 打开新位置的 index.html，点击“合并导入”，选择 JSON。核对窗口收藏、标签、摘录和自定义文件夹名。显示偏好、滚动位置和浏览器快照不在备份范围内。
4. 合并时保留本地文件夹名并合并标签。同一对话同一节点的摘录按一条处理。没有节点 ID 的旧摘录按分支、位置和摘要核对，文本重复时请人工复查。
5. “恢复”切换到上次合并前的快照，当前状态成为可切回的快照。只有一个本机快照位置。浏览器清理数据、隐私窗口或空间不足都可能影响本地保存，请单独保留下载的 JSON。

收藏和聊天文件均为明文。请勿把个人馆、快照、附件、备份、记忆包、浏览器配置或真实测试数据放入源码目录或上传到公开仓库。只在同一个浏览器窗口编辑同一馆，避免并发冲突。

## 增量更新和升级

更新前先从原页面下载备份，保留原始导出，关闭使用中的阅读器。使用同一个输出位置。若旧馆有自定义文件名，请先备份旧页面的标记，更新后打开标准 index.html 并合并导入。

```sh
python build_vault.py ../exports/later.zip -o ../my-library --merge
python build_vault.py -o ../my-library --reader-only
```

第一条更新馆藏，第二条只更换标准阅读器。按需选择。合并会收录输入中的全部符合条件的会话。精选馆请改用下文的精选更新命令。相同 ID 的 ChatGPT 对话缺失旧节点时中止，保留旧版本。合并不是自动同步。

合并需要额外磁盘空间。每次成功后上个版本保存在馆内 previous- 开头的目录，失败时可能留下 staging- 开头的工作副本。更新时不要强制关机。若切换中断，保留所有文件，先核对 previous- 中的 index.html 和 _data，再从完整快照复制到新的空目录恢复。单独升级阅读器会留存旧 HTML 的 .bak 副本。

## 精选馆更新（ChatGPT 官方 ZIP）

已有馆藏可选择精选模式。在程序目录运行以下示例。普通合并适合全量馆，首次启用精选时请直接使用 curated.py。规则保存在本馆的 _data/selection.json 中，不应提交到源码仓库。

```sh
python curated.py ../exports/later.zip -o ../my-library --name "北极星" --phrase "看流星"
python curated.py ../exports/later.zip -o ../my-library --name "北极星" --phrase "看流星" --review
python curated.py ../exports/next.zip -o ../my-library --review
```

第一条只预览，不会保存规则。第二条按编号确认，第三条复用已保存的规则。选项可重复提供。主题词检索标题和可见对话，本人用语只检索用户消息。英文词按独立词匹配。候选展示 UTC 日期、标题、命中词、附近原文和短标识。预览会在终端显示私密内容，请避免共享屏幕和保存终端日志。留空会把候选留到下次，永久排除按窗口 ID 记录，跨导出有效。输入 YES 才更新和保存选择。

初次确认时要为现有窗口建立比对基准，会重新解析本次导出中已在馆的对话，保留原分类。此后比对导出记录指纹。未出现在本批导出的旧对话不删除。规则可误判，命中不证明内容真实。普通会话不进入馆藏。启用后会拒绝普通 --merge，防止误导入全库。请在迁移时复制完整 _data，同时单独备份浏览器标记。不要用更旧的程序写回新格式数据。

在编号提示处输入 V 2 可读第 2 个候选的对话文字（含分支，按导出顺序，附件不在其中）。输入 U 查看排除列表并按编号撤销。撤销也需最后确认，下一次预览才会重新筛选，不会直接入馆。输入 Q 或在最后一步取消，不会保存选择。

确认时重新读取待同步、获准和待排除的会话并比较 SHA-256。构建时还会对实际解析的会话重复核验。指纹覆盖对话 JSON，不涵盖单独存储的媒体文件。失败后应重新预览，勿重复使用过期编号。

新版本把当前标记与上一次快照合并为一个本机存储项，恢复只写入一次。旧版独立快照只用于迁移。浏览器存储已满时请先导出 JSON，勿清除网站数据。此机制不提供跨设备同步、掉电保证或多个浏览器窗口的并发编辑。

## 检查数据

```sh
python audit_vault.py ../exports/example.zip ../my-library
```

审计按 ChatGPT 消息节点 ID 对比原始导出和所有馆藏分支，只输出计数。选集以外的对话单列。该检查不比较每个字符、媒体字节和浏览器收藏。附件与实时音视频引用会显示提示，未自动提取对应原文件，请保留官方原包。

## 开发测试

使用 Python 3.12、Node.js 和已安装的 Playwright、Chrome、Edge 验证。浏览器测试只使用虚构会话。将 TEMP 和 TMP 指向程序目录外的测试位置。可用 PW_MODULE 指定现有 Playwright 模块。

```sh
python -m unittest discover -s tests
node tests/browser_v11.cjs
```

浏览器测试会创建独立配置、测试馆和下载文件。请在隔离目录运行。正式发布前还需单独检查待发布文件清单和完整版本历史。

MIT License
