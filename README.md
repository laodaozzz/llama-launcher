# llama-launcher

[English](#english) | [中文](#中文)

---

## English

**LlamaCraft Launcher** — A GUI launcher for [llama-server](https://github.com/ggml-org/llama.cpp) (GGUF model inference tool). Configure all parameters visually, start/stop the server with one click, and monitor logs in real time.

### Features

- **Drag & Drop** — Drag GGUF model files directly into the launcher (requires `tkinterdnd2`)
- **Visual Parameter Configuration** — Adjust context size, GPU layers, threads, batch size, Flash Attention, and more via sliders and toggles
- **Real-Time Log Viewer** — Monitor server output in a built-in log panel with color-coded timestamps
- **YaRN Auto-Scaling** — Automatically adds RoPE scaling parameters when context exceeds the model's original training context
- **Preset Templates** — Quick-switch between pre-configured profiles (Qwen, Gemma, ultra-long context)
- **Config Persistence** — Saves last-used settings to `~/.llama_launcher_config.json`

### Installation

```bash
# Clone the repository
git clone https://github.com/laodaozzz/llama-launcher.git
cd llama-launcher

# Optional: install drag-and-drop support
pip install tkinterdnd2
```

### Requirements

- Python 3.7+ (standard library only, no external dependencies required)
- [llama.cpp](https://github.com/ggml-org/llama.cpp) with `llama-server` built and available in PATH

### Usage

```bash
python "llama_launcher (1).py"
```

1. Set the path to `llama-server` (or ensure it's in your PATH)
2. Select a GGUF model file (drag-and-drop or browse)
3. Configure parameters using the sliders and checkboxes
4. Click **Start Server** to launch
5. Monitor logs in the right panel
6. Click **Stop Server** when done

### Parameters

| Parameter | Description |
|-----------|-------------|
| Context Size | Maximum context length (tokens) |
| GPU Layers (NGL) | Number of layers to offload to GPU |
| Threads | CPU threads for inference |
| Batch Size | Batch size for prompt processing |
| μBatch Size | Micro-batch size |
| Flash Attention | Enable Flash Attention |
| Host / Port | Server listen address |

---

## 中文

**LlamaCraft Launcher** — [llama-server](https://github.com/ggml-org/llama.cpp)（GGUF 模型推理工具）的 GUI 启动器。可视化调节所有参数，一键启动/停止服务器，实时查看日志输出。

### 功能特点

- **拖放支持** — 直接将 GGUF 模型文件拖入启动器（需安装 `tkinterdnd2`）
- **可视化参数配置** — 通过滑块和开关调整上下文长度、GPU 层数、线程数、批处理大小、Flash Attention 等
- **实时日志查看** — 内置日志面板，带时间戳着色，实时监控服务器输出
- **YaRN 自动缩放** — 当上下文超过模型原始训练长度时，自动添加 RoPE 缩放参数
- **预设模板** — 快速切换预配置方案（Qwen、Gemma、超长上下文等）
- **配置持久化** — 自动保存上次使用的设置到 `~/.llama_launcher_config.json`

### 安装

```bash
# 克隆仓库
git clone https://github.com/laodaozzz/llama-launcher.git
cd llama-launcher

# 可选：安装拖放支持
pip install tkinterdnd2
```

### 环境要求

- Python 3.7+（仅需标准库，无外部依赖）
- 已编译并可在 PATH 中访问的 [llama.cpp](https://github.com/ggml-org/llama.cpp) `llama-server`

### 使用

```bash
python "llama_launcher (1).py"
```

1. 设置 `llama-server` 路径（或确保已在系统 PATH 中）
2. 选择 GGUF 模型文件（拖放或浏览选择）
3. 通过滑块和复选框配置参数
4. 点击 **Start Server** 启动
5. 在右侧面板查看实时日志
6. 完成后点击 **Stop Server** 停止

### 参数说明

| 参数 | 说明 |
|------|------|
| Context Size | 最大上下文长度（tokens） |
| GPU Layers (NGL) | 卸载到 GPU 的层数 |
| Threads | CPU 推理线程数 |
| Batch Size | 提示处理的批大小 |
| μBatch Size | 微批大小 |
| Flash Attention | 启用 Flash Attention |
| Host / Port | 服务器监听地址 |

---

## License

MIT
