# tkSop

个人使用的本地优先短视频口播生产工作台：从选题与文案、固定音色配音，到首帧封面、字幕样式和高画质导出。

## 已完成能力

- 项目与素材导入：文本、视频、音频、图片；素材复制和本地引用。
- 简易非破坏剪辑：按播放头拆分、删除片段、恢复默认状态。
- MiniMax：上传并克隆一次原始音色，原文件保存在工作区 `voices/`，之后可跨项目重复生成语音。
- LLM：主题/热门素材输入，支持连续多轮修改，所有口播稿版本保留。
- 封面：自动截取视频首帧作为参考图，再调用可配置图片编辑 API 生成封面。
- 字幕：语音转文字、生成 ASS 样式文件；白底黑字，重点词可自动变红。
- 导出：去除原音、按配音时长裁剪/补尾，高质量 H.264/AAC 输出，不覆盖源素材。

## 配置

后端使用 `TKSOP_` 前缀的环境变量。密钥只从环境变量读取，不写入 API 响应。

```text
TKSOP_MINIMAX_API_KEY=
TKSOP_MINIMAX_BASE_URL=https://api.minimaxi.com
TKSOP_MINIMAX_MODEL=speech-2.8-hd

TKSOP_LLM_API_KEY=
TKSOP_LLM_BASE_URL=https://api.openai.com/v1
TKSOP_LLM_MODEL=gpt-4o-mini

TKSOP_IMAGE_API_KEY=
TKSOP_IMAGE_BASE_URL=https://api.openai.com/v1
TKSOP_IMAGE_MODEL=gpt-image-1

TKSOP_STT_API_KEY=
TKSOP_STT_BASE_URL=https://api.openai.com/v1
TKSOP_STT_MODEL=whisper-1
```

MiniMax 音色接口使用官方文件上传、音色克隆和 `t2a_v2` 语音合成接口。LLM、图片编辑和语音识别采用可替换的兼容接口适配层，后续更换模型只需调整地址、模型和密钥配置。

## 本地运行

后端：

```text
cd backend
python -m pytest -q
uvicorn app.main:app --reload
```

前端：

```text
cd frontend
npm install
npm run dev
```

工作区和 SQLite 数据库默认位于项目根目录；源文件不会被渲染流程覆盖。
